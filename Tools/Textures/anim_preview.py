"""Preview of the compact DSU's animated modules, put together the way the game draws them:
base tile (atlas cell, moving parts left out), then each animated part turned about its pivot
(texture centre + offset), in order. Speeds (degrees per tick, + clockwise) match the module defs.
Usage: python anim_preview.py <compact_out_dir> <out.gif> [still.png]
"""
import sys
from PIL import Image
import make_compact as mc
import make_dsu_modules as mm

PX = 192                  # pixels per tile in the preview
TICKS_PER_FRAME = 2       # 30 fps at normal game speed
FRAMES = 120              # 240 ticks: one full turn of the arrow ring
SPEED = {"Arrows": 1.5, "Fan": 5.0, "FanGrille": 0.0}
ROWS = [("PowerCore", 4), ("Cryo", 2)]   # repair nanites: see nanites_preview.py
BG = (38, 42, 48, 255)


def tile_base(name, tier):
    mm.TIER, mm.LAYER = tier, "base"
    surf = mc.tile_surface(0, name, PX, 0)
    mm.LAYER = None
    return Image.frombuffer("RGBA", (PX, PX), bytes(surf.get_data()), "raw", "BGRa", 0, 1)


def load(path):
    return Image.open(path).convert("RGBA").resize((PX, PX), Image.LANCZOS)


def main(src, out, still=None):
    parts = []
    for name, tiers in ROWS:
        row = []
        for t in range(tiers):
            mm.TIER = t
            layers = []
            for layer, (px, py) in mc.pivots(name).items():
                suffix = mc.SUFFIX[name][layer]
                layers.append((load(f"{src}/Modules/CompactDSU_{name}_Mk{t + 1}_{suffix}.png"), SPEED[suffix], mc.tile_offset(px, py)))
            row.append((tile_base(name, t), layers))
        parts.append(row)
    mm.TIER = None
    gap = 16
    W = 4 * PX + 5 * gap
    H = len(ROWS) * PX + (len(ROWS) + 1) * gap
    frames = []
    for fr in range(FRAMES):
        tick = fr * TICKS_PER_FRAME
        img = Image.new("RGBA", (W, H), BG)
        for r, row in enumerate(parts):
            for c, (base, layers) in enumerate(row):
                x0, y0 = gap + c * (PX + gap), gap + r * (PX + gap)
                img.alpha_composite(base, (x0, y0))
                for tex, speed, (ox, oy) in layers:
                    # game: positive angle = clockwise on screen; PIL rotates anticlockwise
                    rot = tex.rotate(-(speed * tick) % 360, resample=Image.BICUBIC)
                    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                    layer.paste(rot, (x0 + round(ox * PX), y0 - round(oy * PX)))
                    img.alpha_composite(layer)
        frames.append(img.convert("RGB"))
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=1000 * TICKS_PER_FRAME // 60, loop=0)
    if still:
        frames[7].save(still)


if __name__ == "__main__":
    main(*sys.argv[1:])
