using System.Collections.Generic;
using System.Linq;
using System.Text;
using RimWorld;
using UnityEngine;
using Verse;

namespace ProjectRimFactoryCompact
{
    public enum DSUModuleType
    {
        PowerCell,
        Nanites,
        Cryo
    }

    /// <summary>
    /// One moving (or still) part drawn over a module: a tile-sized texture with the pivot at its
    /// centre, turned about it while the module works. The atlas leaves the part out.
    /// </summary>
    public class ModuleAnimPart
    {
        public string texPath;
        /// <summary>Degrees per tick while working; positive turns clockwise on screen, 0 = still.
        /// Use multiples of 0.025 so the animation loops cleanly (see AnimLoopTicks).</summary>
        public float speed;
        /// <summary>Where the pivot sits relative to the tile centre, in tiles (x right, y up).</summary>
        public Vector2 offset;

        private Material mat;
        public Material Mat => mat ??= MaterialPool.MatFrom(texPath, ShaderDatabase.Transparent);
    }

    /// <summary>
    /// Repair nanites scanner screen: the item being repaired is shown on the module, with a scan line
    /// at its health level, a wash below it and emitter heads riding rails at the line's height. The
    /// atlas holds the still hardware; these parts are drawn over it every frame. Positions are in
    /// tiles from the tile centre (x right, y up); textures are texPrefix + Wash, Line, HeadL, HeadR,
    /// ConeL, ConeR, Idle, Sparkles (the optional ones may be missing). Values come from
    /// Tools/Textures/make_compact.py.
    /// </summary>
    public class ModuleScreen
    {
        public string texPrefix;
        public Vector2 screenMin;
        public Vector2 screenMax;
        /// <summary>Centre x of each rail (one or two); heads ride these.</summary>
        public List<float> railX = new List<float>();
        public float railWidth;
        /// <summary>Where the heads rest while there is nothing to scan.</summary>
        public float parkY;
        public float itemSize;
        public float idleSize;
        public float headSize;
        public float lineHeight;
        /// <summary>Gap between the line at 0% / 100% health and the screen's bottom / top.</summary>
        public float lineInset;
        /// <summary>How far the wash fades out below the line; 0 = a flat fill to the screen's bottom.</summary>
        public float washLength;
        /// <summary>Light cones from the lenses (zero = none).</summary>
        public Vector2 coneSize;

        private bool loaded;
        public Material wash, line, coneL, coneR, headL, headR, idle, sparkles;

        /// <summary>Loads the materials on first use (main thread, while drawing).</summary>
        public void EnsureLoaded()
        {
            if (loaded) return;
            loaded = true;
            wash = Mat("Wash");
            line = Mat("Line");
            coneL = Mat("ConeL");
            coneR = Mat("ConeR");
            headL = Mat("HeadL");
            headR = Mat("HeadR");
            idle = Mat("Idle");
            sparkles = Mat("Sparkles");
        }

        private Material Mat(string suffix)
        {
            var tex = ContentFinder<Texture2D>.Get(texPrefix + suffix, false);
            return tex == null ? null : MaterialPool.MatFrom(new MaterialRequest(tex, ShaderDatabase.Transparent));
        }
    }

    /// <summary>What a module does at its tier. Each tier is its own ThingDef.</summary>
    public class DefModExtension_DSUModule : DefModExtension
    {
        public DSUModuleType moduleType;
        /// <summary>1 = Mk I.</summary>
        public int tier = 1;
        /// <summary>The def this module is upgraded to (built over it with the replace system); null at the final tier.</summary>
        public ThingDef nextTier;

