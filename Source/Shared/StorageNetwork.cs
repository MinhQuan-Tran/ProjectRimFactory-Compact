using System.Collections.Generic;
using RimWorld;
using Verse;

namespace ProjectRimFactoryCompact
{
    /// <summary>
    /// A named group of compact DSUs on one map. Ports bound to any member see the whole network:
    /// the member DSUs answer PRF's storage interface for all of them (see Building_CompactDSU).
    /// Membership comes from each DSU's saved network name, so networks survive gravship jumps.
    /// </summary>
    public class StorageNetwork
    {
        public readonly string name;
        public readonly List<Building_CompactDSU> members = new();

        /// <summary>
        /// Union of the members' filters, highest member priority. One object for the network's
        /// lifetime, because PRF input ports keep a reference to it as their own settings.
        /// </summary>
        public readonly StorageSettings mergedSettings = new StorageSettings();

        private readonly List<Thing> itemCache = new();
        private int itemCacheTick = -1;

        public StorageNetwork(string name)
        {
            this.name = name;
        }

        public int TotalLimit
        {
            get
            {
                var total = 0;
                for (var i = 0; i < members.Count; i++) total += members[i].Limit;
                return total;
            }
        }

        /// <summary>Items in all powered members. Cached for the current tick.</summary>
        public List<Thing> AllItems
        {
            get
            {
                var tick = Find.TickManager.TicksGame;
                if (tick == itemCacheTick) return itemCache;
                itemCacheTick = tick;
                itemCache.Clear();
                for (var i = 0; i < members.Count; i++)
                {
                    var m = members[i];
                    if (m.Spawned && m.Powered) itemCache.AddRange(m.StoredItems);
                }
                return itemCache;
            }
        }

        public void InvalidateItemCache() => itemCacheTick = -1;

        public Building_CompactDSU Holder(Thing item)
        {
            if (item == null) return null;
            for (var i = 0; i < members.Count; i++)
                if (members[i].Spawned && members[i].Position == item.Position) return members[i];
            for (var i = 0; i < members.Count; i++)
                if (members[i].StoredItems.Contains(item)) return members[i];
            return null;
        }

        public bool HoldsPos(IntVec3 pos)
        {
            for (var i = 0; i < members.Count; i++)
                if (members[i].Spawned && members[i].HoldsPos(pos)) return true;
            return false;
        }

        public bool AnyCanReceive(Thing item) => Best(members, item) != null;

        public bool AnyCanReceiveIO
        {
            get
            {
                for (var i = 0; i < members.Count; i++)
                    if (members[i].Spawned && members[i].CanReceiveIO) return true;
                return false;
            }
        }

        /// <summary>Highest storage priority first, then most free space.</summary>
        public static Building_CompactDSU Best(IEnumerable<Building_CompactDSU> candidates, Thing item)
        {
            Building_CompactDSU best = null;
            foreach (var dsu in candidates)
            {
                if (!dsu.Spawned || !dsu.CanReceiveThing(item)) continue;
                if (best == null) { best = dsu; continue; }
                var p = dsu.settings.Priority;
                var bp = best.settings.Priority;
                if (p > bp || (p == bp && dsu.FreeSpace > best.FreeSpace)) best = dsu;
            }
            return best;
        }

        public void RebuildSettings()
        {
            if (members.Count == 0) return;
            mergedSettings.CopyFrom(members[0].settings);
            for (var i = 1; i < members.Count; i++)
            {
                var s = members[i].settings;
                if (s == null) continue;
                foreach (var def in s.filter.AllowedThingDefs) mergedSettings.filter.SetAllow(def, true);
                if (s.Priority > mergedSettings.Priority) mergedSettings.Priority = s.Priority;
            }
            if (members.Count > 1)
            {
                mergedSettings.filter.AllowedHitPointsPercents = FloatRange.ZeroToOne;
                mergedSettings.filter.AllowedQualityLevels = QualityRange.All;
            }
        }
    }
}
