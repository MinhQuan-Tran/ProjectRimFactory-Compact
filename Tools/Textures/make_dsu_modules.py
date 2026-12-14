"""Layered textures for the 3x1 storage unit with upgrade modules.

Base layer: shell + intake pad. Module layers: one per module per side (left/right),
transparent everywhere else, drawn on top of the base. All layers use the same
square 3x3-tile canvas as make_dsu.py (drawSize (3,3)), so they line up exactly.

Left = the left tile in 3x1 (top tile when turned to 1x3). Accent strips sit on the
outer edge. Bars and fills always read from the screen-left, like the drive bay.
Modules use the drive bay / gauge visual language: a dark panel with slots, bars and
dots, one accent colour per module, no pictures. The cryo and comms modules carry a
digital readout, so they are laid out upright in screen space in both orientations.

Output (north = south, east = west):
  Base/SlimDSU_Base_<rot>.png
  Modules/SlimDSU_<Module>_<Left|Right>_<rot>.png
Usage: python make_dsu_modules.py <out_dir>
"""
import math
import os
import sys
import cairocffi as cairo
import make_dsu as m

T, S = m.T, m.S
rrect, OUTLINE, GLOW, ACCENT, BAY, SLOT = m.rrect, m.OUTLINE, m.GLOW, m.ACCENT, m.BAY, m.SLOT
GREEN = (0.42, 0.86, 0.56)      # efficient power cell
AMBER = (0.98, 0.76, 0.28)      # backup battery
ICE = (0.70, 0.90, 1.00)        # cryo module
UV = (0.62, 0.55, 1.00)         # (old purple steriliser light, no longer used)
UV_RING = (0.32, 0.64, 1.00)    # cryo Mk II steriliser ring and fan hub: blue
VIOLET = (0.72, 0.58, 0.98)     # repair nanites
RED = (1.0, 0.38, 0.38)         # comms transmit light
UNLIT = (0.20, 0.24, 0.28)

# Animated modules: the game draws each moving part as its own texture and turns it.
#   None   - draw everything (icons, previews)
#   "base" - everything except the moving part and any still part that sits over it (the atlas)
#   "animN" - only moving part N (power core arrows, cryo fan blades, each nanites gear)
#   "top"  - only the still part drawn over the moving one (cryo fan grille and hub)
#   "none" - nothing (used to read PIVOTS)
LAYER = None
PIVOTS = {}     # layer name -> (x, y) it turns about (still parts: where they sit); set while drawing


def want(part):
    return LAYER is None or LAYER == part


# ------------------------------------------------------------------ helpers
def bay_frame(ctx, cx, accent=ACCENT):
    """Dark module panel (local coords), accent strip on the right edge; mirroring the
    context moves it to the outer edge for left modules."""
    cy = m.mid_y()
    x0, y0, x1, y1 = cx - 58, cy - 48, cx + 58, cy + 48
    rrect(ctx, x0, y0, x1, y1, 12)
    ctx.set_source_rgb(*BAY)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(3)
    ctx.stroke()
    ctx.move_to(x1 - 6, y0 + 10)
    ctx.line_to(x1 - 6, y1 - 10)
    ctx.set_source_rgba(*accent, 1)
    ctx.set_line_width(2)
    ctx.stroke()
    return x0, y0, x1, y1, cy


def slot(ctx, x0, y0, x1, y1, r=4):
    rrect(ctx, x0, y0, x1, y1, r)
    ctx.set_source_rgb(*SLOT)
    ctx.fill()


def dot(ctx, x, y, col, r=4.5):
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.set_source_rgba(*col, 1)
    ctx.fill()


def bar(ctx, x0, y0, x1, y1, col, r=2):
    rrect(ctx, x0, y0, x1, y1, r)
    ctx.set_source_rgba(*col, 1)
    ctx.fill()


def mirrored(ctx, cx):
    ctx.translate(cx, 0)
    ctx.scale(-1, 1)
    ctx.translate(-cx, 0)


# ------------------------------------------------------------------ digital readout (upright)
SEG = {  # segments a b c d e f g
    "0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg",
    "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg", "-": "g", " ": "",
}


def seven_seg(ctx, x, y, text, h, col, dim=(0.06, 0.12, 0.14)):
    """7-segment digits; '.' adds a decimal point, 'o' a degree sign."""
    w = h * 0.6
    t = h * 0.14
    for ch in text:
        if ch == ".":
            ctx.arc(x - t * 0.9, y + h - t / 2, t * 0.6, 0, 2 * math.pi)
            ctx.set_source_rgba(*col, 1)
            ctx.fill()
            continue
        if ch == "o":
            ctx.new_sub_path()
            ctx.arc(x + t * 0.9, y + t * 1.1, t * 0.8, 0, 2 * math.pi)
            ctx.set_source_rgba(*col, 1)
            ctx.set_line_width(t * 0.65)
            ctx.stroke()
            x += t * 3
            continue
        segs = {
            "a": (x + t, y, w - 2 * t, t), "d": (x + t, y + h - t, w - 2 * t, t),
            "g": (x + t, y + h / 2 - t / 2, w - 2 * t, t),
            "f": (x, y + t, t, h / 2 - 1.5 * t), "b": (x + w - t, y + t, t, h / 2 - 1.5 * t),
            "e": (x, y + h / 2 + t / 2, t, h / 2 - 1.5 * t), "c": (x + w - t, y + h / 2 + t / 2, t, h / 2 - 1.5 * t),
        }
        for name, (sx, sy, sw, sh) in segs.items():
            rrect(ctx, sx, sy, sx + sw, sy + sh, min(sw, sh) / 2)
            ctx.set_source_rgba(*(col if name in SEG.get(ch, "") else dim), 1)
            ctx.fill()
        x += w + t * 1.6