        /// <summary>Power cell: fraction of the 10 W per stored stack that is removed.</summary>
        public float powerReduction;
        /// <summary>Power cell Mk IV: the DSU group needs no power at all (keeps working in outages and solar flares).</summary>
        public bool selfPowered;
        /// <summary>Nanites: fraction of max HP repaired on each damaged stored item per hour.</summary>
        public float repairPerHour;
        /// <summary>Extra power in W (cryo: always while active; nanites: only while repairing).</summary>
        public float extraPower;
        /// <summary>Cryo Mk II: removes food poisoning chance from stored meals.</summary>
        public bool sterilise;
        /// <summary>
        /// Parts drawn over the module every frame, in order (power core arrows; cryo fan blades and
        /// grille). Needs drawerType MapMeshAndRealTime on the def.
        /// </summary>
        public List<ModuleAnimPart> animParts;
        /// <summary>Repair nanites: the scanner screen drawn over the module (see <see cref="ModuleScreen"/>).
        /// Needs drawerType MapMeshAndRealTime on the def.</summary>
        public ModuleScreen screen;

        private static readonly string[] Roman = { "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X" };

        /// <summary>"Mk II" etc., matching the module labels.</summary>
        public string TierLabel => "PRFC_Tier".Translate(tier >= 1 && tier <= Roman.Length ? Roman[tier - 1] : tier.ToString());

        public override IEnumerable<string> ConfigErrors()
        {
            foreach (var e in base.ConfigErrors()) yield return e;
            if (tier < 1) yield return "tier must be 1 or higher";
            if (screen != null && screen.texPrefix.NullOrEmpty()) yield return "screen without texPrefix";
            if (screen != null && (screen.railX == null || screen.railX.Count == 0)) yield return "screen without railX";
            if (animParts == null) yield break;
            foreach (var part in animParts)
            {
                if (part.texPath.NullOrEmpty()) yield return "animParts entry without texPath";
                var turns = part.speed * Building_DSUModule.AnimLoopTicks / 360f;
                if (Mathf.Abs(turns - Mathf.Round(turns)) > 0.001f)
                    yield return $"animParts {part.texPath}: speed {part.speed} does not loop cleanly (use multiples of 0.025)";
            }
        }
    }

    /// <summary>
    /// A compact DSU upgrade module. Modules link to a compact DSU by touching it or another
    /// linked module on a side (chains can branch). Linking is worked out by
    /// <see cref="CompactStorageMapComponent"/>; a module only stores which DSU it ended up with.
    /// </summary>
    public class Building_DSUModule : Building
    {
        /// <summary>The DSU this module is linked to, or null. Set by the map component.</summary>
        public Building_CompactDSU owner;
        /// <summary>False when another module of the same type is already active in the group
        /// (never for repair nanites: every one is active).</summary>
        public bool active;
        /// <summary>The unit the player linked this module to (null = the nearest unit). Saved.</summary>
        public Building_CompactDSU chosenUnit;

        /// <summary>Repair nanites: the item this module is repairing, kept until it is fully repaired. Saved.</summary>
        private Thing repairTarget;
        /// <summary>Repair nanites: repaired something in the last hour (adds its power draw). Saved.</summary>
        public bool repairing;

        private DefModExtension_DSUModule ext;
        public DefModExtension_DSUModule Ext => ext ??= def.GetModExtension<DefModExtension_DSUModule>();

        /// <summary>
        /// Most game ticks the animation advances in one frame. At high game speeds it tops out here
        /// rather than jumping so far each frame that the parts seem to stand still or run backwards.
        /// </summary>
        private const int MaxTicksPerFrame = 3;
        /// <summary>The animation clock wraps here; with speeds in multiples of 0.025 deg/tick every
        /// part has made whole turns by then, so nothing jumps (and the float stays precise).</summary>
        public const int AnimLoopTicks = 14400;
        /// <summary>Ticks this module has spent working, wrapped at AnimLoopTicks.</summary>
        private float animTicks;
        private int animLastTick = -1;

        /// <summary>Animated parts move while linked to a working DSU (powered, or self-powered by a Mk IV power core).</summary>
        private bool Working => owner != null && active && owner.Spawned && owner.Powered;

