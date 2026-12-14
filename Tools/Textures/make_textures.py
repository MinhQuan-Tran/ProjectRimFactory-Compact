"""Wall-mounted textures for the wall I/O ports (futuristic style, light theme).

The building stands on the floor tile next to a wall, like the core wall lamp and
the Replimat Wall Terminal; its art is drawn 0.9 tiles toward the wall. So the
texture is mostly transparent: a compact unit on the wall edge, with the wall
showing through everywhere else.

Directions follow the core wall lamp: the rotation points AT the wall.
"_north" = wall to the north: the unit hangs on the wall's bottom edge,
facing down onto the port's own tile.

Per port: Graphic_Multi + CutoutComplex mask
  <Name>_north/_east/_south/_west.png  and  <Name>_northm/... .png
Mask: black = untouched, red = tinted with PRF's in/out colour (normal port's
status panel + end lights). The advanced port is output only in PRF, so it has
no tinted parts; a dark visor with a gold frame and a screen sets it apart.

Usage: python make_textures.py <out_dir>
"""
import math
import sys
import cairocffi as cairo

S = 256
C = S / 2
OUTLINE = (0.05, 0.05, 0.06)
BODY_TOP = (0.96, 0.97, 0.98)        # light body
BODY_BOT = (0.80, 0.82, 0.86)
RIM = (0.58, 0.62, 0.68)             # inner rim line
SLOT = (0.04, 0.05, 0.06)
GLOW = (115 / 255, 198 / 255, 206 / 255)   # PRF's cyan (screen text)
ACCENT = (0.18, 0.62, 0.72)          # deeper cyan so the seams read on the light body
GOLD = (0.82, 0.58, 0.16)            # deeper gold for contrast on light
ROT = {"north": 0, "east": 90, "south": 180, "west": 270}

# Local layout (art facing up): front edge of the wall is y = 0
HOUSING = (40, 3, 216, 106)          # a bit longer along the wall, rounded all round
HOUSING_R = 20
MOUTH = (64, 12, 192, 36)            # chute slot
PANEL = (70, 46, 186, 72)            # status panel (tinted), same size on both ports
LIGHTS = (54, 202)                   # x of the end lights (tinted)
SCREEN_CENTRE = (128, 71.5)          # advanced port: centre of the visor
ADV_STYLE = "framed_visor"           # advanced port look: framed_visor | brackets | gold | visor | both
VISOR_Y = 46                         # top of the dark visor band (advanced port)