def readout(ctx, cx, cy, text, col, w, h):
    """Small dark readout screen with 7-segment text, centred at (cx, cy)."""
    rrect(ctx, cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, 4)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    rrect(ctx, cx - w / 2 + 2.5, cy - h / 2 + 2.5, cx + w / 2 - 2.5, cy + h / 2 - 2.5, 3)
    ctx.set_source_rgb(0.03, 0.08, 0.10)
    ctx.fill()
    dh = h - 9
    t = dh * 0.14
    n_digits = sum(1 for c in text if c not in ".o")
    tw = n_digits * (dh * 0.6 + t * 1.6) - t * 1.6 + text.count("o") * t * 3
    seven_seg(ctx, cx - tw / 2, cy - dh / 2, text, dh, col)


# ------------------------------------------------------------------ upright modules (screen coords)
def upright_frame(ctx, x0, y0, x1, y1, outer, accent):
    """Dark module panel; accent strip along the outer edge (none if accent is None).
    Returns the usable inner area."""
    rrect(ctx, x0, y0, x1, y1, 12)
    ctx.set_source_rgb(*BAY)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(3)
    ctx.stroke()
    if True:   # accent strips removed from every module
        return x0 + 8, y0 + 8, x1 - 8, y1 - 8
    if outer == "right":
        ctx.move_to(x1 - 6, y0 + 10)
        ctx.line_to(x1 - 6, y1 - 10)
    elif outer == "left":
        ctx.move_to(x0 + 6, y0 + 10)
        ctx.line_to(x0 + 6, y1 - 10)
    elif outer == "bottom":
        ctx.move_to(x0 + 10, y1 - 6)
        ctx.line_to(x1 - 10, y1 - 6)
    else:
        ctx.move_to(x0 + 10, y0 + 6)
        ctx.line_to(x1 - 10, y0 + 6)
    ctx.set_source_rgba(*accent, 1)
    ctx.set_line_width(2)
    ctx.stroke()
    pad = {"right": (8, 8, 20, 8), "left": (20, 8, 8, 8), "bottom": (8, 8, 8, 20), "top": (8, 20, 8, 8)}[outer]
    return x0 + pad[0], y0 + pad[1], x1 - pad[2], y1 - pad[3]


def upright_inner(ctx, x0, y0, x1, y1, outer, accent):
    """upright_frame, drawn only on layers that include the base."""
    if want("base"):
        return upright_frame(ctx, x0, y0, x1, y1, outer, accent)
    return x0 + 8, y0 + 8, x1 - 8, y1 - 8


def exhaust_fan(ctx, fx, fy, r, hub=ICE, glow=None, blade=(0.40, 0.45, 0.52)):
    """Round exhaust fan: dark housing (base), curved grey blades (anim, spun by the game), and
    grille rings with a hub over them (top, still)."""
    if want("base"):
        ctx.arc(fx, fy, r + 3, 0, 2 * math.pi)
        ctx.set_source_rgb(*OUTLINE)
        ctx.fill()
        ctx.arc(fx, fy, r, 0, 2 * math.pi)
        ctx.set_source_rgb(*SLOT)
        ctx.fill()
        if glow:                         # light inside the housing, seen between the blades
            g = cairo.RadialGradient(fx, fy, 0, fx, fy, r)
            g.add_color_stop_rgba(0, *glow, 0.95)
            g.add_color_stop_rgba(0.6, *glow, 0.55)
            g.add_color_stop_rgba(1, *glow, 0.15)
            ctx.arc(fx, fy, r, 0, 2 * math.pi)
            ctx.set_source(g)
            ctx.fill()
    if want("anim0"):
        ctx.save()
        ctx.translate(fx, fy)
        for k in range(7):
            ctx.save()
            ctx.rotate(k * 2 * math.pi / 7)
            ctx.move_to(r * 0.22, -r * 0.12)
            ctx.curve_to(r * 0.5, -r * 0.5, r * 0.85, -r * 0.38, r * 0.92, -r * 0.08)
            ctx.curve_to(r * 0.7, r * 0.04, r * 0.45, r * 0.1, r * 0.22, r * 0.12)
            ctx.close_path()
            ctx.set_source_rgb(*blade)
            ctx.fill()
            ctx.restore()
        ctx.restore()
    if not want("top"):
        return
    # grille: two rings and a cross
    for rr, a in ((r * 0.98, 0.9), (r * 0.62, 0.55)):
        ctx.new_sub_path()
        ctx.arc(fx, fy, rr, 0, 2 * math.pi)
        ctx.set_source_rgba(0.62, 0.68, 0.76, a)
        ctx.set_line_width(1.6)
        ctx.stroke()
    ctx.move_to(fx - r, fy)
    ctx.line_to(fx + r, fy)
    ctx.move_to(fx, fy - r)
    ctx.line_to(fx, fy + r)
    ctx.set_source_rgba(0.62, 0.68, 0.76, 0.45)
    ctx.set_line_width(1.2)
    ctx.stroke()
    # hub
    ctx.arc(fx, fy, r * 0.24, 0, 2 * math.pi)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    ctx.arc(fx, fy, r * 0.16, 0, 2 * math.pi)
    ctx.set_source_rgba(*hub, 1)
    ctx.fill()


