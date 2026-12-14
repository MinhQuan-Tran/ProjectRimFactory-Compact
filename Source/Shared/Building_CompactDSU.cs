using System.Collections.Generic;
using System.Linq;
using System.Text;
using HarmonyLib;
using ProjectRimFactory.Storage;
using RimWorld;
using UnityEngine;
using Verse;

namespace ProjectRimFactoryCompact
{
    /// <summary>
    /// The 1x1 advanced DSU. Built on PRF's powered DSU, plus:
    /// - capacity from <see cref="CompactCapacity"/> (a ratio of PRF's DSU limit);
    /// - upgrade modules chained from its sides (power cell, repair nanites, cryo);
    /// - storage networks: when it is in a network it answers PRF's storage interface
    ///   (<see cref="ILinkableStorageParent"/>) for the whole network, so I/O ports bound to any
    ///   member see every member's items. PRF's own DSU code keeps using this unit's own items.
    /// </summary>
    [StaticConstructorOnStartup]
    public class Building_CompactDSU : Building_MassStorageUnitPowered, ILinkableStorageParent
    {
        private static readonly Texture2D UnlinkTex = ContentFinder<Texture2D>.Get("UI/Designators/Cancel", false) ?? BaseContent.BadTex;
        private static readonly Texture2D NetworkRenameTex = ContentFinder<Texture2D>.Get("UI/Buttons/Rename", false) ?? BaseContent.BadTex;
        private static readonly Texture2D NetworkLinkTex = ContentFinder<Texture2D>.Get("PRFC/UI/NetworkLink", false) ?? BaseContent.BadTex;

        private static readonly AccessTools.FieldRef<CompFoodPoisonable, float> PoisonPct =
            AccessTools.FieldRefAccess<CompFoodPoisonable, float>("poisonPct");

        private const int TicksPerHour = 2500;

        /// <summary>Name of the storage network this unit is in; null when not in one. Saved.</summary>
        public string networkName;


        private CompPowerTrader powerTrader;
        /// <summary>The unit's power comp (named so it doesn't hide Building.PowerComp).</summary>
        private CompPowerTrader PowerTrader => powerTrader ??= GetComp<CompPowerTrader>();

        public CompactStorageMapComponent MapComp => Spawned ? CompactStorageMapComponent.For(Map) : null;
        public StorageNetwork Network => MapComp?.NetworkOf(this);

        public int Limit => ModExtensionCrate?.limit ?? 0;
        public int FreeSpace => Limit - StoredItemsCount;

        public DefModExtension_DSUModule Module(DSUModuleType type) => MapComp?.ActiveModule(this, type);

        private bool GridPowered => PowerTrader?.PowerOn ?? false;

        /// <summary>A Mk IV power cell: the unit and its modules need no power at all.</summary>
        public bool SelfPowered => Module(DSUModuleType.PowerCell)?.selfPowered ?? false;

        /// <summary>Powered by the grid, or self-powered (Mk IV power cell) and switched on.</summary>
        public override bool Powered => GridPowered || (SelfPowered && FlickUtility.WantsToBeOn(this));

        // ------------------------------------------------------------------ lifecycle
        /// <summary>Also fills the gap where four linked tiles meet (see <see cref="LinkCornerFill"/>).</summary>
        /// <summary>Selected: outlines the whole machine (this unit and every module linked to it).</summary>
        public override void DrawExtraSelectionOverlays()
        {
            base.DrawExtraSelectionOverlays();
            CompactStorageMapComponent.DrawMachineOutline(this);
        }

        public override void Print(SectionLayer layer)
        {
            base.Print(layer);
            LinkCornerFill.Print(this, layer);
        }

        public override void SpawnSetup(Map map, bool respawningAfterLoad)
        {
            base.SpawnSetup(map, respawningAfterLoad);
            CompactStorageMapComponent.For(map)?.Register(this);
        }

        public override void DeSpawn(DestroyMode mode = DestroyMode.Vanish)
        {
            CompactStorageMapComponent.For(Map)?.Deregister(this);
            base.DeSpawn(mode);
        }

        public override void ExposeData()
        {
            base.ExposeData();
            Scribe_Values.Look(ref networkName, "networkName");
        }

