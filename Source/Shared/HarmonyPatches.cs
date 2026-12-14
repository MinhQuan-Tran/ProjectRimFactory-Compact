using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using ProjectRimFactory.Common;
using ProjectRimFactory.Storage;
using RimWorld;
using Verse;
using Verse.AI;

namespace ProjectRimFactoryCompact
{
    internal static class CryoUtility
    {
        /// <summary>True when a thing sits in a powered compact DSU whose group has a cryo module.</summary>
        public static bool Protected(Thing thing)
        {
            if (CompactStorageMapComponent.CryoCells.Count == 0 || thing == null || !thing.Spawned) return false;
            if (!CompactStorageMapComponent.CryoCells.TryGetValue(thing.Map, out var cells)) return false;
            return cells.TryGetValue(thing.Position, out var dsu) && dsu.Spawned && dsu.Powered;
        }

        /// <summary>The tick methods a comp type declares (names differ between game versions).</summary>
        public static IEnumerable<MethodBase> DeclaredTicks(System.Type type)
        {
            foreach (var name in new[] { "CompTick", "CompTickRare", "CompTickLong", "CompTickInterval" })
            {
                var m = AccessTools.DeclaredMethod(type, name);
                if (m != null) yield return m;
            }
        }
    }

    /// <summary>Cryo module: stored items don't rot.</summary>
    [HarmonyPatch]
    internal static class Patch_CompRottable_Tick
    {
        private static IEnumerable<MethodBase> TargetMethods() => CryoUtility.DeclaredTicks(typeof(CompRottable));

        private static bool Prepare() => CryoUtility.DeclaredTicks(typeof(CompRottable)).Any();

        private static bool Prefix(ThingComp __instance) => !CryoUtility.Protected(__instance.parent);
    }

    /// <summary>Cryo module: stored wastepacks don't dissolve.</summary>
    [HarmonyPatch]
    internal static class Patch_CompDissolution_Tick
    {
        private static IEnumerable<MethodBase> TargetMethods() => CryoUtility.DeclaredTicks(typeof(CompDissolution));

        private static bool Prepare() => CryoUtility.DeclaredTicks(typeof(CompDissolution)).Any();

        private static bool Prefix(ThingComp __instance) => !CryoUtility.Protected(__instance.parent);
    }

    /// <summary>
    /// Built-in: goods bought from orbital traders go straight into a powered compact DSU that
    /// accepts them and has room (highest storage priority, then most free space), one stack at a
    /// time. Anything left over arrives by drop pod as usual.
    /// </summary>
    [HarmonyPatch(typeof(TradeUtility), nameof(TradeUtility.SpawnDropPod))]
    internal static class Patch_TradeUtility_SpawnDropPod
    {
        private static bool Prefix(Map map, ref Thing t)
        {
            if (t == null || map == null || t is Pawn || t.def.category != ThingCategory.Item || t.Destroyed) return true;
            var comp = CompactStorageMapComponent.For(map);
            if (comp == null || comp.AllDSUs.Count == 0) return true;

            while (t != null && !t.Destroyed && t.stackCount > 0)
            {
                var dsu = comp.BestDSUFor(t);
                if (dsu == null) return true;   // no room: the rest comes by drop pod
                var last = t.stackCount <= t.def.stackLimit;
                var piece = last ? t : t.SplitOff(t.def.stackLimit);
                // PRF's own path for an unspawned item: merge into stacks already stored, else
                // register it and spawn it on the DSU's tile.
                dsu.HandleNewItem(piece);
                dsu.Network?.InvalidateItemCache();
                if (last) return false;
            }
            return false;
        }
    }

    /// <summary>
    /// PRF lets pawns take items from a walled-off DSU through an advanced I/O port, but it matches
    /// the item to the port by the DSU's single position. Items in a network sit on other members'
    /// tiles, so this also accepts ports bound to any member of the item's network.
    /// </summary>
    [HarmonyPatch]
    internal static class Patch_Reachability_HasPathToItem
    {
        private static MethodBase TargetMethod()
        {
            var type = AccessTools.TypeByName("ProjectRimFactory.Common.HarmonyPatches.Patch_Reachability_CanReach");
            return type == null ? null : AccessTools.Method(type, "HasPathToItem");
        }

