"""Compact (1x1) DSU and its upgrade modules, as RimWorld link atlases.

Each building is drawn for all 16 combinations of linked sides (up, right, down, left).
On a linked side the light body runs right to the tile edge, with only a faint panel
seam there, so a DSU and the modules chained to it read as one machine.

Atlas layout (vanilla Graphic_Linked with padded atlases): 4x4 cells; the cell for link
mask i (up=1, right=2, down=4, left=8) is column i % 4, row i // 4 counted from the
BOTTOM of the image. Only the middle 3/4 of each cell is shown in game; the outer 1/8 on
each side is padding (strips run into it so edges don't show seams).

Usage: python make_compact.py <out_dir>
  writes <out>/CompactDSU_Atlas.png, <out>/CompactDSU_Icon.png and, for each module,
  <out>/Modules/CompactDSU_<Module>_Atlas.png and _Icon.png
"""
import math
import os
import sys

import cairocffi as cairo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_dsu as m             # noqa: E402
import make_dsu_modules as mm    # noqa: E402

U = 160                  # drawing units per tile
CELL = 192               # atlas cell size in pixels
VIS = CELL * 3 // 4      # visible tile size in pixels (144)
PAD = (CELL - VIS) // 2  # padding around the visible tile (24)
UP, RIGHT, DOWN, LEFT = 1, 2, 4, 8

H0, H1, HR = 10, 150, 20   # housing edges and corner radius (units)
MODULES = ["PowerCore", "Cryo", "RepairNanites"]


def body_path(ctx, links):
    """Outline of a tile's body: the housing, extended to (and past) the tile edge on every
    linked side so neighbours merge into one machine. Corners stay rounded only where both
    sides next to them are open; corners between two linked sides are left square."""
    far = -40                                   # past the visible tile, into the atlas padding
    up, rt, dn, lf = (bool(links & b) for b in (UP, RIGHT, DOWN, LEFT))
    ctx.new_path()
    corners = []
    # top-left corner
    if up and lf:
        corners += [(H0, H0, 0), (H0, far, 0)]           # concave corner, then up the band
    elif up:
        corners += [(H0, far, 0)]
    elif lf:
        corners += [(far, H0, 0)]
    else:
        corners += [(H0, H0, HR)]
    # top edge to top-right
    if up and rt:
        corners += [(H1, far, 0), (H1, H0, 0), (U - far, H0, 0)]
    elif up:
        corners += [(H1, far, 0)]
    elif rt:
        corners += [(U - far, H0, 0)]
    else:
        corners += [(H1, H0, HR)]
    # right edge to bottom-right
    if rt and dn:
        corners += [(U - far, H1, 0), (H1, H1, 0), (H1, U - far, 0)]
    elif rt:
        corners += [(U - far, H1, 0)]
    elif dn:
        corners += [(H1, U - far, 0)]
    else:
        corners += [(H1, H1, HR)]
    # bottom edge to bottom-left
    if dn and lf:
        corners += [(H0, U - far, 0), (H0, H1, 0), (far, H1, 0)]
    elif dn:
        corners += [(H0, U - far, 0)]
    elif lf:
        corners += [(far, H1, 0)]
    else:
        corners += [(H0, H1, HR)]
    # close back to the top-left
    if up and lf:
        corners = [(far, H0, 0)] + corners
    _poly(ctx, corners)


def _poly(ctx, corners):
    """Closed polygon through the given corners; a corner with radius > 0 is rounded."""
    n = len(corners)
    ctx.new_path()
    for i in range(n):
        x, y, rad = corners[i]
        px, py, _ = corners[i - 1]
        nx, ny, _ = corners[(i + 1) % n]
        if rad <= 0:
            (ctx.move_to if i == 0 else ctx.line_to)(x, y)
            continue
        def toward(ax, ay, bx, by, d):
            L = math.hypot(bx - ax, by - ay)
            return ax + (bx - ax) * d / L, ay + (by - ay) * d / L
        sx, sy = toward(x, y, px, py, rad)
        ex, ey = toward(x, y, nx, ny, rad)
        (ctx.move_to if i == 0 else ctx.line_to)(sx, sy)
        ctx.curve_to(sx + (x - sx) * 0.55, sy + (y - sy) * 0.55,
                     ex + (x - ex) * 0.55, ey + (y - ey) * 0.55, ex, ey)
    ctx.close_path()