        // ------------------------------------------------------------------ power and modules
        public override void Notify_ReceivedThing(Thing newItem)
        {
            base.Notify_ReceivedThing(newItem);
            // On a 1x1 unit every item lands on the unit's own cell, and PRF only registers items
            // that arrive there during a full refresh. Register items dropped straight onto it
            // (e.g. hauled by a pawn) here; items added through PRF's own path are already listed.
            if (newItem != null && !newItem.Destroyed && newItem.Spawned && newItem.Position == Position
                && !GravshipPlacementUtility.placingGravship && !StoredItems.Contains(newItem))
            {
                HandleNewItem(newItem);
            }
            UpdatePowerDraw();
        }

        public override void Notify_LostThing(Thing newItem)
        {
            base.Notify_LostThing(newItem);
            UpdatePowerDraw();
        }

        protected override void Tick()
        {
            base.Tick();
            if (!Spawned) return;
            if (this.IsHashIntervalTick(60))
            {
                UpdatePowerDraw();   // after PRF's own update on the same tick, so ours wins
            }
            if (this.IsHashIntervalTick(250)) TickCryo();
            if (this.IsHashIntervalTick(TicksPerHour)) TickNanites();
        }

        /// <summary>
        /// PRF draws 10 W per stored stack on top of the def's base power (0 for PRF's DSU).
        /// The power cell removes part of the per-stack draw; cryo and working nanites add their own.
        /// A Mk IV power cell makes the whole group draw nothing.
        /// </summary>
        private void UpdatePowerDraw()
        {
            var comp = PowerTrader;
            if (comp == null || !Spawned) return;
            if (SelfPowered)
            {
                comp.PowerOutput = 0f;   // runs the unit and its modules without the grid
                // With no power source RimWorld leaves the unit's power switch off, so the game (and
                // anything that reads it) treats the unit as unpowered. Turn it on ourselves while it is
                // switched on and not broken down. The grid never shuts down parts that draw nothing,
                // so it stays on through shortages and solar flares too.
                if (!comp.PowerOn && FlickUtility.WantsToBeOn(this) && !this.IsBrokenDown()) comp.PowerOn = true;
                return;
            }
            // No longer self-powered (Mk IV core removed or downgraded) and not on a grid: switch off again.
            // On a grid, the grid decides as usual.
            if (comp.PowerOn && comp.PowerNet == null) comp.PowerOn = false;
            var perStack = 10f * (1f - Mathf.Clamp01(Module(DSUModuleType.PowerCell)?.powerReduction ?? 0f));
            var draw = comp.Props.PowerConsumption + StoredItemsCount * perStack;
            var cryo = Module(DSUModuleType.Cryo);
            if (cryo != null) draw += cryo.extraPower;
            foreach (var m in NanitesModules())                 // each nanites module repairing adds its draw
                if (m.repairing) draw += m.Ext.extraPower;
            comp.PowerOutput = -draw;
        }

        private void TickCryo()
        {
            var cryo = Module(DSUModuleType.Cryo);
            if (cryo == null || !cryo.sterilise || !Powered) return;
            var items = StoredItems;
            for (var i = 0; i < items.Count; i++)
            {
                var comp = items[i].TryGetComp<CompFoodPoisonable>();
                if (comp != null && comp.PoisonPercent > 0f) PoisonPct(comp) = 0f;
            }
        }

        // ------------------------------------------------------------------ repair nanites
        /// <summary>Every active repair nanites module linked to this unit (any number).</summary>
        public List<Building_DSUModule> NanitesModules() =>
            MapComp?.ActiveModules(this, DSUModuleType.Nanites).ToList() ?? new List<Building_DSUModule>();

        public bool IsRepairable(Thing t) =>
            t != null && !t.Destroyed && t.def.useHitPoints && t.HitPoints < t.MaxHitPoints && StoredItems.Contains(t);

        /// <summary>Stored items the nanites would repair: damaged, with hit points.</summary>
        public List<Thing> DamagedItems()
        {
            var list = new List<Thing>();
            var items = StoredItems;
            for (var i = 0; i < items.Count; i++)
            {
                var item = items[i];
                if (!item.Destroyed && item.def.useHitPoints && item.HitPoints < item.MaxHitPoints) list.Add(item);
            }
            return list;
        }

        private static float HealthPct(Thing t) => (float)t.HitPoints / t.MaxHitPoints;

        /// <summary>
        /// The item a nanites module should start on: the most damaged item no other module here is
        /// repairing; if every damaged item is taken, the most damaged one (helping repair it faster).
        /// </summary>
        public Thing PickRepairTarget(Building_DSUModule forModule)
        {
            var damaged = DamagedItems();
            if (damaged.Count == 0) return null;
            damaged.Sort((a, b) => HealthPct(a).CompareTo(HealthPct(b)));
            var taken = new HashSet<Thing>();
            foreach (var m in NanitesModules())
                if (m != forModule && m.HasOwnTarget) taken.Add(m.RepairTarget);
            foreach (var item in damaged)
                if (!taken.Contains(item)) return item;
            return damaged[0];
        }

