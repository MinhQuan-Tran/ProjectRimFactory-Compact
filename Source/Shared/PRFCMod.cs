using HarmonyLib;
using ProjectRimFactory.Storage.Editables;
using UnityEngine;
using Verse;

namespace ProjectRimFactoryCompact
{
    /// <summary>Settings for Project RimFactory - Compact.</summary>
    public class PRFCSettings : ModSettings
    {
        /// <summary>Compact DSU capacity as a fraction of PRF's DSU limit (0.1 - 1.0).</summary>
        public float capacityRatio = 0.5f;
        /// <summary>Animate the compact DSU modules (power core arrows, cryo fan).</summary>
        public bool animateModules = true;

        public override void ExposeData()
        {
            base.ExposeData();
            Scribe_Values.Look(ref capacityRatio, "capacityRatio", 0.5f);
            Scribe_Values.Look(ref animateModules, "animateModules", true);
        }
    }

    public class PRFCMod : Mod
    {
        public static PRFCSettings Settings;

        public PRFCMod(ModContentPack content) : base(content)
        {
            Settings = GetSettings<PRFCSettings>();
            new Harmony("minhquantran.projectrimfactorycompact").PatchAll();
        }

        public override string SettingsCategory() => "PRFC_Settings_Category".Translate();

        public override void DoSettingsWindowContents(Rect inRect)
        {
            var listing = new Listing_Standard();
            listing.Begin(inRect);
            listing.Label("PRFC_Settings_Capacity".Translate(
                Settings.capacityRatio.ToStringPercent(), CompactCapacity.PRFLimit.ToString(),
                CompactCapacity.LimitFor(Settings.capacityRatio).ToString()));
            var value = listing.Slider(Settings.capacityRatio, 0.1f, 1f);
            value = Mathf.Clamp(Mathf.Round(value * 20f) / 20f, 0.1f, 1f);   // 5% steps
            if (!Mathf.Approximately(value, Settings.capacityRatio))
            {
                Settings.capacityRatio = value;
                CompactCapacity.Apply();
            }
            listing.Gap();
            listing.Label("PRFC_Settings_CapacityDesc".Translate());
            listing.GapLine();
            listing.CheckboxLabeled("PRFC_Settings_Animate".Translate(), ref Settings.animateModules,
                "PRFC_Settings_AnimateDesc".Translate());
            listing.End();
        }
    }

    /// <summary>
    /// Keeps the compact DSU's stack limit at (PRF's DSU limit x the ratio in settings).
    /// PRF's own limit setting patches its DSU def at load time, so it is read here after that.
    /// Spawned DSUs read the limit from their def, so changing it applies to all of them at once.
    /// </summary>
    [StaticConstructorOnStartup]
    public static class CompactCapacity
    {
        private const string PRFDsuDefName = "PRF_DigitalStorageUnit_I";

        static CompactCapacity()
        {
            Apply();
        }

        public static int PRFLimit =>
            DefDatabase<ThingDef>.GetNamedSilentFail(PRFDsuDefName)?.GetModExtension<DefModExtension_Crate>()?.limit ?? 768;

        public static int LimitFor(float ratio) => Mathf.Max(1, Mathf.FloorToInt(PRFLimit * ratio + 0.0001f));

        public static void Apply()
        {
            var limit = LimitFor(PRFCMod.Settings?.capacityRatio ?? 0.5f);
            var prfExt = DefDatabase<ThingDef>.GetNamedSilentFail(PRFDsuDefName)?.GetModExtension<DefModExtension_Crate>();
            foreach (var def in DefDatabase<ThingDef>.AllDefsListForReading)
            {
                if (def.thingClass == null || !typeof(Building_CompactDSU).IsAssignableFrom(def.thingClass)) continue;
                var ext = def.GetModExtension<DefModExtension_Crate>();
                if (ext == null) continue;
                if (ReferenceEquals(ext, prfExt)) ext = OwnCopy(def, ext);   // never change PRF's own DSU
                ext.limit = limit;
                // PRF's DSU only takes items through I/O ports. The compact unit also lets pawns store
                // items in it and take them out directly; PRF's per-unit "pawn access" switch still works.
                ext.forbidPawnAccess = false;
                // RimWorld only lets a pawn drop an item into a storage cell holding fewer items than
                // the building's maxItemsInCell (default 1). PRF's 3x3 DSU keeps its items on one cell
                // and pawns use the other eight; the 1x1 unit has just the one, so allow its whole
                // capacity there. The unit's own capacity check still decides when it is full.
                if (def.building != null) def.building.maxItemsInCell = Mathf.Max(def.building.maxItemsInCell, limit + 1);
            }
        }

        /// <summary>Gives a def its own copy of a crate extension it shares with another def.</summary>
        private static DefModExtension_Crate OwnCopy(ThingDef def, DefModExtension_Crate shared)
        {
            var copy = new DefModExtension_Crate
            {
                limit = shared.limit,
                destroyContainsItems = shared.destroyContainsItems,
                hideItems = shared.hideItems,
                forbidPawnAccess = shared.forbidPawnAccess,
                hideRightClickMenus = shared.hideRightClickMenus
            };
            def.modExtensions[def.modExtensions.IndexOf(shared)] = copy;
            return copy;
        }
    }
}
