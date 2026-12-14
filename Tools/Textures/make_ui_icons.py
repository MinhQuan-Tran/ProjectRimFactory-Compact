"""Button icons for the compact DSU.

Usage: python make_ui_icons.py <out_dir>        (writes <out_dir>/UI/NetworkLink.png)
Copy the result to Textures/PRFC/UI/.

NetworkLink: "Link to network". Three small compact units in a triangle, joined by glowing cyan links,
with a wireless signal in the middle, in the unit's own style (light grey case, dark screen, cyan ring).
"""
import math
import os
import sys

import cairocffi as cairo

CYAN = (0.35, 0.85, 0.85)
CASE = (0.80, 0.82, 0.84)
EDGE = (0.30, 0.32, 0.35)
SCREEN = (0.10, 0.13, 0.15)
WHITE_CYAN = (0.9, 1.0, 1.0)
SIZE = 128


def rrect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def glow(ctx, x, y, r, a=0.5):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *CYAN, a)
    g.add_color_stop_rgba(1, *CYAN, 0)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.set_source(g)
    ctx.fill()


def mini_unit(ctx, cx, cy, s):
    """A small compact unit: grey case, dark screen, cyan ring."""
    rrect(ctx, cx - s / 2, cy - s / 2, s, s, s * 0.18)
    ctx.set_source_rgb(*CASE)
    ctx.fill_preserve()
    ctx.set_source_rgb(*EDGE)
    ctx.set_line_width(s * 0.06)
    ctx.stroke()
    i = s * 0.17
    rrect(ctx, cx - s / 2 + i, cy - s / 2 + i, s - 2 * i, s - 2 * i, s * 0.1)
    ctx.set_source_rgb(*SCREEN)
    ctx.fill()
    glow(ctx, cx, cy, s * 0.32, 0.45)
    ctx.arc(cx, cy, s * 0.17, 0, 2 * math.pi)
    ctx.set_source_rgb(*CYAN)
    ctx.set_line_width(s * 0.05)
    ctx.stroke()
    ctx.arc(cx, cy, s * 0.06, 0, 2 * math.pi)
    ctx.fill()


def beam(ctx, x0, y0, x1, y1, w):
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for lw, a in ((w * 3, 0.18), (w * 1.8, 0.35), (w, 1.0)):
        ctx.move_to(x0, y0)
        ctx.line_to(x1, y1)
        ctx.set_source_rgba(*CYAN, a)
        ctx.set_line_width(lw)
        ctx.stroke()


def network_link(ctx):
    pts = [(64, 30), (30, 92), (98, 92)]
    for i in range(3):
        for j in range(i + 1, 3):
            beam(ctx, *pts[i], *pts[j], 5)
    cx, cy = 64, 74                                    # wireless signal in the middle
    glow(ctx, cx, cy, 16, 0.6)
    ctx.set_source_rgb(*WHITE_CYAN)
    ctx.set_line_width(3)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for r in (7, 13):
        ctx.arc(cx, cy - 2, r, math.radians(220), math.radians(320))
        ctx.stroke()
    ctx.arc(cx, cy + 1, 3, 0, 2 * math.pi)
    ctx.fill()
    for p in pts:
        mini_unit(ctx, *p, 40)


ICONS = {"NetworkLink": network_link}

if __name__ == "__main__":
    out = os.path.join(sys.argv[1] if len(sys.argv) > 1 else "out", "UI")
    os.makedirs(out, exist_ok=True)
    for name, draw in ICONS.items():
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, SIZE, SIZE)
        draw(cairo.Context(surf))
        surf.write_to_png(os.path.join(out, name + ".png"))
        print("wrote", name)
