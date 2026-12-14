"""Texture for the 3x1 digital storage unit: server-rack style (light, matching the wall I/O ports).

The building is 3x1 and rotatable (1x3 when turned). The texture is a square
3x3-tile canvas (drawSize (3,3)) with the unit in the middle row/column, so the
same art lines up in every rotation. Lighting stays upright.

The middle tile is where PRF keeps the stored items, so it gets a glowing intake pad;
the left tile is a server-rack drive bay and the right tile a capacity gauge.

Output: SlimDSU_north/_east/_south/_west.png (north = south, east = west).
Usage: python make_dsu.py <out_dir>
"""
import math
import sys
import cairocffi as cairo

T = 160                     # pixels per tile
S = 3 * T                   # square canvas, 3x3 tiles
OUTLINE = (0.05, 0.05, 0.06)
BODY_TOP = (0.96, 0.97, 0.98)
BODY_BOT = (0.80, 0.82, 0.86)
RIM = (0.58, 0.62, 0.68)
BAY = (0.17, 0.19, 0.23)
SLOT = (0.07, 0.08, 0.10)
GLOW = (115 / 255, 198 / 255, 206 / 255)   # PRF's cyan
ACCENT = (0.18, 0.62, 0.72)
MUTED = (0.34, 0.42, 0.46)                 # dimmed lights for the default (no-upgrade) modules