        private static bool Prepare() => TargetMethod() != null;

        private static void Postfix(ref bool __result, Thing thing, PRFMapComponent mapComp, Reachability reachability,
            IntVec3 start, TraverseParms traverseParams)
        {
            if (__result || thing == null || mapComp == null) return;
            var pos = thing.Position;
            foreach (var kv in mapComp.GetAdvancedIOLocations)
            {
                if (kv.Value?.boundStorageUnit is not Building_CompactDSU dsu || dsu.Network == null) continue;
                if (!((ILinkableStorageParent)dsu).HoldsPos(pos)) continue;
                if (reachability.CanReach(start, kv.Key, PathEndMode.Touch, traverseParams))
                {
                    __result = true;
                    return;
                }
            }
        }
    }

    /// <summary>
    /// Wall I/O ports and conveyor belts. A wall port stands on the floor tile next to its wall, and a
    /// belt can be built on that same tile (or on the next tile out). PRF's port only looks at items lying
    /// on its tile, and a belt keeps the item it carries inside itself, so without help they ignore each other.
    /// - Input: a belt on the port's tile running into the wall gets stuck at the wall with its item; the
    ///   port takes that item into storage.
    /// - Output mode needs nothing: PRF puts items on the port's tile, and a belt picks up whatever lies on
    ///   its own tile. (Handing items to the belt from the port's refresh crashed the game: each hand-over
    ///   makes PRF refresh the port again at once, nesting without end.)
    /// - Taking an item out from the Items tab, with a belt on the port's tile (running away from the wall):
    ///   it goes onto the belt; it never spills then, a busy belt just gives a message.
    /// - Taking an item out with no belt on the port's tile: like PRF (the port's tile, then nearby tiles),
    ///   except that tiles with a belt are only used once every other nearby tile is full.
    /// - A belt only feeds the port when it is built on the port's tile: a belt ending just before it holds its
    ///   item at its end instead of dropping it on the port's tile (where the port would store it).
    /// PRF's own I/O ports are never affected.
    /// </summary>
    internal static class WallPortBelt
    {
        private static ThingDef wallPort, wallAdvancedPort;

        public static bool IsWallPort(Thing t)
        {
            wallPort ??= DefDatabase<ThingDef>.GetNamedSilentFail("PRFC_WallIOPort_I");
            wallAdvancedPort ??= DefDatabase<ThingDef>.GetNamedSilentFail("PRFC_WallIOPort_II");
            return t.def == wallPort || t.def == wallAdvancedPort;
        }

        public static bool IsNormalWallPort(Thing t)
        {
            wallPort ??= DefDatabase<ThingDef>.GetNamedSilentFail("PRFC_WallIOPort_I");
            return t.def == wallPort;
        }

        /// <summary>The wall the port hangs on (its rotation points at it).</summary>
        private static IntVec3 WallCell(Building_StorageUnitIOBase port) => port.Position + port.Rotation.FacingCell;

        private static ProjectRimFactory.AutoMachineTool.Building_BeltConveyor BeltAt(IntVec3 cell, Map map)
        {
            if (map == null || !cell.InBounds(map)) return null;
            var things = cell.GetThingList(map);
            for (var i = 0; i < things.Count; i++)
                if (things[i] is ProjectRimFactory.AutoMachineTool.Building_BeltConveyor belt) return belt;
            return null;
        }

        /// <summary>A belt on the port's own tile that runs into the wall: it brings items in.</summary>
        public static ProjectRimFactory.AutoMachineTool.Building_BeltConveyor IncomingBelt(Building_StorageUnitIOBase port)
        {
            var belt = BeltAt(port.Position, port.Map);
            return belt != null && belt.OutputCell() == WallCell(port) ? belt : null;
        }

        /// <summary>A belt on the port's own tile running away from the wall: items go onto it.</summary>
        public static ProjectRimFactory.AutoMachineTool.Building_BeltConveyor OutgoingBelt(Building_StorageUnitIOBase port)
        {
            var own = BeltAt(port.Position, port.Map);
            return own != null && own.OutputCell() != WallCell(port) ? own : null;
        }