        protected override void DrawAt(Vector3 drawLoc, bool flip = false)
        {
            // The module itself is printed in the map mesh (linked graphic); only its moving parts
            // (and any still part over them) are drawn here, every frame.
            var screen = Ext?.screen;
            if (screen != null)
            {
                DrawScreen(drawLoc, screen);
                return;
            }
            var parts = Ext?.animParts;
            if (parts.NullOrEmpty()) return;
            AdvanceAnimation();
            for (var i = 0; i < parts.Count; i++)
            {
                var part = parts[i];
                var pos = new Vector3(drawLoc.x + part.offset.x, drawLoc.y + Altitudes.AltInc * (0.5f + 0.05f * i),
                    drawLoc.z + part.offset.y);
                var angle = part.speed * animTicks % 360f;
                Graphics.DrawMesh(MeshPool.plane10, pos, Quaternion.AngleAxis(angle, Vector3.up), part.Mat, 0);
            }
        }

        // ------------------------------------------------------------------ repair nanites screen
        // Heights above the module, in steps of Altitudes.AltInc: behind the item, the item, over it.
        private const float AltWash = 0.30f, AltCone = 0.32f, AltItem = 0.40f, AltLine = 0.50f, AltHead = 0.52f, AltSparkle = 0.54f;

        /// <summary>The item shown on the screen, looked up again every half second (or sooner once it is
        /// repaired or gone), so the screen doesn't search the unit's items every frame.</summary>
        private Thing shownTarget;
        private int shownTargetTick = NoShownTarget;
        private const int NoShownTarget = -99999;

        private Thing ShownTarget
        {
            get
            {
                var now = Find.TickManager.TicksGame;
                var stale = shownTarget != null && (shownTarget.Destroyed || shownTarget.HitPoints >= shownTarget.MaxHitPoints);
                if (stale || now - shownTargetTick >= 30 || now < shownTargetTick)
                {
                    shownTarget = RepairTarget;
                    shownTargetTick = now;
                }
                return shownTarget;
            }
        }

        /// <summary>
        /// While linked and powered: the item being repaired with the scan line at its health, or the idle
        /// wrench when nothing needs repair. The emitter heads are always there (parked at the bottom
        /// when there is nothing to scan); unlinked or unpowered, the screen is dark.
        /// </summary>
        private void DrawScreen(Vector3 loc, ModuleScreen s)
        {
            s.EnsureLoaded();
            var on = owner != null && active && owner.Spawned && owner.Powered;
            var item = on ? ShownTarget : null;
            if (item == null)
            {
                if (on) DrawBox(s.idle, loc, 0f, 0f, s.idleSize, s.idleSize, AltItem);
                DrawHeads(s, loc, s.parkY);
                return;
            }
            float x0 = s.screenMin.x, z0 = s.screenMin.y, x1 = s.screenMax.x, z1 = s.screenMax.y;
            float w = x1 - x0, cx = (x0 + x1) / 2f;
            var hp = Mathf.Clamp01((float)item.HitPoints / Mathf.Max(1, item.MaxHitPoints));
            var lineZ = z0 + s.lineInset + (z1 - z0 - 2f * s.lineInset) * hp;
            var washH = s.washLength <= 0f ? lineZ - z0 : Mathf.Min(s.washLength, lineZ - z0);
            if (washH > 0.001f) DrawBox(s.wash, loc, cx, lineZ - washH / 2f, w, washH, AltWash);
            if (s.coneSize.x > 0f && s.railX.Count >= 2)
            {
                var half = s.railWidth / 2f + s.coneSize.x / 2f;
                DrawBox(s.coneL, loc, s.railX[0] + half, lineZ, s.coneSize.x, s.coneSize.y, AltCone);
                DrawBox(s.coneR, loc, s.railX[1] - half, lineZ, s.coneSize.x, s.coneSize.y, AltCone);
            }
            DrawItem(item, loc, s.itemSize);
            DrawBox(s.line, loc, cx, lineZ, w, s.lineHeight, AltLine);
            DrawHeads(s, loc, lineZ);
            DrawBox(s.sparkles, loc, cx, (z0 + z1) / 2f, w, z1 - z0, AltSparkle);
        }