def upright_cryo(ctx, x0, y0, x1, y1, outer):
    """Temperature readout across the top; a freezer exhaust fan (left) and a thermometer below it."""
    global PIVOTS
    ix0, iy0, ix1, iy1 = upright_inner(ctx, x0, y0, x1, y1, outer, None)   # no accent strip
    fy0 = iy0 + 33
    r = min((iy1 - fy0) / 2 - 2, (ix1 - ix0) / 2 - 14)
    fy = (fy0 + iy1) / 2
    fx = ix0 + r + 6                      # fan off-centre, on the left
    PIVOTS = {"anim0": (fx, fy), "top": (fx, fy)}
    exhaust_fan(ctx, fx, fy, r, UV_RING if TIER == 1 else ICE,
                UV_RING if TIER == 1 else None,   # Mk II: blue glow inside the housing, behind the blades
                (0.72, 0.78, 0.88) if TIER == 1 else (0.40, 0.45, 0.52))   # Mk II: brighter blades   # Mk II: blue hub, matching the ring
    if not want("base"):
        return
    readout(ctx, (ix0 + ix1) / 2, iy0 + 15, "-30o" if TIER == 1 else "-18o",   # Mk II: colder,
            UV_RING if TIER == 1 else ICE,                                     # in blue
            min(66, ix1 - ix0 - 10), 28)
    if TIER == 1:                         # Mk II: UV steriliser ring round the fan (no food poisoning)
        for w, a in ((9, 0.12), (6, 0.25), (2.5, 1.0)):
            ctx.new_sub_path()
            ctx.arc(fx, fy, r + 4, 0, 2 * math.pi)
            ctx.set_source_rgba(*UV_RING, a)
            ctx.set_line_width(w)
            ctx.stroke()
    # thermometer to the right of the fan: bulb at the bottom, tube, tick marks
    bx = (fx + r + ix1) / 2 + 2
    ctx.arc(bx, fy + r - 6, 7, 0, 2 * math.pi)
    ctx.set_source_rgb(*SLOT)
    ctx.fill()
    rrect(ctx, bx - 4, fy - r, bx + 4, fy + r - 6, 4)
    ctx.set_source_rgb(*SLOT)
    ctx.fill()
    therm = UV_RING if TIER == 1 else ICE  # Mk II: blue, matching the ring and the fan hub
    ctx.arc(bx, fy + r - 6, 4.5, 0, 2 * math.pi)
    ctx.set_source_rgba(*therm, 1)
    ctx.fill()
    level = 0.55 if TIER == 1 else 0.25   # how far down the tube the reading sits (Mk II: colder, lower)
    rrect(ctx, bx - 2, fy - r + 2 + (2 * r - 10) * level, bx + 2, fy + r - 6, 2)
    ctx.set_source_rgba(*therm, 1)
    ctx.fill()
    for k in range(4):
        ty = fy - r + 4 + k * ((2 * r - 14) / 3)
        ctx.rectangle(bx + 6, ty, 4, 1.5)
        ctx.set_source_rgba(0.6, 0.66, 0.74, 0.8)
        ctx.fill()


def upright_comms(ctx, x0, y0, x1, y1, outer):
    """Comms screen: a bright teal screen with a soft cyan glow around it, near-white message
    lines and a tiny signal-strength icon in the top-right corner."""
    sx0, sy0, sx1, sy1 = upright_frame(ctx, x0, y0, x1, y1, outer, None)
    for w, a in ((9, 0.10), (6, 0.18), (3, 0.5)):          # glow around the screen
        rrect(ctx, sx0 - 1, sy0 - 1, sx1 + 1, sy1 + 1, 7)
        ctx.set_source_rgba(*GLOW, a)
        ctx.set_line_width(w)
        ctx.stroke()
    rrect(ctx, sx0, sy0, sx1, sy1, 6)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    rrect(ctx, sx0 + 3, sy0 + 3, sx1 - 3, sy1 - 3, 4)
    g = cairo.LinearGradient(0, sy0, 0, sy1)
    g.add_color_stop_rgb(0, 0.10, 0.40, 0.45)
    g.add_color_stop_rgb(1, 0.05, 0.22, 0.26)
    ctx.set_source(g)
    ctx.fill()
    ink, dim = (0.70, 1.0, 1.0), (0.45, 0.85, 0.90)
    # tiny signal-strength icon, top right
    ix, iy = sx1 - 9, sy0 + 15
    for k in range(4):
        h = 3 + k * 2.6
        bx = ix - (3 - k) * 4.2
        rrect(ctx, bx - 1.4, iy - h, bx + 1.4, iy, 0.8)
        ctx.set_source_rgba(*ink, 1 if k < 3 else 0.3)
        ctx.fill()
    # message lines (always start at the left)
    widths = (0.55, 0.78, 0.4, 0.66, 0.5, 0.72, 0.35)
    line_y0 = sy0 + 24
    rows = int((sy1 - 8 - line_y0) / 9) + 1
    avail = sx1 - sx0 - 18
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for k in range(rows):
        y = line_y0 + k * 9
        ctx.move_to(sx0 + 9, y)
        ctx.line_to(sx0 + 9 + avail * widths[k % len(widths)], y)
        ctx.set_source_rgba(*(ink if k % 3 != 2 else dim), 1 if k % 3 != 2 else 0.6)
        ctx.set_line_width(2.6)
        ctx.stroke()
    # header line next to the icon
    ctx.move_to(sx0 + 9, sy0 + 11)
    ctx.line_to(sx0 + 9 + avail * 0.35, sy0 + 11)
    ctx.set_source_rgba(*ink, 1)
    ctx.set_line_width(3)
    ctx.stroke()


# ------------------------------------------------------------------ fixed modules (all upright)
DIM_LINE = (0.40, 0.44, 0.50)
FILLS = (0.55, 0.85, 0.30, 0.70)      # how full each drive slot looks, top to bottom


def plain_panel(ctx, x0, y0, x1, y1):
    rrect(ctx, x0, y0, x1, y1, 12)
    ctx.set_source_rgb(*BAY)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(3)
    ctx.stroke()


def upright_drive_bay(ctx, x0, y0, x1, y1, outer, side):
    """Default left module: drive slots with dimmed lights. Lights sit on the slot's own side
    (left for the left/top slot); grey lines always start at the left. More slots when tall."""
    plain_panel(ctx, x0, y0, x1, y1)
    rows = 3 if (y1 - y0) < 110 else 4
    gap = 24
    top = (y0 + y1) / 2 - (rows - 1) * gap / 2 - 7
    lights_left = side == "Left"
    for i in range(rows):
        sy = top + i * gap
        if lights_left:
            sx0, sx1, lx = x0 + 30, x1 - 10, x0 + 17
        else:
            sx0, sx1, lx = x0 + 10, x1 - 30, x1 - 17
        slot(ctx, sx0, sy, sx1, sy + 14)
        ctx.rectangle(sx0 + 6, sy + 6, (sx1 - sx0 - 12) * FILLS[i], 2.5)
        ctx.set_source_rgba(*DIM_LINE, 0.8)
        ctx.fill()
        dot(ctx, lx, sy + 7, m.MUTED, 4)


