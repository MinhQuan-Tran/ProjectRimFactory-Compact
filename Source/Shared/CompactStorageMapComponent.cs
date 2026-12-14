using System.Collections.Generic;
using System.Linq;
using RimWorld;
using UnityEngine;
using Verse;

namespace ProjectRimFactoryCompact
{
    /// <summary>
    /// Per-map bookkeeping for compact DSUs:
    /// - which modules belong to which DSU (chains of side-touching modules, nearest DSU wins,
    ///   ties go to the DSU built first), and which of them are active (one per type; every repair nanites module);
    /// - storage networks, grouped by the network name each DSU saves;
    /// - which cells are protected by an active cryo module.
    /// Everything is rebuilt lazily when a DSU or module spawns, despawns or changes network.
    /// </summary>
    public class CompactStorageMapComponent : MapComponent
    {
        /// <summary>Cryo-protected cells per map, read by the rot / dissolution patches every tick.</summary>
        public static readonly Dictionary<Map, Dictionary<IntVec3, Building_CompactDSU>> CryoCells = new();

        private readonly List<Building_CompactDSU> dsus = new();
        private readonly List<Building_DSUModule> modules = new();
        private readonly Dictionary<Building_CompactDSU, List<Building_DSUModule>> groups = new();
        private readonly Dictionary<string, StorageNetwork> networks = new();
        private bool dirty = true;

        public CompactStorageMapComponent(Map map) : base(map)
        {
        }

        public static CompactStorageMapComponent For(Map map) => map?.GetComponent<CompactStorageMapComponent>();

        public IEnumerable<StorageNetwork> Networks
        {
            get
            {
                EnsureUpToDate();
                return networks.Values;
            }
        }

        public IReadOnlyList<Building_CompactDSU> AllDSUs => dsus;

        public void Register(Building_CompactDSU dsu)
        {
            if (!dsus.Contains(dsu)) dsus.Add(dsu);
            SetDirty();
        }

        public void Deregister(Building_CompactDSU dsu)
        {
            dsus.Remove(dsu);
            SetDirty();
        }

        public void Register(Building_DSUModule module)
        {
            if (!modules.Contains(module)) modules.Add(module);
            SetDirty();
        }

        public void Deregister(Building_DSUModule module)
        {
            modules.Remove(module);
            SetDirty();
        }

        public void SetDirty() => dirty = true;

        /// <summary>A module's chosen unit, kept for a module built on the same tile in the same tick
        /// (an upgrade replacing it), so the upgraded module stays with that unit.</summary>
        private readonly Dictionary<IntVec3, (Building_CompactDSU unit, int tick)> leftChoices = new();

        public void RememberLeftChoice(IntVec3 cell, Building_CompactDSU unit) =>
            leftChoices[cell] = (unit, Find.TickManager.TicksGame);

        public Building_CompactDSU TakeLeftChoice(IntVec3 cell)
        {
            if (!leftChoices.TryGetValue(cell, out var left)) return null;
            leftChoices.Remove(cell);
            return left.tick == Find.TickManager.TicksGame ? left.unit : null;
        }

        public List<Building_DSUModule> ModulesOf(Building_CompactDSU dsu)
        {
            EnsureUpToDate();
            return groups.TryGetValue(dsu, out var list) ? list : null;
        }

        /// <summary>The active module of a type in a DSU's group, or null (the first one, for repair nanites).</summary>
        public DefModExtension_DSUModule ActiveModule(Building_CompactDSU dsu, DSUModuleType type)
        {
            var list = ModulesOf(dsu);
            if (list == null) return null;
            for (var i = 0; i < list.Count; i++)
            {
                var m = list[i];
                if (m.active && m.Ext != null && m.Ext.moduleType == type) return m.Ext;
            }
            return null;
        }

        /// <summary>The group a compact DSU tile belongs to: a unit is its own group, a module belongs to
        /// the unit it is linked to (null when it is not linked). Null for anything else.</summary>
        private static readonly Color MachineOutlineColor = new Color(0.55f, 0.85f, 1f);
        private static readonly List<IntVec3> outlineCells = new List<IntVec3>();

        /// <summary>
        /// Draws one outline round the whole machine a selected unit or module belongs to: the unit plus
        /// every active module linked to it. Nothing for a module that isn't part of a machine.
        /// </summary>
        public static void DrawMachineOutline(Thing selected)
        {
            if (selected == null || !selected.Spawned) return;
            var dsu = GroupOf(selected);
            if (dsu == null || !dsu.Spawned || !PartOfMachine(selected)) return;
            outlineCells.Clear();
            foreach (var c in dsu.OccupiedRect()) outlineCells.Add(c);
            var modules = For(dsu.Map)?.ModulesOf(dsu);
            if (modules != null)
            {
                for (var i = 0; i < modules.Count; i++)
                {
                    if (!modules[i].Spawned || !modules[i].active) continue;
                    foreach (var c in modules[i].OccupiedRect()) outlineCells.Add(c);
                }
            }
            GenDraw.DrawFieldEdges(outlineCells, MachineOutlineColor);
        }