        private static void DrawHeads(ModuleScreen s, Vector3 loc, float z)
        {
            DrawBox(s.headL, loc, s.railX[0], z, s.headSize, s.headSize, AltHead);
            if (s.railX.Count >= 2) DrawBox(s.headR, loc, s.railX[1], z, s.headSize, s.headSize, AltHead);
        }

        /// <summary>The item as it looks on the map (its own graphic and colour), fitted in a square.</summary>
        private static void DrawItem(Thing item, Vector3 loc, float size)
        {
            var graphic = item.Graphic;
            var mat = graphic?.MatSingleFor(item);
            if (mat == null) return;
            var ds = graphic.drawSize;
            var scale = size / Mathf.Max(ds.x, ds.y, 0.01f);
            DrawBox(mat, loc, 0f, 0f, ds.x * scale, ds.y * scale, AltItem);
        }

        /// <summary>Draws mat stretched over a w x h box centred at (x, z) tiles from the module centre.</summary>
        private static void DrawBox(Material mat, Vector3 loc, float x, float z, float w, float h, float alt)
        {
            if (mat == null) return;
            var pos = new Vector3(loc.x + x, loc.y + Altitudes.AltInc * alt, loc.z + z);
            Graphics.DrawMesh(MeshPool.plane10, Matrix4x4.TRS(pos, Quaternion.identity, new Vector3(w, 1f, h)), mat, 0);
        }

        /// <summary>Moves the animation on by the game ticks since the last frame (stops while paused).</summary>
        private void AdvanceAnimation()
        {
            var tick = Find.TickManager.TicksGame;
            var ticks = animLastTick < 0 ? 0 : Mathf.Clamp(tick - animLastTick, 0, MaxTicksPerFrame);
            animLastTick = tick;
            if (!(PRFCMod.Settings?.animateModules ?? true))
            {
                animTicks = 0f;     // animation off in the mod settings: every part rests in place
                return;
            }
            if (ticks > 0 && Working) animTicks = (animTicks + ticks) % AnimLoopTicks;
        }

        /// <summary>Selected: outlines the whole machine this module belongs to (its unit and every linked module).</summary>
        public override void DrawExtraSelectionOverlays()
        {
            base.DrawExtraSelectionOverlays();
            CompactStorageMapComponent.DrawMachineOutline(this);
        }

        /// <summary>Also fills the gap where four linked tiles meet (see <see cref="LinkCornerFill"/>).</summary>
        public override void Print(SectionLayer layer)
        {
            base.Print(layer);
            LinkCornerFill.Print(this, layer);
        }

        public override void SpawnSetup(Map map, bool respawningAfterLoad)
        {
            base.SpawnSetup(map, respawningAfterLoad);
            var comp = CompactStorageMapComponent.For(map);
            // An upgrade replaces the module with a new one on the same tile: it keeps the chosen unit.
            if (!respawningAfterLoad && chosenUnit == null) chosenUnit = comp?.TakeLeftChoice(Position);
            comp?.Register(this);
        }

        public override void ExposeData()
        {
            base.ExposeData();
            Scribe_References.Look(ref repairTarget, "repairTarget");
            Scribe_References.Look(ref chosenUnit, "chosenUnit");
            Scribe_Values.Look(ref repairing, "repairing");
        }

        // ------------------------------------------------------------------ repair nanites
        /// <summary>This module has an item it is still repairing.</summary>
        public bool HasOwnTarget => owner != null && owner.IsRepairable(repairTarget);

        /// <summary>The item this module is repairing, or the one it would start on next; null when nothing is damaged.</summary>
        public Thing RepairTarget => owner == null ? null : HasOwnTarget ? repairTarget : owner.PickRepairTarget(this);