def upright_gauge(ctx, x0, y0, x1, y1, outer, side):
    """Default right module: dimmed level bars of different heights; as many as fit."""
    plain_panel(ctx, x0, y0, x1, y1)
    levels = (0.35, 0.6, 0.85, 0.5, 0.7, 0.4)
    n = 6 if (x1 - x0) > 110 else 5
    gx0, gx1 = x0 + 12, x1 - 12
    bw = (gx1 - gx0) / n
    by0, by1 = y0 + 12, y1 - 12
    for i in range(n):
        bx = gx0 + i * bw + 3
        slot(ctx, bx, by0, bx + bw - 6, by1, 3)
        h = (by1 - by0) * levels[i]
        bar(ctx, bx + 2, by1 - h + 2, bx + bw - 8, by1 - 2, m.MUTED)


# Upgrade tier for the compact DSU's modules: None draws the original look; 0-3 are Mk I-IV
# (installed, then three upgrades). Each tier fills the module's own display a quarter more.
# The cryo module has two tiers: 0 = Mk I (no rot), 1 = Mk II (adds the UV steriliser ring).
TIER = None


def tier_fill(default):
    return default if TIER is None else (TIER + 1) / 4


def edge_lights(ctx, ix0, iy0, ix1, iy1, outer, col, n=3, r=3.8, gap=18, lit=None):
    """A short line of lights just inside the outer edge (the first `lit` of them on, all if
    None); returns the area left over."""
    lit = n if lit is None else lit
    if outer in ("left", "right"):
        lx = ix1 - 6 if outer == "right" else ix0 + 6
        cy = (iy0 + iy1) / 2
        for k in range(n):
            dot(ctx, lx, cy + (k - (n - 1) / 2) * gap, col if k < lit else UNLIT, r)
        return (ix0, iy0, ix1 - 14, iy1) if outer == "right" else (ix0 + 14, iy0, ix1, iy1)
    ly = iy1 - 6 if outer == "bottom" else iy0 + 6
    cx = (ix0 + ix1) / 2
    for k in range(n):
        dot(ctx, cx + (k - (n - 1) / 2) * gap, ly, col if k < lit else UNLIT, r)
    return (ix0, iy0, ix1, iy1 - 14) if outer == "bottom" else (ix0, iy0 + 14, ix1, iy1)


def upright_power_cell(ctx, x0, y0, x1, y1, outer, side):
    """Efficiency dial with its gap facing down, filling clockwise from the lower left;
    three green lights to the right of the dial (3x1) or below it (1x3)."""
    ix0, iy0, ix1, iy1 = upright_frame(ctx, x0, y0, x1, y1, outer, GREEN)
    ax0, ay0, ax1, ay1 = edge_lights(ctx, ix0, iy0, ix1, iy1,
                                     "right" if outer in ("left", "right") else "bottom", GREEN,
                                     lit=None if TIER is None else TIER)
    dx, dy = (ax0 + ax1) / 2, (ay0 + ay1) / 2
    r = min(30, (ax1 - ax0) / 2 - 8, (ay1 - ay0) / 2 - 8)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.new_sub_path()
    ctx.arc(dx, dy, r, math.radians(150), math.radians(390))
    ctx.set_source_rgb(*SLOT)
    ctx.set_line_width(12)
    ctx.stroke()
    ctx.new_sub_path()
    ctx.arc(dx, dy, r, math.radians(150), math.radians(150 + 240 * tier_fill(0.75)))
    ctx.set_source_rgba(*GREEN, 1)
    ctx.set_line_width(6)
    ctx.stroke()
    dot(ctx, dx, dy, GREEN, 6)


def upright_battery(ctx, x0, y0, x1, y1, outer, side):
    """Battery charged away from its terminal nub (the empty cell sits next to the nub); a level
    line that reads from the left and two amber dots below. Lying down with the nub on the right
    in the 3x1; standing up with the nub on top in the 1x3."""
    ix0, iy0, ix1, iy1 = upright_frame(ctx, x0, y0, x1, y1, outer, AMBER)
    ly = iy1 - 8 if (y1 - y0) > (x1 - x0) else None
    segs = 5 if TIER is None else 4
    lit = segs - 1 if TIER is None else TIER + 1
    if ly is not None:                                     # standing battery (1x3)
        cx = (ix0 + ix1) / 2
        bw = 62
        bx0, bx1 = cx - bw / 2, cx + bw / 2
        by0, by1 = iy0 + 8, ly - 14
        rrect(ctx, cx - 9, by0 - 6, cx + 9, by0 - 1, 2)
        ctx.set_source_rgb(*DIM_LINE)
        ctx.fill()
        slot(ctx, bx0, by0, bx1, by1, 6)
        sh = (by1 - by0 - 8) / segs
        for k in range(segs):                              # k = 0 at the top, next to the nub
            bar(ctx, bx0 + 5, by0 + 4 + k * sh + 3, bx1 - 5, by0 + 4 + (k + 1) * sh, AMBER if k >= segs - lit else UNLIT)
    else:                                                  # lying battery (3x1)
        h = iy1 - iy0
        by0, by1 = iy0 + 4, iy0 + 4 + (44 if h < 80 else 54)
        bx0, bx1 = ix0 + 4, ix1 - 12
        rrect(ctx, bx1 + 1, (by0 + by1) / 2 - 7, bx1 + 6, (by0 + by1) / 2 + 7, 2)
        ctx.set_source_rgb(*DIM_LINE)
        ctx.fill()
        slot(ctx, bx0, by0, bx1, by1, 6)
        sw = (bx1 - bx0 - 8) / segs
        for k in range(segs):
            bar(ctx, bx0 + 4 + k * sw + 3, by0 + 5, bx0 + 4 + (k + 1) * sw, by1 - 5, AMBER if k < lit else UNLIT)
        ly = (by1 + iy1) / 2
    lx0, lx1 = ix0 + 4, ix1 - 34
    slot(ctx, lx0, ly - 4, lx1, ly + 4, 3)
    bar(ctx, lx0 + 2, ly - 2, lx0 + 2 + (lx1 - lx0 - 4) * tier_fill(0.8), ly + 2, AMBER)
    dot(ctx, ix1 - 22, ly, AMBER, 4)
    dot(ctx, ix1 - 7, ly, AMBER, 4)