        public static Building_CompactDSU GroupOf(Thing t)
        {
            if (t is Building_CompactDSU dsu) return dsu;
            if (t is Building_DSUModule module)
            {
                if (module.Spawned) For(module.Map)?.EnsureUpToDate();
                return module.owner;
            }
            return null;
        }

        /// <summary>A unit, or a module that is active in its unit's group (an inactive module stands apart).</summary>
        public static bool PartOfMachine(Thing t) => !(t is Building_DSUModule module) || module.active;

        /// <summary>
        /// Whether a unit or module's art joins up with the tile at <paramref name="c"/>: only with a unit
        /// or active module of the same group. So a module doesn't look attached to a unit it isn't linked
        /// to (or is inactive in), and two units side by side stay separate.
        /// </summary>
        public static bool LinksVisually(Thing parent, IntVec3 c)
        {
            var map = parent.Map;
            if (map == null || !c.InBounds(map)) return false;
            var group = GroupOf(parent);
            if (group == null || !PartOfMachine(parent)) return false;
            var things = c.GetThingList(map);
            for (var i = 0; i < things.Count; i++)
            {
                var t = things[i];
                if ((t is Building_CompactDSU || t is Building_DSUModule) && GroupOf(t) == group && PartOfMachine(t)) return true;
            }
            return false;
        }

        /// <summary>Every active module of a type in a DSU's group (several for repair nanites).</summary>
        public IEnumerable<Building_DSUModule> ActiveModules(Building_CompactDSU dsu, DSUModuleType type)
        {
            var list = ModulesOf(dsu);
            if (list == null) yield break;
            for (var i = 0; i < list.Count; i++)
            {
                var m = list[i];
                if (m.active && m.Ext != null && m.Ext.moduleType == type) yield return m;
            }
        }

        public StorageNetwork NetworkOf(Building_CompactDSU dsu)
        {
            if (dsu.networkName.NullOrEmpty()) return null;
            EnsureUpToDate();
            return networks.TryGetValue(dsu.networkName, out var net) ? net : null;
        }

        public bool NetworkNameInUse(string name)
        {
            EnsureUpToDate();
            return networks.ContainsKey(name);
        }

        public string NewNetworkName()
        {
            EnsureUpToDate();
            for (var i = 1; ; i++)
            {
                var name = "PRFC_Network_DefaultName".Translate(i.ToString()).ToString();
                if (!networks.ContainsKey(name)) return name;
            }
        }

        public void EnsureUpToDate()
        {
            if (!dirty) return;
            dirty = false;
            RebuildGroups();
            RebuildNetworks();
            RebuildCryoCells();
        }

        /// <summary>
        /// Works out which unit each module belongs to and which modules are active.
        /// Each module goes to its nearest unit (side-touching chains; ties go to the unit built first).
        /// In each unit's group one module per type is active: the highest tier, the closest on a tie,
        /// except repair nanites, which are all active (each repairing its own item, or helping on one).
        /// The others of that type are inactive and break the chain: they aren't part of the machine and
        /// nothing links through them (modules behind them can still reach a unit another way).
        /// Since taking modules out can cut others off, the active one is the highest tier that still
        /// reaches the unit without the others of its type; and if a type is left with nothing active,
        /// the best inactive one touching the machine is brought back. Repeated until nothing changes.
        /// A module the player linked to a chosen unit (<see cref="Building_DSUModule.chosenUnit"/>) only
        /// joins that unit; if that unit can't reach it, it goes back to the nearest unit.
        /// </summary>
        private void RebuildGroups()
        {
            var before = new Dictionary<Building_DSUModule, (Building_CompactDSU owner, bool active)>();
            for (var i = 0; i < modules.Count; i++) before[modules[i]] = (modules[i].owner, modules[i].active);

            var units = dsus.Where(d => d.Spawned).OrderBy(d => d.thingIDNumber).ToList();
            var choiceFailed = new HashSet<Building_DSUModule>();   // chosen unit can't reach them: nearest instead
            for (var attempt = 0; attempt <= modules.Count; attempt++)
            {
                AssignGroups(units, choiceFailed);
                var failed = false;
                foreach (var module in modules)
                {
                    var chosen = ChosenUnit(module, choiceFailed);
                    if (chosen != null && module.owner != chosen && choiceFailed.Add(module)) failed = true;
                }
                if (!failed) break;
            }

            // The art links only active tiles of the same group (Patch_GraphicLinked_ShouldLinkWith):
            // redraw modules that changed group or became (in)active, and their neighbours. Queued for the
            // next frame: this often runs while the map is drawing (even its very first draw on load,
            // before its sections exist), and asking for a redraw then fails.
            foreach (var pair in before)
            {
                var module = pair.Key;
                if ((module.owner != pair.Value.owner || module.active != pair.Value.active) && module.Spawned)
                    pendingRedraw.Add(module.Position);
            }
        }