        /// <summary>Damaged items no nanites module is working on yet.</summary>
        public int RepairsWaiting()
        {
            var working = new HashSet<Thing>();
            foreach (var m in NanitesModules())
            {
                var t = m.RepairTarget;
                if (t != null) working.Add(t);
            }
            var count = 0;
            foreach (var item in DamagedItems())
                if (!working.Contains(item)) count++;
            return count;
        }

        /// <summary>Once an hour each nanites module repairs its one item (see Building_DSUModule.TickRepair).</summary>
        private void TickNanites()
        {
            var changed = false;
            var powered = Powered;
            foreach (var m in NanitesModules())
                changed |= m.TickRepair(powered);
            if (changed) UpdatePowerDraw();
        }

        // ------------------------------------------------------------------ PRF storage interface (network-aware)
        // Explicit re-implementation: callers using ILinkableStorageParent (I/O ports, their item tab,
        // advanced I/O checks, the orbital trade list) get the network view. PRF's DSU code calls the
        // class members directly and keeps working on this unit alone. Members not listed here keep
        // PRF's own behaviour.
        List<Thing> ILinkableStorageParent.StoredItems => Network?.AllItems ?? StoredItems;

        int ILinkableStorageParent.StoredItemsCount => Network?.AllItems.Count ?? StoredItemsCount;

        void ILinkableStorageParent.HandleNewItem(Thing item)
        {
            var net = Network;
            var target = net != null ? StorageNetwork.Best(net.members, item) ?? this : this;
            target.HandleNewItem(item);
            net?.InvalidateItemCache();
        }

        bool ILinkableStorageParent.CanReceiveThing(Thing item) => Network?.AnyCanReceive(item) ?? CanReceiveThing(item);

        bool ILinkableStorageParent.OutputItem(Thing item)
        {
            var net = Network;
            var holder = net?.Holder(item) ?? this;
            var result = holder.OutputItem(item);
            net?.InvalidateItemCache();
            return result;
        }

        bool ILinkableStorageParent.HoldsPos(IntVec3 pos) => Network?.HoldsPos(pos) ?? HoldsPos(pos);

        StorageSettings ILinkableStorageParent.GetSettings => Network?.mergedSettings ?? GetSettings;

        bool ILinkableStorageParent.CanReceiveIO => Network?.AnyCanReceiveIO ?? CanReceiveIO;

        string ILinkableStorageParent.GetITabString(int itemsSelected)
        {
            var net = Network;
            if (net == null) return GetITabString(itemsSelected);
            return "PRFC_ITab_Network".Translate(net.name, net.AllItems.Count.ToString(), net.TotalLimit.ToString(),
                itemsSelected.ToString());
        }

        // ------------------------------------------------------------------ UI
        public override string GetInspectString()
        {
            var sb = new StringBuilder();
            // RimWorld's storage text ends with "Stores: item, item, ..." listing every stored item; with
            // hundreds of items that floods the panel, so that line is left out (the rest is kept).
            var baseString = base.GetInspectString();
            if (!baseString.NullOrEmpty())
            {
                var storesPrefix = "StoresThings".Translate().ToString() + ":";
                foreach (var raw in baseString.Split('\n'))
                {
                    var line = raw.TrimEnd('\r');
                    if (line.Length > 0 && !line.StartsWith(storesPrefix)) sb.AppendLine(line);
                }
            }

            var net = Network;
            if (net != null)
                sb.AppendLine("PRFC_Inspect_Network".Translate(net.name, net.members.Count.ToString(),
                    net.AllItems.Count.ToString(), net.TotalLimit.ToString()));

            if (SelfPowered) sb.AppendLine("PRFC_Inspect_SelfPowered".Translate());
            return sb.ToString().TrimEndNewlines();
        }

        private static List<ThingDef> moduleDefs;

        /// <summary>The Mk I module defs, in module type order (power core, repair nanites, cryo).</summary>
        private static List<ThingDef> ModuleDefs => moduleDefs ??= DefDatabase<ThingDef>.AllDefsListForReading
            .Where(d => d.GetModExtension<DefModExtension_DSUModule>()?.tier == 1)
            .OrderBy(d => d.GetModExtension<DefModExtension_DSUModule>().moduleType)
            .ThenBy(d => d.defName)
            .ToList();

