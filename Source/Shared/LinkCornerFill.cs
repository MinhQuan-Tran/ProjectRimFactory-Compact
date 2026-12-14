using UnityEngine;
using Verse;

namespace ProjectRimFactoryCompact
{
    /// <summary>
    /// Fills the gap where four linked compact DSU tiles (the unit and its modules) meet.
    /// The link atlases only know a tile's four sides, so each tile leaves its corner open even when
    /// the diagonal tile is linked too. When both sides of a corner and the diagonal are linked, this
    /// prints a small square of the body colour over that corner (covering the gap plus the outline
    /// and rim drawn round it). The four tiles each fill their own corner, which closes the junction.
    /// </summary>
    [StaticConstructorOnStartup]
    public static class LinkCornerFill
    {
        /// <summary>The body colour from the top to the bottom of a tile (make_compact.py corner_fill).</summary>
        private static readonly Material Mat =
            MaterialPool.MatFrom("PRFC/CompactDSU/CompactDSU_CornerFill", ShaderDatabase.Cutout);

        /// <summary>Share of the tile each corner square covers (18 of 160 drawing units; CORNER_FILL).</summary>
        private const float Size = 18f / 160f;

        private static readonly IntVec3[] Diagonals =
        {
            new IntVec3(-1, 0, 1), new IntVec3(1, 0, 1), new IntVec3(1, 0, -1), new IntVec3(-1, 0, -1)
        };

        private static readonly Vector2[] Uvs = new Vector2[4];

        public static void Print(Thing thing, SectionLayer layer)
        {
            var map = thing.Map;
            if (map == null) return;
            var cell = thing.Position;
            var center = thing.DrawPos;
            // Above the tile art. RimWorld raises the top edge of every printed plane by 0.01 (so tiles
            // further south draw over tiles further north); the fill must clear that on its own tile,
            // or the tile's art hides it. It stays below the moving parts (0.5 AltInc).
            center.y += Altitudes.AltInc * 0.4f;
            foreach (var d in Diagonals)
            {
                if (!CompactStorageMapComponent.LinksVisually(thing, cell + new IntVec3(d.x, 0, 0))
                    || !CompactStorageMapComponent.LinksVisually(thing, cell + new IntVec3(0, 0, d.z))
                    || !CompactStorageMapComponent.LinksVisually(thing, cell + d)) continue;
                var pos = center;
                pos.x += d.x * (0.5f - Size / 2f);
                pos.z += d.z * (0.5f - Size / 2f);
                // The texture runs top (v = 1) to bottom (v = 0) of a tile: take the rows for this corner.
                var v0 = d.z > 0 ? 1f - Size : 0f;
                var v1 = d.z > 0 ? 1f : Size;
                Uvs[0] = new Vector2(0f, v0);   // bottom left
                Uvs[1] = new Vector2(0f, v1);   // top left
                Uvs[2] = new Vector2(1f, v1);   // top right
                Uvs[3] = new Vector2(1f, v0);   // bottom right
                Printer_Plane.PrintPlane(layer, pos, new Vector2(Size, Size), Mat, 0f, false, Uvs, null, 0f);   // flat
            }
        }

    }
}