        /// <summary>
        /// Taking an item out with no belt on the port's tile: places it on the port's tile or the nearest free
        /// tile, like PRF, but skipping tiles with a belt, another I/O port or a storage unit. False if that found no room
        /// (PRF's own drop then runs, which may use belt tiles).
        /// </summary>
        public static bool DropAvoidingBelts(Building_StorageUnitIOBase port, Thing thing)
        {
            var map = port.Map;
            var allowedHere = port.GetStoreSettings().AllowedToAccept(thing);
            return GenPlace.TryPlaceThing(thing.SplitOff(thing.stackCount), port.Position, map, ThingPlaceMode.Near, null, pos =>
            {
                if (pos == port.Position) return allowedHere;
                var things = pos.GetThingList(map);
                for (var i = 0; i < things.Count; i++)
                    if (things[i] is ProjectRimFactory.AutoMachineTool.Building_BeltConveyor || things[i] is Building_StorageUnitIOBase
                        || things[i] is ILinkableStorageParent)
                        return false;
                return true;
            });
        }
    }

    /// <summary>Belts (and splitters) don't drop items onto a wall port's tile from the tile before it: they
    /// hold the item at their end, as at a wall. Only a belt built on the port's tile feeds it.</summary>
    [HarmonyPatch(typeof(PlaceThingUtility), nameof(PlaceThingUtility.PRFTryPlaceThing))]
    internal static class Patch_Belt_NoDropOnWallPort
    {
        public static bool Prefix(IPRF_Building placer, IntVec3 cell, Map map, ref bool __result)
        {
            if (!(placer is ProjectRimFactory.AutoMachineTool.Building_BeltConveyor belt) || map == null
                || cell == belt.Position || !cell.InBounds(map)) return true;
            var things = cell.GetThingList(map);
            for (var i = 0; i < things.Count; i++)
            {
                if (!WallPortBelt.IsWallPort(things[i])) continue;
                __result = false;
                return false;
            }
            return true;
        }
    }

    /// <summary>
    /// Goes with <see cref="Patch_Belt_NoDropOnWallPort"/>: the belt also asks first whether it can output at
    /// all, and while that said yes it kept moving the item to its end and back (it flickered). Saying no
    /// keeps it still at the end, as at a wall. A belt on the port's tile still takes items belt to belt.
    /// </summary>
    [HarmonyPatch(typeof(ProjectRimFactory.AutoMachineTool.Building_BeltConveyor), "CanOutput")]
    internal static class Patch_Belt_CanOutputToWallPort
    {
        public static void Postfix(ProjectRimFactory.AutoMachineTool.Building_BeltConveyor __instance, ref bool __result)
        {
            if (!__result || !__instance.Spawned) return;
            var map = __instance.Map;
            var cell = __instance.OutputCell();
            if (cell == __instance.Position || !cell.InBounds(map)) return;
            var things = cell.GetThingList(map);
            var wallPort = false;
            for (var i = 0; i < things.Count; i++)
            {
                if (things[i] is ProjectRimFactory.AutoMachineTool.Building_BeltConveyor) return;   // belt to belt: fine
                if (WallPortBelt.IsWallPort(things[i])) wallPort = true;
            }
            if (wallPort) __result = false;
        }
    }

    /// <summary>
    /// The wall ports use RimWorld's storage blueprint (so their storage settings carry over to the frame),
    /// and that blueprint gets the building's tabs too. PRF's I/O port storage tab assumes the selected thing
    /// is a finished port and crashed every frame when its blueprint was selected. It stays hidden then.
    /// </summary>
    [HarmonyPatch(typeof(ProjectRimFactory.Storage.UI.ITab_IOPortStorage), nameof(ProjectRimFactory.Storage.UI.ITab_IOPortStorage.IsVisible), MethodType.Getter)]
    internal static class Patch_IOPortTab_OnlyOnPorts
    {
        public static bool Prefix(ref bool __result)
        {
            if (Find.Selector.SingleSelectedThing is Building_StorageUnitIOBase) return true;
            __result = false;
            return false;
        }
    }

