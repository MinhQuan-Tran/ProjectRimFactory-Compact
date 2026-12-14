using RimWorld;
using Verse;

namespace ProjectRimFactoryCompact
{
    /// <summary>
    /// Wall ports can't be placed on a tile that already holds storage (a shelf, another storage building,
    /// or the blueprint or frame of one): the port is storage too, and two on one tile break hauling there.
    /// The other way round is Patch_NoStorageOnWallPort.
    /// </summary>
    public class PlaceWorker_NoStorageUnderWallPort : PlaceWorker
    {
        public override AcceptanceReport AllowsPlacing(BuildableDef checkingDef, IntVec3 loc, Rot4 rot, Map map,
            Thing thingToIgnore = null, Thing thing = null)
        {
            if (map == null || !loc.InBounds(map)) return true;
            var things = loc.GetThingList(map);
            for (var i = 0; i < things.Count; i++)
            {
                var t = things[i];
                if (t == thingToIgnore || t == thing) continue;
                var def = WallPortRules.BuiltDef(t);
                if (WallPortRules.IsStorage(def) && !WallPortRules.IsWallPortDef(def))
                    return "PRFC_NoWallPortOnStorage".Translate().Resolve();
            }
            return true;
        }
    }
}