def body_gradient():
    g = cairo.LinearGradient(0, 0, 0, U)
    g.add_color_stop_rgb(0, 0.95, 0.96, 0.97)
    g.add_color_stop_rgb(1, 0.84, 0.86, 0.89)
    return g


def body(ctx, links):
    """One continuous light body: drop shadow, fill, inner rim line, dark outline on the
    open sides, and a faint panel seam on each linked tile edge."""
    ctx.save()
    ctx.translate(3, 5)
    body_path(ctx, links)
    ctx.set_source_rgba(0, 0, 0, 0.32)
    ctx.fill()
    ctx.restore()
    body_path(ctx, links)
    ctx.set_source(body_gradient())
    ctx.fill()
    ctx.save()                                   # rim: a thin light-grey line just inside
    body_path(ctx, links)
    ctx.clip()
    body_path(ctx, links)
    ctx.set_source_rgb(*m.RIM)
    ctx.set_line_width(15)
    ctx.stroke()
    body_path(ctx, links)
    ctx.set_source(body_gradient())
    ctx.set_line_width(10)
    ctx.stroke()
    ctx.restore()
    body_path(ctx, links)
    ctx.set_source_rgb(*m.OUTLINE)
    ctx.set_line_width(5)
    ctx.stroke()
    ctx.set_source_rgba(0, 0, 0, 0.35)            # panel seams on linked edges
    ctx.set_line_width(2)
    for bit, (x0, y0, x1, y1) in ((UP, (H0 + 10, 0, H1 - 10, 0)), (DOWN, (H0 + 10, U, H1 - 10, U)),
                                  (LEFT, (0, H0 + 10, 0, H1 - 10)), (RIGHT, (U, H0 + 10, U, H1 - 10))):
        if links & bit:
            ctx.move_to(x0, y0)
            ctx.line_to(x1, y1)
            ctx.stroke()


def core(ctx):
    """1x1 DSU: the glowing intake pad, scaled to fit the tile."""
    ctx.save()
    ctx.translate(U / 2, U / 2)
    ctx.scale(0.88, 0.88)
    ctx.translate(-m.S / 2, -m.mid_y())
    m.intake_pad(ctx)
    ctx.restore()


# Art drawn by a differently named function in make_dsu_modules.UPRIGHT (file names follow the def names).
ART = {"RepairNanites": "Nanites"}


def module(ctx, name):
    mm.UPRIGHT[ART.get(name, name)](ctx, 24, 24, U - 24, U - 24, "right", "Right")


def draw_tile(ctx, links, name=None):
    body(ctx, links)
    if name is None:
        core(ctx)
    else:
        module(ctx, name)


def tile_surface(links, name, size, pad):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.rectangle(0, 0, size, size)
    ctx.clip()
    ctx.translate(pad, pad)
    ctx.scale((size - 2 * pad) / U, (size - 2 * pad) / U)
    draw_tile(ctx, links, name)
    surf.flush()
    return surf


def atlas(name):
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32, 4 * CELL, 4 * CELL)
    ctx = cairo.Context(out)
    for i in range(16):
        col, row_from_bottom = i % 4, i // 4
        cell = tile_surface(i, name, CELL, PAD)
        ctx.set_source_surface(cell, col * CELL, (3 - row_from_bottom) * CELL)
        ctx.paint()
    return out


# File suffix for each animated layer of a module ("animN" = moving part N, "top" = still part over it).
SUFFIX = {
    "PowerCore": {"anim0": "Arrows"},
    "Cryo": {"anim0": "Fan", "top": "FanGrille"},
}


def pivots(name):
    """Layer -> (x, y) pivot in tile drawing units (0..U, y down) for the module at the current tier."""
    scratch = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
    old, mm.LAYER = mm.LAYER, "none"
    mm.PIVOTS = {}
    module(scratch, name)
    mm.LAYER = old
    return dict(mm.PIVOTS)


def tile_offset(px, py):
    """A pivot's offset from the tile centre in tiles, as the game wants it (x right, y up)."""
    return (px - U / 2) / U, -(py - U / 2) / U