def wrench_shape(ctx, cx, cy, L, col, bg):
    """Small wrench centred at (cx, cy), open head pointing to the upper right."""
    hw, R = L * 0.09, L * 0.2
    ctx.save()
    ctx.translate(cx, cy)
    ctx.rotate(math.radians(135))
    rrect(ctx, -L / 2 + L * 0.16, -hw, L / 2 - L * 0.06, hw, hw)
    ctx.set_source_rgba(*col, 1)
    ctx.fill()
    ctx.arc(-L / 2 + R, 0, R, 0, 2 * math.pi)
    ctx.fill()
    ctx.rectangle(-L / 2 - 1, -R * 0.38, R * 1.05, R * 0.76)
    ctx.set_source_rgb(*bg)
    ctx.fill()
    ctx.arc(L / 2 - L * 0.06, 0, hw * 1.25, 0, 2 * math.pi)
    ctx.set_source_rgba(*col, 1)
    ctx.fill()
    ctx.arc(L / 2 - L * 0.06, 0, hw * 0.5, 0, 2 * math.pi)
    ctx.set_source_rgb(*bg)
    ctx.fill()
    ctx.restore()


def wrench(ctx, cx, cy, L, ang=135, bg=None, w=1.0, ring_hole=True, ring_end=True):
    """Simple open-ended wrench of length L, centred at (cx, cy); at 135 degrees its head
    points to the upper right. w < 1 makes it slimmer. The jaw opening and the ring hole are
    cut out (whatever is behind shows through); bg is no longer used and kept for old calls."""
    hw, R = L * 0.09 * w, L * 0.2 * (0.55 + 0.45 * w)
    ctx.save()
    ctx.push_group()                     # draw on its own layer so the cut-outs only cut the wrench
    ctx.translate(cx, cy)
    ctx.rotate(math.radians(ang))
    ctx.set_source_rgba(*VIOLET, 1)
    end = L / 2 - L * 0.06 if ring_end else L / 2                      # no ring: the handle runs to the end
    rrect(ctx, -L / 2 + L * 0.16, -hw, end, hw, hw)                    # handle, rounded end
    ctx.fill()
    ctx.arc(-L / 2 + R, 0, R, 0, 2 * math.pi)                          # head
    ctx.fill()
    if ring_end:
        ctx.arc(L / 2 - L * 0.06, 0, hw * 1.25, 0, 2 * math.pi)        # ring end
        ctx.fill()
    ctx.set_operator(cairo.OPERATOR_DEST_OUT)
    ctx.rectangle(-L / 2 - 1, -R * 0.38, R * 1.05, R * 0.76)           # jaw opening
    ctx.fill()
    if ring_hole and ring_end:
        ctx.arc(L / 2 - L * 0.06, 0, hw * 0.5, 0, 2 * math.pi)         # ring hole
        ctx.fill()
    ctx.set_operator(cairo.OPERATOR_OVER)
    ctx.pop_group_to_source()
    ctx.paint()
    ctx.restore()


def shirt_path(ctx, cx, cy, s):
    u = s / 10
    pts = [(-1.5, -4.5), (-4.8, -3.2), (-5.6, -0.6), (-3.6, 0.2), (-3.2, -1.4), (-3.2, 4.8), (3.2, 4.8),
           (3.2, -1.4), (3.6, 0.2), (5.6, -0.6), (4.8, -3.2), (1.5, -4.5)]
    ctx.new_path()
    ctx.move_to(cx + pts[0][0] * u, cy + pts[0][1] * u)
    for x, y in pts[1:]:
        ctx.line_to(cx + x * u, cy + y * u)
    ctx.curve_to(cx + 1.0 * u, cy - 3.0 * u, cx - 1.0 * u, cy - 3.0 * u, cx - 1.5 * u, cy - 4.5 * u)
    ctx.close_path()


WRENCH_WIDTH = 0.58   # repair nanites wrench thickness (1 = the standard wrench)


# ------------------------------------------------------------------ repair nanites: scanner screen
# The repair nanites module is a screen that shows the item being repaired, scanned like a barcode:
# a line at the item's health level, with a purple wash below it, carried by emitter heads riding
# rails on the screen's sides. Purple only. The item is drawn by the game, never tinted or hidden.
# Each tier changes the hardware:
#   Mk I   - one dark rail on the left, thick grey bezel with screws, plain screen, flat purple fill
#   Mk II  - metal rails on both sides with bolts, a grid, a short fading wash
#   Mk III - the rails glow and carry HP tick marks, lenses shine light cones, denser grid
#   Mk IV  - energy rails and bars on all four sides, white emitters and line, the module glows
# The atlas (layer "base") holds the still hardware; the game draws the rest every frame from the
# textures nanites_parts() makes (make_compact.py), at the positions nanites_geom() gives.
NAN_BRIGHT = (0.86, 0.78, 1.0)
NAN_SCREEN = (0.10, 0.10, 0.14)
NAN_LINE = {1: (0.78, 0.68, 1.0), 2: NAN_BRIGHT, 3: NAN_BRIGHT, 4: (1.0, 1.0, 1.0)}
NAN_LINE_W = {1: 2.2, 2: 2.0, 3: 2.4, 4: 2.8}
NAN_WASH = {1: 0, 2: 30, 3: 50, 4: 80}       # 0 = flat fill to the bottom of the screen (Mk I)
NAN_IDLE = {1: (0.36, 0.31, 0.50), 2: (0.40, 0.35, 0.55), 3: (0.40, 0.35, 0.55), 4: (1.0, 1.0, 1.0)}
NAN_GLOW_BAND = 5                             # Mk III-IV: glow above and below the scan line