        /// <summary>The player picks the item: the module switches to it now and keeps at it until it is
        /// fully repaired, then goes back to choosing by itself.</summary>
        public void SetRepairTarget(Thing item)
        {
            if (owner == null || !owner.IsRepairable(item)) return;
            repairTarget = item;
            shownTargetTick = NoShownTarget;      // show it on the screen straight away
        }

        /// <summary>
        /// Called once an hour by the unit: repair this module's item by its share of max HP.
        /// Returns true when whether it is repairing changed (the unit then updates its power draw).
        /// </summary>
        public bool TickRepair(bool powered)
        {
            var did = false;
            if (powered && Ext != null && Ext.repairPerHour > 0f)
            {
                repairTarget = RepairTarget;
                var item = repairTarget;
                if (item != null)
                {
                    var max = item.MaxHitPoints;
                    item.HitPoints = Mathf.Min(max, item.HitPoints + Mathf.Max(1, Mathf.CeilToInt(max * Ext.repairPerHour)));
                    if (item.HitPoints >= max) repairTarget = null;   // done: next hour it picks another item
                    did = true;
                }
            }
            if (did == repairing) return false;
            repairing = did;
            return true;
        }

        public override void DeSpawn(DestroyMode mode = DestroyMode.Vanish)
        {
            var comp = CompactStorageMapComponent.For(Map);
            if (chosenUnit != null) comp?.RememberLeftChoice(Position, chosenUnit);
            comp?.Deregister(this);
            owner = null;
            active = false;
            base.DeSpawn(mode);
        }

        public override string GetInspectString()
        {
            CompactStorageMapComponent.For(Map)?.EnsureUpToDate();
            var sb = new StringBuilder();
            var baseString = base.GetInspectString();
            if (!baseString.NullOrEmpty()) sb.AppendLine(baseString);
            if (owner == null)
                sb.AppendLine("PRFC_Module_NotConnected".Translate());
            else if (!active)
                sb.AppendLine("PRFC_Module_Inactive".Translate(owner.RenamableLabel));
            else
                sb.AppendLine("PRFC_Module_LinkedTo".Translate(owner.RenamableLabel));
            if (chosenUnit != null && chosenUnit.Spawned && owner != chosenUnit)
                sb.AppendLine("PRFC_Module_ChoiceUnreachable".Translate(chosenUnit.RenamableLabel));
            // Working nanites show a short speed and power line and what they are repairing, instead of
            // the full description of what the module does.
            if (Ext?.moduleType == DSUModuleType.Nanites && owner != null && active)
            {
                sb.AppendLine("PRFC_Nanites_Stats".Translate(Ext.repairPerHour.ToStringPercent(), Ext.extraPower.ToString("0")));
                sb.AppendLine(RepairStatus());
            }
            else if (Ext != null) sb.AppendLine(EffectString(Ext));
            return sb.ToString().TrimEndNewlines();
        }

        /// <summary>The item the nanites are repairing (one at a time) and how many are waiting.</summary>
        private string RepairStatus()
        {
            if (!owner.Powered) return "PRFC_Nanites_NoPower".Translate();
            var target = RepairTarget;
            if (target == null) return "PRFC_Nanites_Idle".Translate();
            var line = "PRFC_Nanites_Repairing".Translate(ItemLabel(target),
                ((float)target.HitPoints / target.MaxHitPoints).ToStringPercent()).ToString();
            var helpers = owner.NanitesModules().Count(m => m != this && m.RepairTarget == target);
            if (helpers > 0) line = "PRFC_Nanites_WithHelpers".Translate(line, helpers.ToString()).ToString();
            var waiting = owner.RepairsWaiting();
            return waiting > 0 ? "PRFC_Nanites_Waiting".Translate(line, waiting.ToString()).ToString() : line;
        }

        /// <summary>"Flak vest (normal)": the item's name and quality, without its stack count or HP
        /// (the repair lines add the HP themselves).</summary>
        private static string ItemLabel(Thing t)
        {
            var label = t.LabelNoParenthesisCap;
            return t.TryGetQuality(out var quality) ? $"{label} ({quality.GetLabel()})" : label;
        }