def part_texture(name, layer, size=CELL):
    """One layer of a module on a transparent tile-sized texture, moved so its pivot sits at the
    texture centre: the game draws it there (plus the pivot offset) and turns it about its centre."""
    px, py = pivots(name)[layer]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.scale(size / U, size / U)
    ctx.translate(U / 2 - px, U / 2 - py)
    old, mm.LAYER = mm.LAYER, layer
    module(ctx, name)
    mm.LAYER = old
    surf.flush()
    return surf


def icon(name, size=128):
    return tile_surface(0, name, size, 0)


TIERED = ["PowerCore", "RepairNanites"]   # modules with Mk I-IV upgrade tiers (cryo: Mk I-II)


# How much of each tile corner the game's corner fill covers (LinkCornerFill.cs): the gap where
# four linked tiles meet (H0 = 10 units) plus the outline and rim drawn round it.
CORNER_FILL = 18


def corner_fill(w=16, h=256):
    """The body colour, top to bottom of a tile. Where four linked tiles meet, the game draws a
    square of it over each tile's corner (taking the matching rows), so the junction has no gap."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    ctx = cairo.Context(surf)
    ctx.scale(w / U, h / U)
    ctx.rectangle(0, 0, U, U)
    ctx.set_source(body_gradient())
    ctx.fill()
    surf.flush()
    return surf


# ------------------------------------------------------------------ repair nanites screen parts
# The game draws these over the nanites atlas every frame (Building_DSUModule.DrawScreen), each
# stretched over a box given in the def (<screen> in CompactDSU_Modules.xml). Pixels per unit:
PART_PPU = 2


def _part_surface(w_units, h_units, ppu=PART_PPU):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, max(1, round(w_units * ppu)), max(1, round(h_units * ppu)))
    ctx = cairo.Context(surf)
    ctx.scale(surf.get_width() / w_units, surf.get_height() / h_units)
    return surf, ctx


def nanites_parts(tier):
    """{suffix: surface} for one tier, plus the <screen> values (tiles from the tile centre, y up)."""
    G = mm.nanites_geom(24, 24, U - 24, U - 24, tier)
    sx0, sy0, sx1, sy1 = G["screen"]
    parts = {}
    # Wash under the scan line: Mk I a flat fill to the bottom, Mk II-IV a fade (stretched to fit).
    surf, ctx = _part_surface(4, 64, 1)
    if mm.NAN_WASH[tier] == 0:
        ctx.set_source_rgba(*mm.VIOLET, 0.38)
    else:
        g = cairo.LinearGradient(0, 0, 0, 64)
        g.add_color_stop_rgba(0, *mm.VIOLET, 0.6)
        g.add_color_stop_rgba(1, *mm.VIOLET, 0)
        ctx.set_source(g)
    ctx.paint()
    parts["Wash"] = surf
    # Scan line, centred in a band NAN_GLOW_BAND above and below it.
    band = mm.NAN_GLOW_BAND
    surf, ctx = _part_surface(4, 2 * band, 8)
    if tier >= 3:
        g = cairo.LinearGradient(0, 0, 0, 2 * band)
        for st, a in ((0, 0), (0.5, 0.6), (1, 0)):
            g.add_color_stop_rgba(st, *mm.NAN_LINE[tier], a)
        ctx.rectangle(0, 0, 4, 2 * band)
        ctx.set_source(g)
        ctx.fill()
    t = mm.NAN_LINE_W[tier]
    ctx.rectangle(0, band - t / 2, 4, t)
    ctx.set_source_rgb(*mm.NAN_LINE[tier])
    ctx.fill()
    parts["Line"] = surf
    # Light cones from the lenses (Mk III-IV), drawn behind the item.
    if G["cone"]:
        L, spread = G["cone"]
        for suffix, left in (("ConeL", True), ("ConeR", False)):
            surf, ctx = _part_surface(L, 2 * spread)
            x0, x1 = (0, L) if left else (L, 0)
            g = cairo.LinearGradient(x0, 0, x1, 0)
            g.add_color_stop_rgba(0, *mm.VIOLET, 0.45 if tier == 3 else 0.7)
            g.add_color_stop_rgba(1, *mm.VIOLET, 0)
            ctx.move_to(x0, spread - 2)
            ctx.line_to(x1, 0)
            ctx.line_to(x1, 2 * spread)
            ctx.line_to(x0, spread + 2)
            ctx.close_path()
            ctx.set_source(g)
            ctx.fill()
            parts[suffix] = surf
    # Emitter heads, centred in a square box.
    HEAD = 34
    for suffix, left in (("HeadL", True), ("HeadR", False)):
        if not left and len(G["rails"]) < 2:
            continue
        surf, ctx = _part_surface(HEAD, HEAD, 3)
        mm.nan_head(ctx, HEAD / 2, HEAD / 2, G["rail"], tier, left)
        parts[suffix] = surf
    # Idle wrench, in a box the size of the panel, centred on the tile.
    surf, ctx = _part_surface(G["w"], G["w"])
    mm.nan_idle_wrench(ctx, G["w"] / 2, G["w"] / 2, G["idle_len"], tier, G["w"])
    parts["Idle"] = surf
    # Mk IV sparkles, over the screen while repairing.
    if tier == 4:
        surf, ctx = _part_surface(sx1 - sx0, sy1 - sy0)
        ctx.translate(-sx0, -sy0)
        mm.nan_sparkles(ctx, G["screen"])
        parts["Sparkles"] = surf

    def tx(x):
        return round((x - U / 2) / U, 4)

    def ty(y):
        return round(-(y - U / 2) / U, 4)
    values = {
        "screenMin": f"({tx(sx0)}, {ty(sy1)})",
        "screenMax": f"({tx(sx1)}, {ty(sy0)})",
        "railX": [tx(rx + G["rail"] / 2) for rx in G["rails"]],
        "railWidth": round(G["rail"] / U, 4),
        "parkY": ty(G["park"]),
        "itemSize": round(G["item"] / U, 4),
        "idleSize": round(G["w"] / U, 4),
        "headSize": round(HEAD / U, 4),
        "lineHeight": round(2 * band / U, 4),
        "lineInset": round(2 / U, 4),
        "washLength": round(mm.NAN_WASH[tier] / U, 4),
    }
    if G["cone"]:
        values["coneSize"] = f"({round(G['cone'][0] / U, 4)}, {round(2 * G['cone'][1] / U, 4)})"
    return parts, values


def nanites_screen_xml(tier, values):
    prefix = f"PRFC/CompactDSU/Modules/CompactDSU_RepairNanites_Mk{tier}_"
    lines = [f"<screen>", f"  <texPrefix>{prefix}</texPrefix>"]
    for k, v in values.items():
        if isinstance(v, list):
            lines.append(f"  <{k}>" + "".join(f"<li>{x}</li>" for x in v) + f"</{k}>")
        else:
            lines.append(f"  <{k}>{v}</{k}>")
    lines.append("</screen>")
    return "\n".join(lines)


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(f"{out}/Modules", exist_ok=True)
    corner_fill().write_to_png(f"{out}/CompactDSU_CornerFill.png")
    atlas(None).write_to_png(f"{out}/CompactDSU_Atlas.png")
    icon(None).write_to_png(f"{out}/CompactDSU_Icon.png")
    for n in MODULES:
        tiers = range(4) if n in TIERED else range(2) if n == "Cryo" else [None]
        for t in tiers:
            mm.TIER = t
            tag = "" if t is None else f"_Mk{t + 1}"
            icon(n).write_to_png(f"{out}/Modules/CompactDSU_{n}{tag}_Icon.png")   # icon: the whole module
            if n in SUFFIX:                                                       # moving parts on their own
                for layer, (px, py) in pivots(n).items():
                    part_texture(n, layer).write_to_png(f"{out}/Modules/CompactDSU_{n}{tag}_{SUFFIX[n][layer]}.png")
                    ox, oy = tile_offset(px, py)
                    print(f"{n}{tag} {layer} {SUFFIX[n][layer]}: offset ({ox:.4f}, {oy:.4f})")
                mm.LAYER = "base"
            if n == "RepairNanites":                                                    # scanner screen parts
                parts, values = nanites_parts(t + 1)
                for suffix, surf in parts.items():
                    surf.write_to_png(f"{out}/Modules/CompactDSU_{n}{tag}_{suffix}.png")
                print(nanites_screen_xml(t + 1, values))
                mm.LAYER = "base"
            atlas(n).write_to_png(f"{out}/Modules/CompactDSU_{n}{tag}_Atlas.png")
            mm.LAYER = None
        mm.TIER = None