    /// <summary>
    /// A wall port's tile is storage (the port is a storage building) but walkable and not an edifice, so a
    /// shelf could be built on it: two storage buildings on one tile. RimWorld keeps one per tile, so the
    /// port took the shelf's items, and removing one of them broke hauling on that tile (errors every tick).
    /// Storage buildings can't be placed on a wall port's tile (or its blueprint or frame); the other way
    /// round is <see cref="PlaceWorker_NoStorageUnderWallPort"/>.
    /// </summary>
    [HarmonyPatch]
    internal static class Patch_NoStorageOnWallPort
    {
        private static IEnumerable<MethodBase> TargetMethods()
        {
            foreach (var name in new[] { "CanPlaceBlueprintAt", "CanPlaceBlueprintAt_NewTemp" })
            {
                var method = AccessTools.Method(typeof(GenConstruct), name);
                if (method != null) yield return method;
            }
        }

        public static void Postfix(BuildableDef entDef, IntVec3 center, Rot4 rot, Map map, ref AcceptanceReport __result)
        {
            if (!__result.Accepted || map == null || !(entDef is ThingDef def) || !WallPortRules.IsStorage(def)
                || WallPortRules.IsWallPortDef(def)) return;
            foreach (var cell in GenAdj.OccupiedRect(center, rot, def.Size))
            {
                if (!cell.InBounds(map)) continue;
                var things = cell.GetThingList(map);
                for (var i = 0; i < things.Count; i++)
                {
                    if (!WallPortRules.IsWallPortDef(WallPortRules.BuiltDef(things[i]))) continue;
                    __result = "PRFC_NoStorageOnWallPort".Translate().Resolve();
                    return;
                }
            }
        }
    }

    internal static class WallPortRules
    {
        /// <summary>The def a thing is, or will become (for blueprints and frames).</summary>
        public static ThingDef BuiltDef(Thing t) => t.def.entityDefToBuild as ThingDef ?? t.def;

        public static bool IsWallPortDef(ThingDef def) =>
            def != null && (def.defName == "PRFC_WallIOPort_I" || def.defName == "PRFC_WallIOPort_II");

        /// <summary>A building that holds items in its cells (shelves, PRF storage and ports, ...).</summary>
        public static bool IsStorage(ThingDef def) =>
            def?.thingClass != null && typeof(ISlotGroupParent).IsAssignableFrom(def.thingClass);
    }

    [HarmonyPatch]
    internal static class Patch_WallPort_OutputItem
    {
        // PRF's normal port overrides OutputItem; the advanced port uses the base one. Patch both.
        private static IEnumerable<MethodBase> TargetMethods()
        {
            yield return AccessTools.Method(typeof(Building_StorageUnitIOBase), nameof(Building_StorageUnitIOBase.OutputItem));
            yield return AccessTools.Method(typeof(Building_StorageUnitIOPort), nameof(Building_StorageUnitIOPort.OutputItem));
        }

        public static bool Prefix(Building_StorageUnitIOBase __instance, Thing thing, ref bool __result)
        {
            if (!WallPortBelt.IsWallPort(__instance)) return true;
            if (!(__instance.BoundStorageUnit?.CanReceiveIO ?? false)) return true;   // PRF refuses it
            var belt = WallPortBelt.OutgoingBelt(__instance);
            if (belt == null)
            {
                // Nearby tiles first; belts only when those are full (PRF's own drop, which allows them).
                if (!WallPortBelt.DropAvoidingBelts(__instance, thing)) return true;
                __result = true;
                return false;
            }
            __result = belt.AcceptsThing(thing, null);
            if (!__result)
                Messages.Message("PRFC_WallPort_BeltBusy".Translate(), belt, MessageTypeDefOf.RejectInput, false);
            return false;
        }
    }

