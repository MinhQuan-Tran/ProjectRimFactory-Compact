import sys
from PIL import Image, ImageDraw
d = sys.argv[1]; CELL = 192; VIS = 144; PAD = 24
names = {"D": None, "P": "PowerCore", "C": "Cryo", "N": "RepairNanites"}
import os
def path(v):
    if v is None: return f"{d}/CompactDSU_Atlas.png"
    p = f"{d}/Modules/CompactDSU_{v}_Atlas.png"
    return p if os.path.exists(p) else (f"{d}/Modules/CompactDSU_{v}_Mk4_Atlas.png" if os.path.exists(f"{d}/Modules/CompactDSU_{v}_Mk4_Atlas.png") else f"{d}/Modules/CompactDSU_{v}_Mk2_Atlas.png")
atl = {k: Image.open(path(v)).convert("RGBA") for k, v in names.items()}
def piece(k, mask):
    col, rb = mask % 4, mask // 4
    x, y = col * CELL + PAD, (3 - rb) * CELL + PAD
    return atl[k].crop((x, y, x + VIS, y + VIS))
layouts = [["DPN.", "..C.", "...."], ["NDP", ".C.", "D.."], ["D.P", ".D.", "N.C"]]
imgs = []
for lay in layouts:
    h, w = len(lay), max(map(len, lay))
    g = [r.ljust(w, ".") for r in lay]
    im = Image.new("RGBA", (w * VIS + 40, h * VIS + 40), (118, 112, 104, 255)); dr = ImageDraw.Draw(im)
    for y in range(h + 1): dr.line([(20, 20 + y * VIS), (20 + w * VIS, 20 + y * VIS)], fill=(105, 100, 92), width=1)
    for x in range(w + 1): dr.line([(20 + x * VIS, 20), (20 + x * VIS, 20 + h * VIS)], fill=(105, 100, 92), width=1)
    for y in range(h):
        for x in range(w):
            k = g[y][x]
            if k == ".": continue
            mask = 0
            for bit, (dx, dy) in ((1, (0, -1)), (2, (1, 0)), (4, (0, 1)), (8, (-1, 0))):
                nx, ny = x + dx, y + dy
                if 0 <= ny < h and 0 <= nx < w and g[ny][nx] != ".": mask |= bit
            im.alpha_composite(piece(k, mask), (20 + x * VIS, 20 + y * VIS))
    imgs.append(im)
W = sum(i.width for i in imgs) + 20 * (len(imgs) - 1); H = max(i.height for i in imgs)
out = Image.new("RGBA", (W, H), (128, 130, 136, 255)); x = 0
for i in imgs: out.alpha_composite(i, (x, 0)); x += i.width + 20
out.save("/home/claude/tex/compact_preview.png")