        /// <summary>Tiles to redraw on the next frame (see the end of <see cref="RebuildGroups"/>).</summary>
        private readonly HashSet<IntVec3> pendingRedraw = new HashSet<IntVec3>();

        public override void MapComponentUpdate()
        {
            base.MapComponentUpdate();
            if (pendingRedraw.Count == 0 || map.mapDrawer == null) return;
            foreach (var cell in pendingRedraw)
                if (cell.InBounds(map)) map.mapDrawer.MapMeshDirty(cell, MapMeshFlagDefOf.Things, true, false);
            pendingRedraw.Clear();
        }

        /// <summary>The unit the player linked a module to, if it is on this map and still counts.</summary>
        private Building_CompactDSU ChosenUnit(Building_DSUModule module, HashSet<Building_DSUModule> choiceFailed)
        {
            var chosen = module.chosenUnit;
            if (chosen == null || !chosen.Spawned || chosen.Map != map || choiceFailed.Contains(module)) return null;
            return chosen;
        }

        /// <summary>One go at grouping: nearest units, chosen units, and one active module per type.</summary>
        private void AssignGroups(List<Building_CompactDSU> units, HashSet<Building_DSUModule> choiceFailed)
        {
            var blocked = new Dictionary<Building_DSUModule, Building_CompactDSU>();   // inactive -> the unit that has its type
            var order = new Dictionary<Building_DSUModule, int>();                      // how close (breadth-first order)
            for (var pass = 0; pass < 2 * modules.Count + 2; pass++)                    // the cap is only a safeguard
            {
                AssignNearest(units, blocked, order, choiceFailed);
                var changed = false;
                foreach (var dsu in units)
                {
                    var list = groups[dsu];
                    var byType = list.Where(m => m.Ext != null && m.Ext.moduleType != DSUModuleType.Nanites)
                        .GroupBy(m => m.Ext.moduleType).Where(g => g.Count() > 1).ToList();
                    foreach (var sameType in byType)
                    {
                        var same = sameType.ToList();
                        var best = same.OrderByDescending(m => m.Ext.tier).ThenBy(m => order[m])
                                       .FirstOrDefault(c => ReachesUnit(dsu, c, list, same))
                                   ?? same.OrderBy(m => order[m]).First();
                        foreach (var m in same)
                            if (m != best) blocked[m] = dsu;
                        changed = true;
                    }
                    if (BringBackMissingTypes(dsu, list, blocked)) changed = true;
                }
                if (!changed) break;
            }

            // An inactive module stays with the unit that has its type (unless another unit took it), so
            // its inspect text can say which one.
            foreach (var pair in blocked)
            {
                var module = pair.Key;
                if (module.owner != null || !module.Spawned || !groups.ContainsKey(pair.Value)) continue;
                module.owner = pair.Value;
                module.active = false;
                groups[pair.Value].Add(module);
            }
        }

        /// <summary>
        /// Multi-source breadth-first search over side-touching modules, starting from every unit at once
        /// in build order, so each module goes to its nearest unit and ties go to the older one. Blocked
        /// (inactive) modules are skipped and links don't pass through them; a module linked to a chosen
        /// unit is only taken by that unit.
        /// </summary>
        private void AssignNearest(List<Building_CompactDSU> units, Dictionary<Building_DSUModule, Building_CompactDSU> blocked,
            Dictionary<Building_DSUModule, int> order, HashSet<Building_DSUModule> choiceFailed)
        {
            for (var i = 0; i < modules.Count; i++)
            {
                modules[i].owner = null;
                modules[i].active = false;
            }
            groups.Clear();
            order.Clear();
            var queue = new Queue<(IntVec3 cell, Building_CompactDSU dsu)>();
            foreach (var dsu in units)
            {
                groups[dsu] = new List<Building_DSUModule>();
                queue.Enqueue((dsu.Position, dsu));
            }
            while (queue.Count > 0)
            {
                var (cell, dsu) = queue.Dequeue();
                for (var d = 0; d < 4; d++)
                {
                    var next = cell + GenAdj.CardinalDirections[d];
                    if (!next.InBounds(map)) continue;
                    var module = next.GetFirstThing<Building_DSUModule>(map);
                    if (module == null || module.owner != null || !module.Spawned || blocked.ContainsKey(module)) continue;
                    var chosen = ChosenUnit(module, choiceFailed);
                    if (chosen != null && chosen != dsu) continue;                          // waits for the unit it was linked to
                    module.owner = dsu;
                    module.active = module.Ext != null;
                    order[module] = order.Count;
                    groups[dsu].Add(module);
                    queue.Enqueue((next, dsu));
                }
            }
        }