    /// <summary>Input mode: takes the item a belt brought to the wall (stuck there) and puts it on the port's
    /// tile, where PRF's input then stores it.</summary>
    [HarmonyPatch(typeof(Building_StorageUnitIOPort), "RefreshInput")]
    internal static class Patch_WallPort_TakeFromBelt
    {
        public static void Prefix(Building_StorageUnitIOPort __instance)
        {
            if (__instance.IOMode != StorageIOMode.Input || !__instance.Spawned || !WallPortBelt.IsNormalWallPort(__instance)) return;
            if (!(__instance.GetComp<CompPowerTrader>()?.PowerOn ?? true)) return;
            var storage = __instance.BoundStorageUnit;
            if (storage == null || __instance.Position.GetFirstItem(__instance.Map) != null) return;
            var belt = WallPortBelt.IncomingBelt(__instance);
            if (belt == null || !belt.IsStuck) return;
            var item = belt.GetThingBy(t => storage.CanReceiveThing(t));
            if (item != null) GenSpawn.Spawn(item, __instance.Position, __instance.Map);
        }
    }

    /// <summary>
    /// PRF's "bound storage" button on I/O ports lists every storage unit. A port bound to any unit of a
    /// storage network reaches the whole network, so the list shows each network once (by name, with
    /// its unit count) instead of its units one by one; picking it binds to one of its units. Units not
    /// in a network are listed as before. The button's label shows the network's name too.
    /// </summary>
    [HarmonyPatch(typeof(Building_StorageUnitIOBase), nameof(Building_StorageUnitIOBase.GetGizmos))]
    internal static class Patch_IOPort_BindMenu
    {
        private static readonly MethodInfo IsAdvancedPortGetter =
            AccessTools.PropertyGetter(typeof(Building_StorageUnitIOBase), "IsAdvancedPort");

        public static IEnumerable<Gizmo> Postfix(IEnumerable<Gizmo> __result, Building_StorageUnitIOBase __instance)
        {
            var prefix = "PRFBoundStorageBuilding".Translate().ToString();
            foreach (var gizmo in __result)
            {
                if (gizmo is Command_Action command && command.defaultLabel != null && command.defaultLabel.StartsWith(prefix))
                {
                    if (__instance.BoundStorageUnit is Building_CompactDSU dsu && dsu.Network != null)
                        command.defaultLabel = prefix + ": " + "PRFC_Port_BoundNetwork".Translate(dsu.Network.name);
                    var port = __instance;
                    command.action = () => OpenMenu(port);
                }
                yield return gizmo;
            }
        }

        private static void OpenMenu(Building_StorageUnitIOBase port)
        {
            var map = port.Map;
            if (map == null) return;
            var advanced = IsAdvancedPortGetter != null && (bool)IsAdvancedPortGetter.Invoke(port, null);
            var options = new List<FloatMenuOption>();
            var listed = new HashSet<StorageNetwork>();
            foreach (var building in map.listerBuildings.allBuildingsColonist)
            {
                if (building is not ILinkableStorageParent { CanUseIOPort: true } storage) continue;
                if (advanced && !storage.AdvancedIOAllowed) continue;
                if (building is Building_CompactDSU dsu && dsu.Network != null)
                {
                    var net = dsu.Network;
                    if (!listed.Add(net)) continue;
                    options.Add(new FloatMenuOption("PRFC_Port_NetworkOption".Translate(net.name, net.members.Count.ToString()),
                        () => Bind(port, dsu)));
                    continue;
                }
                var label = (building as IRenameable)?.RenamableLabel ?? building.LabelCap.ToString();
                options.Add(new FloatMenuOption(label, () => Bind(port, storage)));
            }
            if (options.Count == 0) options.Add(new FloatMenuOption("NoneBrackets".Translate(), null));
            Find.WindowStack.Add(new FloatMenu(options));
        }

        /// <summary>Binds every selected port (as PRF's own menu does), plus the one clicked.</summary>
        private static void Bind(Building_StorageUnitIOBase clicked, ILinkableStorageParent storage)
        {
            var ports = Find.Selector.SelectedObjects.OfType<Building_StorageUnitIOBase>().ToList();
            if (!ports.Contains(clicked)) ports.Add(clicked);
            foreach (var p in ports) p.BoundStorageUnit = storage;
        }
    }