        public static string EffectString(DefModExtension_DSUModule e)
        {
            switch (e.moduleType)
            {
                case DSUModuleType.PowerCell:
                    return e.selfPowered
                        ? "PRFC_Effect_PowerCellFree".Translate()
                        : "PRFC_Effect_PowerCell".Translate(e.powerReduction.ToStringPercent());
                case DSUModuleType.Nanites:
                    return "PRFC_Effect_Nanites".Translate(e.repairPerHour.ToStringPercent(), e.extraPower.ToString("0"));
                case DSUModuleType.Cryo:
                    return e.sterilise
                        ? "PRFC_Effect_CryoSterile".Translate(e.extraPower.ToString("0"))
                        : "PRFC_Effect_Cryo".Translate(e.extraPower.ToString("0"));
                default:
                    return "";
            }
        }

        /// <summary>What changes from one tier to the next, one line per change (upgrade button tooltip).</summary>
        public static string UpgradeChanges(DefModExtension_DSUModule from, DefModExtension_DSUModule to)
        {
            var lines = new List<string>();
            switch (to.moduleType)
            {
                case DSUModuleType.PowerCell:
                    var before = (-from.powerReduction).ToStringPercent();   // e.g. "-25%"
                    if (to.selfPowered && !from.selfPowered)
                        lines.Add("PRFC_Change_PowerCellFree".Translate(before));
                    else if (!Mathf.Approximately(from.powerReduction, to.powerReduction))
                        lines.Add("PRFC_Change_PowerCell".Translate(before, (-to.powerReduction).ToStringPercent()));
                    break;
                case DSUModuleType.Nanites:
                    if (!Mathf.Approximately(from.repairPerHour, to.repairPerHour))
                        lines.Add("PRFC_Change_Nanites".Translate(from.repairPerHour.ToStringPercent(), to.repairPerHour.ToStringPercent()));
                    if (!Mathf.Approximately(from.extraPower, to.extraPower))
                        lines.Add("PRFC_Change_PowerWhileRepairing".Translate(from.extraPower.ToString("0"), to.extraPower.ToString("0")));
                    break;
                case DSUModuleType.Cryo:
                    if (to.sterilise && !from.sterilise) lines.Add("PRFC_Change_CryoSterile".Translate());
                    if (!Mathf.Approximately(from.extraPower, to.extraPower))
                        lines.Add("PRFC_Change_Power".Translate(from.extraPower.ToString("0"), to.extraPower.ToString("0")));
                    break;
            }
            return string.Join("\n", lines);
        }

        public override IEnumerable<Gizmo> GetGizmos()
        {
            foreach (var g in base.GetGizmos()) yield return g;
            if (Faction != Faction.OfPlayer) yield break;
            yield return new Command_Action
            {
                defaultLabel = "PRFC_Module_LinkTo".Translate(),
                defaultDesc = "PRFC_Module_LinkToDesc".Translate(),
                icon = LinkToIcon,
                action = OpenLinkMenu
            };
            if (Ext?.moduleType == DSUModuleType.Nanites && owner != null && active) yield return ChooseRepairGizmo();
            var next = Ext?.nextTier;
            if (next == null) yield break;

            var nextExt = next.GetModExtension<DefModExtension_DSUModule>();
            var cmd = new Command_Action
            {
                defaultLabel = "PRFC_Upgrade".Translate(nextExt?.TierLabel ?? next.LabelCap.ToString()),
                defaultDesc = "PRFC_UpgradeDesc".Translate(next.label,
                    nextExt != null ? UpgradeChanges(Ext, nextExt) : "", CostString(next)),
                icon = next.uiIcon,
                action = PlaceUpgradeBlueprint
            };
            if (!next.IsResearchFinished && !DebugSettings.godMode)
                cmd.Disable("PRFC_UpgradeNeedsResearch".Translate());
            else if (UpgradePending)
                cmd.Disable("PRFC_UpgradePending".Translate());
            yield return cmd;
        }