def nanites_geom(x0, y0, x1, y1, tier):
    """Where everything sits on the module panel at a tier (drawing units, y down)."""
    bez = {1: 8, 2: 5, 3: 4, 4: 3}[tier]
    rail = {1: 6, 2: 8, 3: 10, 4: 10}[tier]
    rails = [x0 + bez] if tier == 1 else [x0 + bez, x1 - bez - rail]
    sx0 = x0 + bez + rail + 1
    sx1 = (x1 - bez) if tier == 1 else (x1 - bez - rail - 1)
    inset = 7 if tier == 4 else 0
    w = x1 - x0
    return dict(bez=bez, rail=rail, rails=rails, screen=(sx0, y0 + bez + inset, sx1, y1 - bez - inset),
                centre=((x0 + x1) / 2, (y0 + y1) / 2), item=w * 0.56, idle_len=w * 0.46,
                head_hw={1: 4, 2: 4, 3: 5, 4: 6}[tier], park=y1 - bez - 6,
                cone=(w * 0.3, 10 if tier == 3 else 18) if tier >= 3 else None, w=w)


def nan_line_y(screen, hp):
    sx0, sy0, sx1, sy1 = screen
    return sy1 - 2 - (sy1 - sy0 - 4) * hp


def nan_grid(ctx, x0, y0, x1, y1, step, a):
    ctx.set_source_rgba(*VIOLET, a)
    ctx.set_line_width(0.8)
    x = x0 + step
    while x < x1:
        ctx.move_to(x, y0)
        ctx.line_to(x, y1)
        x += step
    y = y0 + step
    while y < y1:
        ctx.move_to(x0, y)
        ctx.line_to(x1, y)
        y += step
    ctx.stroke()


def nan_screws(ctx, x0, y0, x1, y1, d):
    for (x, y) in ((x0 + d, y0 + d), (x1 - d, y0 + d), (x1 - d, y1 - d), (x0 + d, y1 - d)):
        ctx.arc(x, y, 3, 0, 2 * math.pi)
        ctx.set_source_rgb(0.55, 0.55, 0.6)
        ctx.fill()
        ctx.move_to(x - 2, y)
        ctx.line_to(x + 2, y)
        ctx.set_source_rgb(0.3, 0.3, 0.34)
        ctx.set_line_width(1)
        ctx.stroke()


def nan_glow_bar(ctx, x0, y0, x1, y1, r, vertical):
    """Mk IV energy rail or bar: a glowing tube, brightest along its middle."""
    g = cairo.LinearGradient(x0, 0, x1, 0) if vertical else cairo.LinearGradient(0, y0, 0, y1)
    for s, a in ((0, 0.1), (0.5, 0.9), (1, 0.1)):
        g.add_color_stop_rgba(s, *VIOLET, a)
    rrect(ctx, x0, y0, x1, y1, r)
    ctx.set_source(g)
    ctx.fill()


def nanites_screen_base(ctx, x0, y0, x1, y1, tier):
    """The still hardware: frame, rails, screen and its grid (the atlas)."""
    G = nanites_geom(x0, y0, x1, y1, tier)
    bez, rail, w = G["bez"], G["rail"], G["w"]
    cx, cy = G["centre"]
    sx0, sy0, sx1, sy1 = G["screen"]
    if tier == 4:
        _glow_disc(ctx, cx, cy, w * 0.85, VIOLET, 1.0)
    rrect(ctx, x0, y0, x1, y1, 12)
    ctx.set_source_rgb(*{1: (0.36, 0.36, 0.40), 2: (0.26, 0.26, 0.31), 3: (0.15, 0.13, 0.21), 4: (0.13, 0.10, 0.20)}[tier])
    ctx.fill_preserve()
    ctx.set_source_rgb(*{1: OUTLINE, 2: OUTLINE, 3: VIOLET, 4: NAN_BRIGHT}[tier])
    ctx.set_line_width(3 if tier < 4 else 3.5)
    ctx.stroke()
    if tier == 1:
        nan_screws(ctx, x0, y0, x1, y1, 4)
    for rx in G["rails"]:
        if tier == 4:
            nan_glow_bar(ctx, rx, y0 + bez, rx + rail, y1 - bez, 3, True)
            ctx.rectangle(rx + rail / 2 - 0.8, y0 + bez + 2, 1.6, w - 2 * bez - 4)
            ctx.set_source_rgb(*NAN_BRIGHT)
            ctx.fill()
            continue
        rrect(ctx, rx, y0 + bez, rx + rail, y1 - bez, 2)
        ctx.set_source_rgb(*{1: (0.22, 0.22, 0.25), 2: (0.40, 0.40, 0.46), 3: (0.20, 0.17, 0.28)}[tier])
        ctx.fill()
        ctx.rectangle(rx + rail / 2 - 1, y0 + bez + 3, 2, w - 2 * bez - 6)      # the slot the head rides in
        ctx.set_source_rgb(0.1, 0.1, 0.12)
        ctx.fill()
        if tier == 2:
            for y in (y0 + bez + 4, y1 - bez - 4):
                ctx.arc(rx + rail / 2, y, 1.6, 0, 2 * math.pi)
                ctx.set_source_rgb(0.6, 0.6, 0.65)
                ctx.fill()
        if tier == 3:
            g = cairo.LinearGradient(0, y1 - bez, 0, y0 + bez)
            g.add_color_stop_rgba(0, *VIOLET, 0.9)
            g.add_color_stop_rgba(1, *VIOLET, 0.2)
            ctx.rectangle(rx + rail / 2 - 1, y0 + bez + 3, 2, w - 2 * bez - 6)
            ctx.set_source(g)
            ctx.fill()
            for k in range(11):                                                # HP scale, every 10%
                yy = (y1 - bez - 4) - (w - 2 * bez - 8) * k / 10
                L = 3 if k % 5 else 4.5
                ctx.rectangle(rx + (rail - L if rx > cx else 0), yy - 0.5, L, 1)
            ctx.set_source_rgba(*NAN_BRIGHT, 0.8)
            ctx.fill()
    if tier == 4:
        for yy in (y0 + bez, y1 - bez - 6):
            nan_glow_bar(ctx, x0 + bez + rail + 2, yy, x1 - bez - rail - 2, yy + 6, 2, False)
    rrect(ctx, sx0, sy0, sx1, sy1, 4)
    ctx.set_source_rgb(*{1: (0.07, 0.07, 0.08), 2: NAN_SCREEN, 3: (0.08, 0.07, 0.13), 4: (0.12, 0.08, 0.20)}[tier])
    ctx.fill()
    ctx.save()
    rrect(ctx, sx0, sy0, sx1, sy1, 4)
    ctx.clip()
    if tier == 2:
        nan_grid(ctx, sx0, sy0, sx1, sy1, 11.2, 0.14)
    if tier >= 3:
        nan_grid(ctx, sx0, sy0, sx1, sy1, 8, 0.22)
    if tier == 4:
        g = cairo.RadialGradient(cx, cy, 0, cx, cy, w * 0.5)
        g.add_color_stop_rgba(0, *VIOLET, 0.55)
        g.add_color_stop_rgba(1, *VIOLET, 0)
        ctx.rectangle(sx0, sy0, w, w)
        ctx.set_source(g)
        ctx.fill()
    ctx.restore()