    /// <summary>
    /// Each module type has one architect dropdown holding all its tiers, but outside god mode only its
    /// Mk I is visible, and a dropdown still draws its corner arrow. When only one of a module dropdown's
    /// buttons is visible, that button is shown on its own instead (also used for the unit's quick buttons).
    /// </summary>
    [HarmonyPatch(typeof(DesignationCategoryDef), nameof(DesignationCategoryDef.ResolvedAllowedDesignators), MethodType.Getter)]
    internal static class Patch_ModuleDropdown_Single
    {
        private static readonly Dictionary<Designator_Dropdown, bool> moduleDropdowns = new Dictionary<Designator_Dropdown, bool>();

        public static IEnumerable<Designator> Postfix(IEnumerable<Designator> __result)
        {
            foreach (var designator in __result) yield return Unwrap(designator);
        }

        /// <summary>A module dropdown with one visible button gives that button; anything else is unchanged.</summary>
        public static Designator Unwrap(Designator designator)
        {
            if (!(designator is Designator_Dropdown dropdown)) return designator;
            if (!moduleDropdowns.TryGetValue(dropdown, out var isModules))
            {
                isModules = dropdown.Elements.Any() && dropdown.Elements.All(e =>
                    e is Designator_Build b && b.PlacingDef is ThingDef t && t.HasModExtension<DefModExtension_DSUModule>());
                moduleDropdowns[dropdown] = isModules;
            }
            if (!isModules) return designator;
            Designator only = null;
            foreach (var element in dropdown.Elements)
            {
                if (!element.Visible) continue;
                if (only != null) return designator;              // several tiers visible (god mode): keep the dropdown
                only = element;
            }
            return only ?? designator;
        }
    }

    /// <summary>
    /// Keeps module tiers above Mk I out of the architect menu. They still have a designation category
    /// so RimWorld generates their blueprints and frames (the Upgrade button places those).
    /// In god mode every tier shows, so any tier can be placed directly for testing.
    /// </summary>
    [HarmonyPatch(typeof(Designator_Build), nameof(Designator_Build.Visible), MethodType.Getter)]
    internal static class Patch_DesignatorBuild_Visible
    {
        public static void Postfix(Designator_Build __instance, ref bool __result)
        {
            if (!__result || DebugSettings.godMode) return;
            var ext = (__instance.PlacingDef as ThingDef)?.GetModExtension<DefModExtension_DSUModule>();
            if (ext != null && ext.tier > 1) __result = false;
        }
    }

    /// <summary>
    /// Safety net for storage buildings whose frame has no storage settings (blueprint not a
    /// Blueprint_Storage, e.g. PRF's own I/O ports, or frames placed before the fix): RimWorld copies the
    /// frame's settings onto the finished building and would throw. Give the frame the def's defaults.
    /// </summary>
    [HarmonyPatch(typeof(Frame), nameof(Frame.CompleteConstruction))]
    internal static class Patch_Frame_CompleteConstruction
    {
        public static void Prefix(Frame __instance)
        {
            if (__instance.storageSettings != null) return;
            if (!(__instance.def.entityDefToBuild is ThingDef def) || def.thingClass == null) return;
            if (!typeof(IStorageGroupMember).IsAssignableFrom(def.thingClass)) return;
            __instance.storageSettings = new StorageSettings(__instance);
            if (def.building?.defaultStorageSettings != null)
                __instance.storageSettings.CopyFrom(def.building.defaultStorageSettings);
        }
    }

    /// <summary>
    /// The compact DSU and its modules share a link flag, so by default their art joins up with any of
    /// them next door. Join only tiles of the same group instead: a unit with its own modules. A module
    /// beside a unit it isn't linked to, or two units side by side, then show separate edges.
    /// </summary>
    [HarmonyPatch(typeof(Graphic_Linked), nameof(Graphic_Linked.ShouldLinkWith))]
    internal static class Patch_GraphicLinked_ShouldLinkWith
    {
        public static bool Prefix(IntVec3 c, Thing parent, ref bool __result)
        {
            if (!(parent is Building_CompactDSU) && !(parent is Building_DSUModule)) return true;
            __result = CompactStorageMapComponent.LinksVisually(parent, c);
            return false;
        }
    }
}