        // ------------------------------------------------------------------ choosing the unit
        private static Texture2D LinkToIcon => DefDatabase<ThingDef>.GetNamedSilentFail("PRFC_CompactDSU")?.uiIcon ?? BaseContent.BadTex;

        /// <summary>The units this module could join: those it touches, or whose machine it touches
        /// (through an active module), plus the one it is linked to now.</summary>
        private IEnumerable<Building_CompactDSU> UnitsInReach()
        {
            var found = new List<Building_CompactDSU>();
            if (owner != null) found.Add(owner);
            for (var d = 0; d < 4; d++)
            {
                var c = Position + GenAdj.CardinalDirections[d];
                if (!c.InBounds(Map)) continue;
                var things = c.GetThingList(Map);
                for (var i = 0; i < things.Count; i++)
                {
                    var unit = things[i] is Building_CompactDSU dsu ? dsu
                        : things[i] is Building_DSUModule m && m != this && m.active ? m.owner
                        : null;
                    if (unit != null && !found.Contains(unit)) found.Add(unit);
                }
            }
            return found;
        }

        /// <summary>Menu: "Nearest unit" or one of the units in reach (hovering one highlights it).
        /// Applies to every selected module.</summary>
        private void OpenLinkMenu()
        {
            var selected = Find.Selector.SelectedObjects.OfType<Building_DSUModule>().Where(m => m.Map == Map).ToList();
            if (!selected.Contains(this)) selected.Add(this);
            var units = new List<Building_CompactDSU>();
            foreach (var m in selected)
                foreach (var u in m.UnitsInReach())
                    if (!units.Contains(u)) units.Add(u);

            var options = new List<FloatMenuOption>
            {
                new FloatMenuOption(Mark("PRFC_Module_LinkNearest".Translate(), selected.All(m => m.chosenUnit == null)),
                    () => SetChosenUnit(selected, null))
            };
            foreach (var unit in units)
            {
                var u = unit;
                var label = "PRFC_Module_LinkUnit".Translate(u.RenamableLabel, Direction(u.Position - Position));
                options.Add(new FloatMenuOption(Mark(label, selected.All(m => m.chosenUnit == u)), () => SetChosenUnit(selected, u))
                {
                    mouseoverGuiAction = _ => TargetHighlighter.Highlight(u, true, false, true)
                });
            }
            Find.WindowStack.Add(new FloatMenu(options));
        }

        private static string Mark(string label, bool current) => current ? label + " " + "PRFC_Module_LinkCurrent".Translate() : label;

        /// <summary>"north", "south-east"... from the module to the unit.</summary>
        private static string Direction(IntVec3 delta)
        {
            var ns = delta.z > 0 ? "N" : delta.z < 0 ? "S" : "";
            var ew = delta.x > 0 ? "E" : delta.x < 0 ? "W" : "";
            return ("PRFC_Dir_" + (ns + ew == "" ? "Here" : ns + ew)).Translate();
        }

        private static void SetChosenUnit(List<Building_DSUModule> modules, Building_CompactDSU unit)
        {
            foreach (var m in modules)
            {
                m.chosenUnit = unit;
                if (m.Spawned) CompactStorageMapComponent.For(m.Map)?.SetDirty();
            }
        }

        /// <summary>True when a blueprint or frame for the next tier already sits on this module.</summary>
        private bool UpgradePending
        {
            get
            {
                var things = Position.GetThingList(Map);
                for (var i = 0; i < things.Count; i++)
                {
                    if (things[i] is Blueprint || things[i] is Frame) return true;
                }
                return false;
            }
        }