def rrect(ctx, x0, y0, x1, y1, r):
    ctx.new_sub_path()
    ctx.arc(x1 - r, y0 + r, r, -math.pi / 2, 0)
    ctx.arc(x1 - r, y1 - r, r, 0, math.pi / 2)
    ctx.arc(x0 + r, y1 - r, r, math.pi / 2, math.pi)
    ctx.arc(x0 + r, y0 + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def screen_gradient_fill(ctx, path_fn, stops):
    path_fn(ctx)
    ctx.save()
    ctx.identity_matrix()
    x0, y0, x1, y1 = ctx.fill_extents()
    g = cairo.LinearGradient(0, y0, 0, y1)
    for off, col in stops:
        g.add_color_stop_rgba(off, *col)
    ctx.set_source(g)
    ctx.fill()
    ctx.restore()


# Local layout: horizontal unit in the middle row of the canvas (y from T to 2T)
HOUSING = (8, T + 8, S - 8, 2 * T - 4)
R = 24


def housing(ctx):
    x0, y0, x1, y1 = HOUSING
    path = lambda c: rrect(c, x0, y0, x1, y1, R)
    ctx.save()
    ctx.set_matrix(ctx.get_matrix().multiply(cairo.Matrix(x0=4, y0=7)))
    path(ctx)
    ctx.set_source_rgba(0, 0, 0, 0.38)
    ctx.fill()
    ctx.restore()
    screen_gradient_fill(ctx, path, [(0, (*BODY_TOP, 1)), (1, (*BODY_BOT, 1))])
    rrect(ctx, x0 + 5, y0 + 5, x1 - 5, y1 - 5, R - 5)
    ctx.set_source_rgb(*RIM)
    ctx.set_line_width(2.5)
    ctx.stroke()
    path(ctx)
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(5.5)
    ctx.stroke()
    # seams between the three tile-wide sections
    for i in (1, 2):
        x = i * T
        ctx.move_to(x, y0 + 10)
        ctx.line_to(x, y1 - 10)
        ctx.set_source_rgba(0, 0, 0, 0.35)
        ctx.set_line_width(2)
        ctx.stroke()


def mid_y():
    _, y0, _, y1 = HOUSING
    return (y0 + y1) / 2


# How full each drive slot looks (fraction of the slot), top to bottom
FILL_LEFT = (0.55, 0.85, 0.30)
FILL_RIGHT = (0.75, 0.20, 0.60)


def drive_bay(ctx, cx, mirror=False, muted=True):
    """Rack bay with three drive slots and status lights, centred vertically.
    mirror=True puts the lights on the left, so both bays face outward.
    muted=True (default module look): grey lights, no accent strip, so upgrades stand out."""
    cy = mid_y()
    x0, y0, x1, y1 = cx - 58, cy - 48, cx + 58, cy + 48
    rrect(ctx, x0, y0, x1, y1, 12)
    ctx.set_source_rgb(*BAY)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(3)
    ctx.stroke()
    for i in range(3):
        sy = cy - 34 + i * 24
        if mirror:
            sx0, sx1, lx, ax = x0 + 30, x1 - 10, x0 + 17, x0 + 6
        else:
            sx0, sx1, lx, ax = x0 + 10, x1 - 30, x1 - 17, x1 - 6
        line_x = sx0 + 6          # grey label line always at the left end of the slot
        rrect(ctx, sx0, sy, sx1, sy + 14, 4)
        ctx.set_source_rgb(*SLOT)
        ctx.fill()
        fill = (FILL_LEFT if mirror else FILL_RIGHT)[i]
        ctx.rectangle(line_x, sy + 6, (sx1 - sx0 - 12) * fill, 2.5)
        ctx.set_source_rgba(*((0.40, 0.44, 0.50) if muted else (0.55, 0.60, 0.68)), 0.8)
        ctx.fill()
        ctx.arc(lx, sy + 7, 4 if muted else 4.5, 0, 2 * math.pi)
        ctx.set_source_rgba(*(MUTED if muted else GLOW), 1)
        ctx.fill()
    if muted:
        return
    # cyan accent strip down the outer edge of the bay
    ctx.move_to(ax, y0 + 10)
    ctx.line_to(ax, y1 - 10)
    ctx.set_source_rgba(*ACCENT, 1)
    ctx.set_line_width(2)
    ctx.stroke()


def capacity_gauge(ctx, cx, muted=True):
    """Right-hand module: level bars at different heights.
    muted=True (default module look): grey bars, no accent strip."""
    cy = mid_y()
    x0, y0, x1, y1 = cx - 58, cy - 48, cx + 58, cy + 48
    rrect(ctx, x0, y0, x1, y1, 12)
    ctx.set_source_rgb(*BAY)
    ctx.fill_preserve()
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(3)
    ctx.stroke()
    levels = (0.35, 0.6, 0.85, 0.5, 0.7, 0.4)
    gx0, gx1 = x0 + 12, x1 - 20
    bw = (gx1 - gx0) / len(levels)
    by0, by1 = y0 + 12, y1 - 12
    for i, lv in enumerate(levels):
        bx = gx0 + i * bw + 3
        rrect(ctx, bx, by0, bx + bw - 6, by1, 3)
        ctx.set_source_rgb(*SLOT)
        ctx.fill()
        h = (by1 - by0) * lv
        rrect(ctx, bx + 2, by1 - h + 2, bx + bw - 8, by1 - 2, 2)
        ctx.set_source_rgba(*(MUTED if muted else GLOW), 1 if muted else 0.95)
        ctx.fill()
    if muted:
        return
    # cyan accent strip down the outer edge, like the drive bay
    ctx.move_to(x1 - 6, y0 + 10)
    ctx.line_to(x1 - 6, y1 - 10)
    ctx.set_source_rgba(*ACCENT, 1)
    ctx.set_line_width(2)
    ctx.stroke()


def glow_stroke(ctx, path_fn, width):
    """Cyan line with a soft glow around it."""
    for w, a in ((width * 3.2, 0.12), (width * 2, 0.25), (width, 1.0)):
        path_fn(ctx)
        ctx.set_source_rgba(*GLOW, a)
        ctx.set_line_width(w)
        ctx.stroke()


def intake_pad(ctx):
    """Recessed intake pad on the middle tile, where the stored items are kept."""
    cx = S / 2
    cy = mid_y()
    x0, x1, y0, y1 = cx - 60, cx + 60, cy - 58, cy + 58
    rrect(ctx, x0 - 4, y0 - 4, x1 + 4, y1 + 4, 16)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    rrect(ctx, x0, y0, x1, y1, 13)
    g = cairo.RadialGradient(cx, cy, 4, cx, cy, 70)
    g.add_color_stop_rgb(0, 0.10, 0.30, 0.34)
    g.add_color_stop_rgb(1, 0.05, 0.08, 0.10)
    ctx.set_source(g)
    ctx.fill()
    for r, w in ((30, 2.5), (18, 2)):
        glow_stroke(ctx, lambda c, r=r: (c.new_sub_path(), c.arc(cx, cy, r, 0, 2 * math.pi)), w)
    ctx.arc(cx, cy, 6, 0, 2 * math.pi)
    ctx.set_source_rgba(*GLOW, 1)
    ctx.fill()
    # corner markers framing the drop zone
    for sx, sy in ((x0 + 8, y0 + 8), (x1 - 8, y0 + 8), (x0 + 8, y1 - 8), (x1 - 8, y1 - 8)):
        dx = 12 if sx < cx else -12
        dy = 12 if sy < cy else -12
        ctx.move_to(sx, sy + dy)
        ctx.line_to(sx, sy)
        ctx.line_to(sx + dx, sy)
        ctx.set_source_rgba(*GLOW, 0.9)
        ctx.set_line_width(2.5)
        ctx.stroke()


def render(horizontal):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
    ctx = cairo.Context(surf)
    ctx.save()
    if not horizontal:
        ctx.translate(S / 2, S / 2)
        ctx.rotate(math.radians(90))
        ctx.translate(-S / 2, -S / 2)
    housing(ctx)
    drive_bay(ctx, T / 2, mirror=True)
    capacity_gauge(ctx, 2.5 * T)
    intake_pad(ctx)
    ctx.restore()
    return surf


if __name__ == "__main__":
    out = sys.argv[1]
    h, v = render(True), render(False)
    for rot, surf in (("north", h), ("south", h), ("east", v), ("west", v)):
        surf.write_to_png(f"{out}/SlimDSU_{rot}.png")