        private static List<Designator> moduleButtons;

        /// <summary>The architect menu's button for each module type (its dropdown, or the Mk I's own
        /// button if it has none). Kept once all are found.</summary>
        private static List<Designator> ModuleButtons
        {
            get
            {
                if (moduleButtons != null) return moduleButtons;
                var found = new List<Designator>();
                foreach (var def in ModuleDefs)
                {
                    var button = ArchitectButtonFor(def);
                    if (button != null) found.Add(button);
                }
                if (found.Count == ModuleDefs.Count) moduleButtons = found;
                return found;
            }
        }

        private static Designator ArchitectButtonFor(ThingDef def)
        {
            var category = def.designationCategory;
            if (category == null) return null;
            foreach (var designator in category.AllResolvedDesignators)
            {
                if (designator is Designator_Dropdown dropdown
                    && dropdown.Elements.Any(e => e is Designator_Build b && b.PlacingDef == def)) return dropdown;
                if (designator is Designator_Build build && build.PlacingDef == def) return build;
            }
            return null;
        }

        public override IEnumerable<Gizmo> GetGizmos()
        {
            foreach (var g in base.GetGizmos()) yield return g;
            if (Faction != Faction.OfPlayer) yield break;

            // Build buttons for the modules: the architect menu's own buttons, one per module type (all its
            // tiers in god mode, else just Mk I; hidden until researched, like there).
            foreach (var button in ModuleButtons)
            {
                var shown = Patch_ModuleDropdown_Single.Unwrap(button);   // a plain button when only Mk I is visible
                if (shown.Visible) yield return shown;
            }

            yield return new Command_Action
            {
                defaultLabel = "PRFC_Network_Link".Translate(),
                defaultDesc = "PRFC_Network_LinkDesc".Translate(),
                icon = NetworkLinkTex,
                action = OpenLinkMenu
            };
            if (networkName.NullOrEmpty()) yield break;
            yield return new Command_Action
            {
                defaultLabel = "PRFC_Network_Rename".Translate(),
                defaultDesc = "PRFC_Network_RenameDesc".Translate(networkName),
                icon = NetworkRenameTex,
                action = () =>
                {
                    if (!IsFirstSelected()) return;
                    var oldName = networkName;
                    Find.WindowStack.Add(new Dialog_NameNetwork(oldName, MapComp, newName =>
                    {
                        foreach (var dsu in MapComp.AllDSUs.Where(d => d.networkName == oldName).ToList())
                            dsu.networkName = newName;
                        MapComp.SetDirty();
                    }));
                }
            };
            yield return new Command_Action
            {
                defaultLabel = "PRFC_Network_Leave".Translate(),
                defaultDesc = "PRFC_Network_LeaveDesc".Translate(networkName),
                icon = UnlinkTex,
                action = () =>
                {
                    if (!IsFirstSelected()) return;
                    foreach (var u in SelectedUnits()) u.networkName = null;
                    MapComp?.SetDirty();
                }
            };
        }

        private List<Building_CompactDSU> SelectedUnits() =>
            Find.Selector.SelectedObjects.OfType<Building_CompactDSU>().Where(d => d.Map == Map).ToList();

        /// <summary>With several units selected the gizmo runs once per unit; only the first opens a menu.</summary>
        private bool IsFirstSelected() => SelectedUnits().FirstOrDefault() == this;

        private void OpenLinkMenu()
        {
            if (!IsFirstSelected()) return;
            var units = SelectedUnits();
            var comp = MapComp;
            if (comp == null) return;
            var options = new List<FloatMenuOption>();
            foreach (var net in comp.Networks.OrderBy(n => n.name))
            {
                var target = net.name;
                if (units.All(u => u.networkName == target)) continue;
                options.Add(new FloatMenuOption("PRFC_Network_Join".Translate(target, net.members.Count.ToString()), () =>
                {
                    foreach (var u in units) u.networkName = target;
                    comp.SetDirty();
                }));
            }
            options.Add(new FloatMenuOption("PRFC_Network_New".Translate(), () =>
            {
                Find.WindowStack.Add(new Dialog_NameNetwork(comp.NewNetworkName(), comp, newName =>
                {
                    foreach (var u in units) u.networkName = newName;
                    comp.SetDirty();
                }));
            }));
            Find.WindowStack.Add(new FloatMenu(options));
        }
    }
}