def nan_head(ctx, x, y, rail, tier, left):
    """An emitter head on a rail at height y; Mk III-IV have a lens facing the screen."""
    hw = {1: 4, 2: 4, 3: 5, 4: 6}[tier]
    if tier == 4:
        _glow_disc(ctx, x, y, 16, VIOLET, 1.0)
    rrect(ctx, x - rail / 2 - 1.5, y - hw, x + rail / 2 + 1.5, y + hw, 2)
    ctx.set_source_rgb(*{1: (0.55, 0.55, 0.6), 2: (0.7, 0.7, 0.76), 3: (0.75, 0.68, 0.95), 4: (1, 1, 1)}[tier])
    ctx.fill()
    if tier >= 3:
        lx = x + (rail / 2 + 1.5) * (1 if left else -1)
        ctx.arc(lx, y, 2.4 if tier == 3 else 3, 0, 2 * math.pi)
        ctx.set_source_rgb(*(NAN_BRIGHT if tier == 3 else (1, 1, 1)))
        ctx.fill()


def nan_idle_wrench(ctx, cx, cy, L, tier, w):
    """Shown while there is nothing to repair; Mk IV's is lit white with a soft glow."""
    global VIOLET
    if tier == 4:
        g = cairo.RadialGradient(cx, cy, 0, cx, cy, w * 0.4)
        g.add_color_stop_rgba(0, *VIOLET, 0.6)
        g.add_color_stop_rgba(1, *VIOLET, 0)
        ctx.arc(cx, cy, w * 0.4, 0, 2 * math.pi)
        ctx.set_source(g)
        ctx.fill()
    old, VIOLET = VIOLET, NAN_IDLE[tier]           # wrench() draws in VIOLET
    wrench(ctx, cx, cy, L, 135, w=WRENCH_WIDTH, ring_hole=False, ring_end=False)
    VIOLET = old


def nan_sparkles(ctx, screen):
    """Mk IV: nanite sparkles in the screen's corners while repairing (never over the item)."""
    sx0, sy0, sx1, sy1 = screen
    for (x, y, r) in ((sx0 + 8, sy0 + 8, 1.2), (sx1 - 9, sy0 + 12, 1.0), (sx1 - 8, sy1 - 9, 1.1), (sx0 + 10, sy1 - 14, 0.9)):
        g = cairo.RadialGradient(x, y, 0, x, y, r * 3)
        g.add_color_stop_rgba(0, *VIOLET, 0.9)
        g.add_color_stop_rgba(1, *VIOLET, 0)
        ctx.arc(x, y, r * 3, 0, 2 * math.pi)
        ctx.set_source(g)
        ctx.fill()
        ctx.arc(x, y, r, 0, 2 * math.pi)
        ctx.set_source_rgb(1, 1, 1)
        ctx.fill()


def upright_nanites(ctx, x0, y0, x1, y1, outer, side):
    """Repair nanites scanner screen (see above). The atlas ("base") is the still hardware; drawn
    whole (icons, previews) it also shows the idle look: the wrench, with the heads parked."""
    tier = 4 if TIER is None else TIER + 1
    if want("base"):
        nanites_screen_base(ctx, x0, y0, x1, y1, tier)
    if LAYER is None:
        G = nanites_geom(x0, y0, x1, y1, tier)
        nan_idle_wrench(ctx, *G["centre"], G["idle_len"], tier, G["w"])
        for rx in G["rails"]:
            nan_head(ctx, rx + G["rail"] / 2, G["park"], G["rail"], tier, rx < G["centre"][0])


def _glow_disc(ctx, x, y, r, col, a=1.0):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, 0.92, 1, 0.94, a)
    g.add_color_stop_rgba(0.35, *col, 0.85 * a)
    g.add_color_stop_rgba(1, *col, 0)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.set_source(g)
    ctx.fill()


def _leaf_long(ctx, s):
    """Upright pointed leaf (tip at the top), stretched a little for a longer look."""
    ctx.save()
    ctx.scale(0.92, 1.16)
    ctx.new_path()
    ctx.move_to(0, 0.40 * s)
    ctx.curve_to(-0.42 * s, 0.22 * s, -0.36 * s, -0.22 * s, 0, -0.48 * s)
    ctx.curve_to(0.36 * s, -0.22 * s, 0.42 * s, 0.22 * s, 0, 0.40 * s)
    ctx.close_path()
    ctx.restore()


def _bolt_path(ctx, cx, cy, s):
    pts = [(0.10, -0.50), (-0.28, 0.06), (-0.02, 0.06), (-0.12, 0.50), (0.28, -0.08), (0.02, -0.08)]
    ctx.new_path()
    ctx.move_to(cx + pts[0][0] * s, cy + pts[0][1] * s)
    for x, y in pts[1:]:
        ctx.line_to(cx + x * s, cy + y * s)
    ctx.close_path()