def rrect(ctx, x0, y0, x1, y1, r):
    ctx.new_sub_path()
    ctx.arc(x1 - r, y0 + r, r, -math.pi / 2, 0)
    ctx.arc(x1 - r, y1 - r, r, 0, math.pi / 2)
    ctx.arc(x0 + r, y1 - r, r, math.pi / 2, math.pi)
    ctx.arc(x0 + r, y0 + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def screen_gradient_fill(ctx, path_fn, stops):
    """Fill a (rotated) path with a top-to-bottom *screen* gradient,
    so lighting stays from above whichever way the unit faces."""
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


def rotated_point(px, py, facing):
    a = math.radians(ROT[facing])
    dx, dy = px - C, py - C
    return C + dx * math.cos(a) - dy * math.sin(a), C + dx * math.sin(a) + dy * math.cos(a)


# ------------------------------------------------------------------ parts (local, rotated)
def housing(ctx, advanced):
    x0, y0, x1, y1 = HOUSING
    path = lambda c: rrect(c, x0, y0, x1, y1, HOUSING_R)
    # drop shadow, shifted down-right in screen space
    ctx.save()
    ctx.set_matrix(ctx.get_matrix().multiply(cairo.Matrix(x0=3, y0=5)))
    path(ctx)
    ctx.set_source_rgba(0, 0, 0, 0.38)
    ctx.fill()
    ctx.restore()
    # body
    screen_gradient_fill(ctx, path, [(0, (*BODY_TOP, 1)), (1, (*BODY_BOT, 1))])
    # light rim
    rrect(ctx, x0 + 4, y0 + 4, x1 - 4, y1 - 4, HOUSING_R - 4)
    ctx.set_source_rgb(*RIM)
    ctx.set_line_width(2.5)
    ctx.stroke()
    # gloss on the upper half (screen space)
    screen_gradient_fill(ctx, lambda c: rrect(c, x0 + 6, y0 + 6, x1 - 6, y1 - 6, HOUSING_R - 6),
                         [(0, (1, 1, 1, 0.10)), (0.45, (1, 1, 1, 0.02)), (1, (1, 1, 1, 0))])
    path(ctx)
    ctx.set_source_rgb(*OUTLINE)
    ctx.set_line_width(4.5)
    ctx.stroke()
    style = ADV_STYLE if advanced else None
    if style == "framed_visor":
        # dark visor panel set into the body, with the gold frame around the visor only
        vx0, vy0, vx1, vy1 = x0 + 9, VISOR_Y, x1 - 9, y1 - 9
        rrect(ctx, vx0, vy0, vx1, vy1, 12)
        ctx.set_source_rgb(0.17, 0.19, 0.23)
        ctx.fill_preserve()
        ctx.set_source_rgb(*GOLD)
        ctx.set_line_width(5.5)
        ctx.stroke()
        rrect(ctx, vx0 - 3.5, vy0 - 3.5, vx1 + 3.5, vy1 + 3.5, 15)
        ctx.set_source_rgb(*OUTLINE)
        ctx.set_line_width(1.5)
        ctx.stroke()
        rrect(ctx, vx0 + 3.2, vy0 + 3.2, vx1 - 3.2, vy1 - 3.2, 9)
        ctx.set_source_rgba(0, 0, 0, 0.5)
        ctx.set_line_width(1.2)
        ctx.stroke()
        return
    if style in ("visor", "both"):
        # dark visor band across the back of the unit, holding the screen
        ctx.save()
        rrect(ctx, x0 + 2, y0 + 2, x1 - 2, y1 - 2, HOUSING_R - 2)
        ctx.clip()
        ctx.rectangle(x0, VISOR_Y, x1 - x0, y1 - VISOR_Y)
        ctx.set_source_rgb(0.17, 0.19, 0.23)
        ctx.fill()
        ctx.rectangle(x0, VISOR_Y - 1.5, x1 - x0, 3)
        ctx.set_source_rgb(*OUTLINE)
        ctx.fill()
        ctx.rectangle(x0, VISOR_Y + 1.5, x1 - x0, 2)
        ctx.set_source_rgba(*GLOW, 0.9)
        ctx.fill()
        ctx.restore()
    if style in ("gold", "both"):
        # thick gold frame all round
        rrect(ctx, x0 + 6, y0 + 6, x1 - 6, y1 - 6, HOUSING_R - 6)
        ctx.set_source_rgb(*GOLD)
        ctx.set_line_width(7)
        ctx.stroke()
        rrect(ctx, x0 + 10, y0 + 10, x1 - 10, y1 - 10, HOUSING_R - 10)
        ctx.set_source_rgba(0, 0, 0, 0.35)
        ctx.set_line_width(1.2)
        ctx.stroke()
        path(ctx)
        ctx.set_source_rgb(*OUTLINE)
        ctx.set_line_width(4.5)
        ctx.stroke()
        return
    # cyan accent seams down the sides
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for x in (x0 + 12, x1 - 12):
        ctx.move_to(x, 28)
        ctx.line_to(x, 82)
        ctx.set_source_rgba(*ACCENT, 1)
        ctx.set_line_width(3)
        ctx.stroke()
    if advanced and style == "brackets":
        # gold corner brackets
        ctx.set_source_rgb(*GOLD)
        ctx.set_line_width(3)
        b = 14
        for cx, sx in ((x0 + 10, 1), (x1 - 10, -1)):
            ctx.move_to(cx, y1 - 10 - b)
            ctx.line_to(cx, y1 - 10)
            ctx.line_to(cx + sx * b, y1 - 10)
            ctx.stroke()


def mouth(ctx):
    """Chute slot near the front edge, glowing faintly inside."""
    x0, y0, x1, y1 = MOUTH
    rrect(ctx, x0 - 4, y0 - 4, x1 + 4, y1 + 4, 12)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    rrect(ctx, x0, y0, x1, y1, 9)
    ctx.set_source_rgb(*SLOT)
    ctx.fill_preserve()
    ctx.save()
    ctx.clip()
    # rollers
    for i in range(3):
        y = y0 + 3 + i * 8
        ctx.rectangle(x0, y, x1 - x0, 3)
        ctx.set_source_rgba(0.35, 0.38, 0.45, 0.6)
        ctx.fill()
    # inner light line at the back of the slot
    ctx.rectangle(x0 + 8, y1 - 4, x1 - x0 - 16, 2.5)
    ctx.set_source_rgba(*GLOW, 0.9)
    ctx.fill()
    ctx.restore()


def status(ctx, mask, advanced):
    """Status panel + end lights. Near-white in the base so the tint is bright, even at night."""
    if advanced:
        # The advanced port is output only in PRF, so it has no status panel or lights:
        # its gold frame and visor set it apart instead. (Its mask stays all black.)
        return
    px0, py0, px1, py1 = PANEL
    my = (py0 + py1) / 2
    if mask:
        ctx.set_source_rgb(1, 0, 0)
        rrect(ctx, px0, py0, px1, py1, 7)
        ctx.fill()
        for lx in LIGHTS:
            rrect(ctx, lx - 4, my - 9, lx + 4, my + 9, 4)
            ctx.fill()
        return
    rrect(ctx, px0 - 3, py0 - 3, px1 + 3, py1 + 3, 9)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    rrect(ctx, px0, py0, px1, py1, 7)
    g = cairo.LinearGradient(0, py0, 0, py1)
    g.add_color_stop_rgb(0, 1, 1, 1)
    g.add_color_stop_rgb(1, 0.90, 0.90, 0.90)
    ctx.set_source(g)
    ctx.fill()
    # thin scanline detail
    ctx.set_source_rgba(0, 0, 0, 0.06)
    for y in range(int(py0) + 4, int(py1) - 2, 4):
        ctx.rectangle(px0 + 6, y, px1 - px0 - 12, 1)
        ctx.fill()
    for lx in LIGHTS:
        rrect(ctx, lx - 6, my - 11, lx + 6, my + 11, 6)
        ctx.set_source_rgb(*OUTLINE)
        ctx.fill()
        rrect(ctx, lx - 4, my - 9, lx + 4, my + 9, 4)
        ctx.set_source_rgb(0.97, 0.97, 0.97)
        ctx.fill()


# ------------------------------------------------------------------ upright parts
def terminal(ctx, cx, cy, portrait):
    """Advanced port: small request screen, drawn upright (not rotated)."""
    w, h = (40, 100) if portrait else (104, 38)
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    rrect(ctx, x0, y0, x1, y1, 6)
    ctx.set_source_rgb(*OUTLINE)
    ctx.fill()
    rrect(ctx, x0 + 3, y0 + 3, x1 - 3, y1 - 3, 4)
    g = cairo.LinearGradient(0, y0, 0, y1)
    g.add_color_stop_rgb(0, 0.07, 0.22, 0.25)
    g.add_color_stop_rgb(1, 0.03, 0.10, 0.12)
    ctx.set_source(g)
    ctx.fill()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    lines = (16, 10, 14, 8, 15, 11, 13, 9) if portrait else (60, 38, 72, 30)
    step = 10.5 if portrait else 7
    for i, lw in enumerate(lines):
        y = y0 + 9 + i * step
        ctx.rectangle(x0 + 7, y - 1.75, 3.5, 3.5)
        ctx.set_source_rgba(*GLOW, 0.95)
        ctx.fill()
        ctx.move_to(x0 + 15, y)
        ctx.line_to(x0 + 15 + lw, y)
        ctx.set_source_rgba(*GLOW, 0.95)
        ctx.set_line_width(3)
        ctx.stroke()


def render(advanced, facing, mask):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S)
    ctx = cairo.Context(surf)
    if mask:
        ctx.set_source_rgb(0, 0, 0)
        ctx.paint()
    ctx.save()
    ctx.translate(C, C)
    ctx.rotate(math.radians(ROT[facing]))
    ctx.translate(-C, -C)
    if mask:
        status(ctx, True, advanced)
        ctx.restore()
        return surf
    housing(ctx, advanced)
    mouth(ctx)
    status(ctx, False, advanced)
    ctx.restore()
    if advanced:
        terminal(ctx, *rotated_point(*SCREEN_CENTRE, facing), portrait=facing in ("east", "west"))
    return surf


# Rotation (toward the wall) -> which way the art faces (away from the wall)
ART_FACING = {"north": "south", "south": "north", "east": "west", "west": "east"}

if __name__ == "__main__":
    out = sys.argv[1]
    for name, adv in (("WallIOPort", False), ("WallAdvancedIOPort", True)):
        for rot, art in ART_FACING.items():
            render(adv, art, False).write_to_png(f"{out}/{name}_{rot}.png")
            render(adv, art, True).write_to_png(f"{out}/{name}_{rot}m.png")