        /// <summary>
        /// Places a blueprint for the next tier on this module. All tiers of a module type share a
        /// replace tag, so pawns build the new tier straight over the old one (vanilla replace system),
        /// and it keeps its place in the chain.
        /// </summary>
        private void PlaceUpgradeBlueprint()
        {
            var next = Ext?.nextTier;
            if (next == null || !Spawned) return;
            if (DebugSettings.godMode)
            {
                UpgradeInstantly(next);
                return;
            }
            if (next.blueprintDef == null)
            {
                // RimWorld only makes blueprints for defs with a designation category (see the module defs).
                Log.ErrorOnce($"[PRFC] {next.defName} has no blueprint def; it needs a designationCategory.", next.shortHash ^ 0x5F17);
                Messages.Message("PRFC_UpgradeBlocked".Translate(), this, MessageTypeDefOf.RejectInput, false);
                return;
            }
            var report = GenConstruct.CanPlaceBlueprintAt(next, Position, Rotation, Map);
            if (!report.Accepted)
            {
                Messages.Message(report.Reason.NullOrEmpty() ? "PRFC_UpgradeBlocked".Translate().ToString() : report.Reason,
                    this, MessageTypeDefOf.RejectInput, false);
                return;
            }
            GenConstruct.PlaceBlueprintForBuild(next, Position, Map, Rotation, Faction.OfPlayer, null);
        }

        /// <summary>Repair nanites: pick which stored item they work on next.</summary>
        private Command_Action ChooseRepairGizmo()
        {
            var cmd = new Command_Action
            {
                defaultLabel = "PRFC_Nanites_Choose".Translate(),
                defaultDesc = "PRFC_Nanites_ChooseDesc".Translate(),
                icon = def.uiIcon,
                action = OpenRepairMenu
            };
            if (owner.DamagedItems().Count == 0) cmd.Disable("PRFC_Nanites_Idle".Translate());
            return cmd;
        }

        private void OpenRepairMenu()
        {
            // With several nanites modules selected the gizmo runs once per module: the first opens
            // one menu, and the item picked goes to every selected module on the same unit (they then
            // repair it together, faster).
            var selected = Find.Selector.SelectedObjects.OfType<Building_DSUModule>()
                .Where(m => m.Ext?.moduleType == DSUModuleType.Nanites && m.owner != null && m.active).ToList();
            if (selected.FirstOrDefault() != this || owner == null) return;
            var dsu = owner;
            var targets = selected.Where(m => m.owner == dsu).ToList();
            var working = dsu.NanitesModules();
            var options = new List<FloatMenuOption>();
            foreach (var item in dsu.DamagedItems().OrderBy(t => (float)t.HitPoints / t.MaxHitPoints))
            {
                var target = item;
                var label = "PRFC_Nanites_Option".Translate(ItemLabel(item), ((float)item.HitPoints / item.MaxHitPoints).ToStringPercent()).ToString();
                var on = working.Count(m => m.RepairTarget == item);
                if (on > 0) label = "PRFC_Nanites_OptionCurrent".Translate(label, on.ToString());
                options.Add(new FloatMenuOption(label, () =>
                {
                    foreach (var m in targets) m.SetRepairTarget(target);
                }, item, Color.white));
            }
            if (options.Count > 0) Find.WindowStack.Add(new FloatMenu(options));
        }

        /// <summary>God mode: swap this module for the next tier at once, with no blueprint or materials.</summary>
        private void UpgradeInstantly(ThingDef next)
        {
            var map = Map;
            var wasSelected = Find.Selector.IsSelected(this);
            var upgraded = ThingMaker.MakeThing(next);
            upgraded.SetFactionDirect(Faction);
            // Spawning over this module wipes it (same cell, shared replace tag); the chain re-links on its own.
            GenSpawn.Spawn(upgraded, Position, map, Rotation, WipeMode.Vanish);
            if (wasSelected && upgraded.Spawned) Find.Selector.Select(upgraded, false, false);
        }

        private static string CostString(ThingDef def)
        {
            if (def.costList == null || def.costList.Count == 0) return "-";
            return string.Join(", ", def.costList.Select(c => c.Label));
        }
    }
}
