"""Preview of the repair nanites scanner screen, put together the way Building_DSUModule.DrawScreen
draws it: the atlas cell, then each part stretched over its box from the <screen> values.
Top row: Mk I-IV at 45% health; bottom row: low or high health; right: idle Mk I / Mk IV, and icons.
Usage: python nanites_preview.py <compact_out_dir> <item.png> <out.png>
"""
import os
import sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_compact as mc   # noqa: E402
D = sys.argv[1] + "/Modules/"
EX = Image.open(sys.argv[2]).convert("RGBA")
PX = 160   # pixels per tile in the preview

def vals(t):
    _, v = mc.nanites_parts(t)
    def v2(s): return tuple(float(x) for x in s.strip("()").split(","))
    out = dict(v); out["screenMin"] = v2(v["screenMin"]); out["screenMax"] = v2(v["screenMax"])
    if "coneSize" in v: out["coneSize"] = v2(v["coneSize"])
    return out

def put(canvas, img, cx, cz, w, h):
    """Draw img stretched over a box centred at (cx, cz) tiles from the tile centre, z up."""
    W, H = max(1, round(w * PX)), max(1, round(h * PX))
    im = img.resize((W, H), Image.BILINEAR)
    canvas.alpha_composite(im, (round(PX / 2 + cx * PX - W / 2), round(PX / 2 - cz * PX - H / 2)))

def module(t, hp):
    v = vals(t); pre = D + f"CompactDSU_RepairNanites_Mk{t}_"
    atlas = Image.open(pre + "Atlas.png")
    C = mc.CELL; cell = atlas.crop((0, 3 * C, C, 4 * C)).crop((mc.PAD, mc.PAD, C - mc.PAD, C - mc.PAD)).resize((PX, PX))
    cv = cell.copy()
    (x0, z0), (x1, z1) = v["screenMin"], v["screenMax"]
    sw, scx = x1 - x0, (x0 + x1) / 2
    heads = [("HeadL", v["railX"][0])] + ([("HeadR", v["railX"][1])] if len(v["railX"]) > 1 else [])
    if hp is None:
        put(cv, Image.open(pre + "Idle.png"), 0, 0, v["idleSize"], v["idleSize"])
        for nm, rx in heads: put(cv, Image.open(pre + nm + ".png"), rx, v["parkY"], v["headSize"], v["headSize"])
        return cv
    ins = v["lineInset"]; lz = z0 + ins + (z1 - z0 - 2 * ins) * hp
    wl = v["washLength"]; h = (lz - z0) if wl == 0 else min(wl, lz - z0)
    if h > 0: put(cv, Image.open(pre + "Wash.png"), scx, lz - h / 2, sw, h)
    if "coneSize" in v:
        cw, ch = v["coneSize"]; rw = v["railWidth"]
        put(cv, Image.open(pre + "ConeL.png"), v["railX"][0] + rw / 2 + cw / 2, lz, cw, ch)
        put(cv, Image.open(pre + "ConeR.png"), v["railX"][1] - rw / 2 - cw / 2, lz, cw, ch)
    put(cv, EX, 0, 0, v["itemSize"], v["itemSize"])
    put(cv, Image.open(pre + "Line.png"), scx, lz, sw, v["lineHeight"])
    for nm, rx in heads: put(cv, Image.open(pre + nm + ".png"), rx, lz, v["headSize"], v["headSize"])
    if t == 4: put(cv, Image.open(pre + "Sparkles.png"), scx, (z0 + z1) / 2, sw, z1 - z0)
    return cv

out = Image.new("RGBA", (6 * (PX + 12) + 12, 2 * (PX + 12) + 12), (40, 44, 50, 255))
for c in range(4):
    out.alpha_composite(module(c + 1, 0.45), (12 + c * (PX + 12), 12))
    out.alpha_composite(module(c + 1, 0.9 if c % 2 else 0.1), (12 + c * (PX + 12), 24 + PX))
out.alpha_composite(module(1, None), (12 + 4 * (PX + 12), 12))
out.alpha_composite(module(4, None), (12 + 5 * (PX + 12), 12))
out.alpha_composite(Image.open(D + "CompactDSU_RepairNanites_Mk1_Icon.png").resize((PX, PX)), (12 + 4 * (PX + 12), 24 + PX))
out.alpha_composite(Image.open(D + "CompactDSU_RepairNanites_Mk4_Icon.png").resize((PX, PX)), (12 + 5 * (PX + 12), 24 + PX))
out.save(sys.argv[3])