def _arc_arrow(ctx, r, a0, a1, w, col):
    """Arc of radius r from angle a0 to a1 (clockwise, radians) with an arrowhead at a1."""
    head = min(0.5, (a1 - a0) * 0.35)
    ctx.new_sub_path()
    ctx.arc(0, 0, r, a0, a1 - head * 0.6)
    ctx.set_source_rgba(*col, 1)
    ctx.set_line_width(w)
    ctx.set_line_cap(cairo.LINE_CAP_BUTT)
    ctx.stroke()
    ctx.arc(r * math.cos(a0), r * math.sin(a0), w / 2, 0, 2 * math.pi)   # rounded tail
    ctx.fill()
    ba = a1 - head
    bx, by = math.cos(ba), math.sin(ba)
    ctx.move_to(r * math.cos(a1), r * math.sin(a1))
    ctx.line_to((r + w * 1.1) * bx, (r + w * 1.1) * by)
    ctx.line_to((r - w * 1.1) * bx, (r - w * 1.1) * by)
    ctx.close_path()
    ctx.fill()


GLOW_GREEN = (0.56, 0.96, 0.66)   # lit arrows on Mk I-III: a brighter green, not white


def _core_ring(ctx, d, tier):
    """One arrow per tier, at most three (Mk IV keeps three and lights the bolt instead).
    On Mk I-III the arrows are lit in a brighter green (no glow)."""
    R, w = d * 0.38, d * 0.075
    lit = tier < 4
    n = min(tier, 3)
    span = 2 * math.pi / n
    gap = math.radians(16)
    arcs = [(-math.pi / 2 + k * span + gap / 2, -math.pi / 2 + k * span + gap / 2 + span - gap) for k in range(n)]
    for a0, a1 in arcs:
        _arc_arrow(ctx, R, a0, a1, w, GLOW_GREEN if lit else GREEN)


def upright_power_core(ctx, x0, y0, x1, y1, outer, side):
    """Compact DSU power core: arrows chasing round a circle (recycling) with a power bolt in the
    middle. The number of arrows matches the tier, up to three; at Mk IV (no power needed) the
    bolt lights up and the module glows."""
    global PIVOTS
    tier = 4 if TIER is None else TIER + 1
    ix0, iy0, ix1, iy1 = upright_inner(ctx, x0, y0, x1, y1, outer, None)
    cx, cy = (ix0 + ix1) / 2, (iy0 + iy1) / 2
    PIVOTS = {"anim0": (cx, cy)}
    d = min(ix1 - ix0, iy1 - iy0)
    dim = (0.32, 0.64, 0.44)       # Mk I-III bolt: softly lit green (Mk IV: white)
    light = (0.90, 1.0, 0.93)
    ctx.save()
    ctx.translate(cx, cy)
    if tier == 4 and want("base"):
        _glow_disc(ctx, 0, 0, d * 0.55, GREEN, 0.45)
    if want("anim0"):              # the arrow ring (spun by the game)
        _core_ring(ctx, d, tier)
    if not want("base"):
        ctx.restore()
        return
    _bolt_path(ctx, 0, 0, d * 0.42)
    ctx.set_source_rgba(*(light if tier == 4 else dim), 1)
    ctx.fill_preserve()
    ctx.set_source_rgb(*BAY)
    ctx.set_line_width(1.2)
    ctx.stroke()
    ctx.restore()


UPRIGHT = {"DriveBay": upright_drive_bay, "Gauge": upright_gauge, "PowerCell": upright_power_cell,
           "Battery": upright_battery, "Nanites": upright_nanites,
           "PowerCore": upright_power_core,
           "Cryo": lambda c, *a: upright_cryo(c, *a[:5]), "Comms": lambda c, *a: upright_comms(c, *a[:5])}


def module_rect(side, horizontal):
    """Screen rect of a module and which edge faces outward."""
    cx = T / 2 if side == "Left" else 2.5 * T
    cy = m.mid_y()
    if horizontal:
        return (cx - 58, cy - 48, cx + 58, cy + 48), ("left" if side == "Left" else "right")
    # +90 degree turn: local (x, y) -> (S/2 - (y - S/2), S/2 + (x - S/2))
    mx, my = S / 2 - (cy - S / 2), S / 2 + (cx - S / 2)
    return (mx - 48, my - 58, mx + 48, my + 58), ("top" if side == "Left" else "bottom")


# ------------------------------------------------------------------ layer rendering
def new_layer(horizontal):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
    ctx = cairo.Context(surf)
    ctx.save()
    if not horizontal:
        ctx.translate(S / 2, S / 2)
        ctx.rotate(math.radians(90))
        ctx.translate(-S / 2, -S / 2)
    return surf, ctx


def render_base(horizontal):
    surf, ctx = new_layer(horizontal)
    m.housing(ctx)
    m.intake_pad(ctx)
    ctx.restore()
    return surf


def render_module(name, side, horizontal):
    """Modules are never rotated: each is drawn upright in screen space in its slot."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
    ctx = cairo.Context(surf)
    (x0, y0, x1, y1), outer = module_rect(side, horizontal)
    UPRIGHT[name](ctx, x0, y0, x1, y1, outer, side)
    return surf


ALL = list(UPRIGHT)

if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(f"{out}/Base", exist_ok=True)
    os.makedirs(f"{out}/Modules", exist_ok=True)
    for horizontal, rots in ((True, ("north", "south")), (False, ("east", "west"))):
        base = render_base(horizontal)
        for rot in rots:
            base.write_to_png(f"{out}/Base/SlimDSU_Base_{rot}.png")
        for name in ALL:
            for side in ("Left", "Right"):
                layer = render_module(name, side, horizontal)
                for rot in rots:
                    layer.write_to_png(f"{out}/Modules/SlimDSU_{name}_{side}_{rot}.png")