        /// <summary>Whether a module still reaches its unit through the group's modules when the other
        /// modules of its type are taken out of the chain.</summary>
        private static bool ReachesUnit(Building_CompactDSU dsu, Building_DSUModule target, List<Building_DSUModule> group,
            List<Building_DSUModule> sameType)
        {
            var cells = new HashSet<IntVec3>();
            foreach (var m in group)
                if (m == target || !sameType.Contains(m)) cells.Add(m.Position);
            var seen = new HashSet<IntVec3> { dsu.Position };
            var queue = new Queue<IntVec3>();
            queue.Enqueue(dsu.Position);
            while (queue.Count > 0)
            {
                var cell = queue.Dequeue();
                if (cell == target.Position) return true;
                for (var d = 0; d < 4; d++)
                {
                    var next = cell + GenAdj.CardinalDirections[d];
                    if (cells.Contains(next) && seen.Add(next)) queue.Enqueue(next);
                }
            }
            return false;
        }

        /// <summary>
        /// A type this unit made inactive but no longer has any of (the active one got cut off): brings back
        /// the highest tier inactive one of that type that touches the machine. True if any came back.
        /// </summary>
        private static bool BringBackMissingTypes(Building_CompactDSU dsu, List<Building_DSUModule> group,
            Dictionary<Building_DSUModule, Building_CompactDSU> blocked)
        {
            var near = new HashSet<IntVec3> { dsu.Position };
            var have = new HashSet<DSUModuleType>();
            foreach (var m in group)
            {
                near.Add(m.Position);
                if (m.Ext != null) have.Add(m.Ext.moduleType);
            }
            var back = new Dictionary<DSUModuleType, Building_DSUModule>();
            foreach (var pair in blocked)
            {
                var m = pair.Key;
                if (pair.Value != dsu || m.Ext == null || have.Contains(m.Ext.moduleType)) continue;
                var touches = false;
                for (var d = 0; d < 4 && !touches; d++) touches = near.Contains(m.Position + GenAdj.CardinalDirections[d]);
                if (!touches) continue;
                if (!back.TryGetValue(m.Ext.moduleType, out var current) || m.Ext.tier > current.Ext.tier)
                    back[m.Ext.moduleType] = m;
            }
            foreach (var m in back.Values) blocked.Remove(m);
            return back.Count > 0;
        }

        private void RebuildNetworks()
        {
            foreach (var net in networks.Values) net.members.Clear();
            foreach (var dsu in dsus)
            {
                if (!dsu.Spawned || dsu.networkName.NullOrEmpty()) continue;
                if (!networks.TryGetValue(dsu.networkName, out var net))
                {
                    net = new StorageNetwork(dsu.networkName);
                    networks[dsu.networkName] = net;
                }
                net.members.Add(dsu);
            }
            foreach (var key in networks.Where(kv => kv.Value.members.Count == 0).Select(kv => kv.Key).ToList())
                networks.Remove(key);
            foreach (var net in networks.Values)
            {
                net.members.SortBy(m => m.thingIDNumber);
                net.RebuildSettings();
            }
        }

        private void RebuildCryoCells()
        {
            if (!CryoCells.TryGetValue(map, out var cells))
            {
                cells = new Dictionary<IntVec3, Building_CompactDSU>();
                CryoCells[map] = cells;
            }
            cells.Clear();
            foreach (var dsu in groups.Keys)
            {
                if (ActiveModule(dsu, DSUModuleType.Cryo) != null) cells[dsu.Position] = dsu;
            }
            if (cells.Count == 0) CryoCells.Remove(map);
        }

        public override void FinalizeInit()
        {
            base.FinalizeInit();
            // Drop entries for maps that no longer exist (e.g. after loading another save).
            foreach (var m in CryoCells.Keys.Where(m => !Find.Maps.Contains(m)).ToList()) CryoCells.Remove(m);
            SetDirty();
        }

        public override void MapComponentTick()
        {
            base.MapComponentTick();
            EnsureUpToDate();
            // Merged filters follow changes to members' storage settings.
            if (Find.TickManager.TicksGame % 250 == 0)
            {
                foreach (var net in networks.Values) net.RebuildSettings();
            }
        }

        /// <summary>Best compact DSU on this map to receive an item: highest storage priority, then most free space.</summary>
        public Building_CompactDSU BestDSUFor(Thing item)
        {
            EnsureUpToDate();
            return StorageNetwork.Best(dsus, item);
        }
    }
}
