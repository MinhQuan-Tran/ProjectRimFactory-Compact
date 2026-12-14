"""Preview for the wall-mounted textures.
Tints like CutoutComplex (base * lerp(white, colour, mask.r)) and places the ports
like the core wall lamp: on a floor tile, rotation pointing at the wall, drawn
0.9 tiles toward the wall (drawOffsetNorth/East/South/West).
Usage: python preview.py <texture_dir> [output_dir]   (output defaults to the current folder)
"""
import sys
import numpy as np
from PIL import Image, ImageDraw

d = sys.argv[1]
out_dir = sys.argv[2] if len(sys.argv) > 2 else "."
IN = np.array([144, 222, 255]) / 255
OUT = np.array([215, 169, 72]) / 255
FACINGS = ["north", "east", "south", "west"]
WALLS = {"steel": (128, 130, 136), "wood": (126, 92, 60), "hull": (70, 78, 92)}
FLOOR = (150, 144, 134)


def tinted(name, facing, col):
    base = np.asarray(Image.open(f"{d}/{name}_{facing}.png").convert("RGBA")).astype(float) / 255
    m = np.asarray(Image.open(f"{d}/{name}_{facing}m.png").convert("RGB")).astype(float)[..., :1] / 255
    rgb = base[..., :3] * (1 - m + m * col)
    return Image.fromarray((np.dstack([rgb, base[..., 3:]]) * 255).astype(np.uint8), "RGBA")


def draw_map(grid, z, material):
    """grid: list of strings, '#' = wall, '.' = floor."""
    h, w = len(grid), len(grid[0])
    img = Image.new("RGBA", (w * z, h * z))
    dr = ImageDraw.Draw(img)
    wc = WALLS[material]
    rng = np.random.default_rng(1)
    for y in range(h):
        for x in range(w):
            x0, y0 = x * z, y * z
            if grid[y][x] == "#":
                dr.rectangle([x0, y0, x0 + z - 1, y0 + z - 1], fill=wc + (255,))
                # faint texture
                for _ in range(z // 4):
                    px, py = rng.integers(0, z, 2)
                    s = int(rng.integers(-10, 10))
                    dr.point((x0 + px, y0 + py), fill=tuple(int(np.clip(c + s, 0, 255)) for c in wc) + (255,))
                ow = max(2, z // 24)
                def floor_at(xx, yy):
                    return 0 <= yy < h and 0 <= xx < w and grid[yy][xx] == "."
                if floor_at(x, y + 1):   # south face of the wall
                    face = tuple(int(c * 0.7) for c in wc)
                    dr.rectangle([x0, y0 + z - z // 5, x0 + z - 1, y0 + z - 1], fill=face + (255,))
                    dr.line([x0, y0 + z - z // 5, x0 + z, y0 + z - z // 5], fill=(0, 0, 0, 90), width=1)
                if floor_at(x, y - 1):
                    dr.rectangle([x0, y0, x0 + z - 1, y0 + ow - 1], fill=(30, 30, 30, 255))
                if floor_at(x - 1, y):
                    dr.rectangle([x0, y0, x0 + ow - 1, y0 + z - 1], fill=(30, 30, 30, 255))
                if floor_at(x + 1, y):
                    dr.rectangle([x0 + z - ow, y0, x0 + z - 1, y0 + z - 1], fill=(30, 30, 30, 255))
                if floor_at(x, y + 1):
                    dr.rectangle([x0, y0 + z - ow, x0 + z - 1, y0 + z - 1], fill=(30, 30, 30, 255))
            else:
                s = 6 if (x + y) % 2 else 0
                dr.rectangle([x0, y0, x0 + z - 1, y0 + z - 1], fill=tuple(c - s for c in FLOOR) + (255,))
    return img


DIRS = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}
OFFSET = 0.9


def place(img, z, x, y, name, rot, col):
    """Draw a port standing on floor tile (x, y), mounted on the wall in direction rot."""
    dx, dy = DIRS[rot]
    tex = tinted(name, rot, col).resize((z, z), Image.LANCZOS)
    img.alpha_composite(tex, (int(round((x + dx * OFFSET) * z)), int(round((y + dy * OFFSET) * z))))


# Sheet: each rotation in a 3x3 patch (wall on the side the port points at)
cell = 3 * 128
patches = {
    "north": ["###", "...", "..."],
    "south": ["...", "...", "###"],
    "east": ["..#", "..#", "..#"],
    "west": ["#..", "#..", "#.."],
}
rows = [("WallIOPort", IN), ("WallIOPort", OUT), ("WallAdvancedIOPort", OUT)]
sheet = Image.new("RGBA", (cell * 4 + 24, cell * len(rows) + 8 * len(rows)), (40, 40, 40, 255))
for r, (name, col) in enumerate(rows):
    for c, rot in enumerate(["north", "east", "south", "west"]):
        grid = patches[rot]
        img = draw_map(grid, 128, "steel")
        px, py = {"north": (1, 1), "south": (1, 1), "east": (1, 1), "west": (1, 1)}[rot]
        place(img, 128, px, py, name, rot, col)
        sheet.alpha_composite(img, (c * (cell + 8), r * (cell + 8)))
sheet.save(f"{out_dir}/preview_sheet.png")

# In-game zoom: a small room in three wall materials
z = 64
grid = [
    "...........",
    ".#########.",
    ".#.......#.",
    ".#.......#.",
    ".#########.",
    "...........",
]
ports = [  # (floor x, floor y, name, rotation toward wall, colour)
    (3, 2, "WallIOPort", "north", IN), (5, 0, "WallIOPort", "south", OUT),
    (7, 2, "WallAdvancedIOPort", "north", OUT),
    (2, 2, "WallIOPort", "west", IN), (8, 3, "WallAdvancedIOPort", "east", OUT),
    (4, 3, "WallAdvancedIOPort", "south", OUT), (6, 5, "WallIOPort", "north", IN),
]
rows_img = []
for mat in WALLS:
    img = draw_map(grid, z, mat)
    for x, y, name, rot, col in ports:
        place(img, z, x, y, name, rot, col)
    rows_img.append(img)
scene = Image.new("RGBA", (rows_img[0].width, rows_img[0].height * len(rows_img) + 8 * (len(rows_img) - 1)), (20, 20, 20, 255))
for i, img in enumerate(rows_img):
    scene.alpha_composite(img, (0, i * (img.height + 8)))
scene.save(f"{out_dir}/preview_ingame.png")

# Night: darken everything, then add each port's own small glow (PRF I/O port: CompGlower radius 2, cyan)
night_rows = []
for img in rows_img:
    a = np.asarray(img).astype(float) / 255
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    light = np.full((h, w), 0.30)
    for x, y, name, rot, col in ports:
        cx, cy = (x + 0.5) * z, (y + 0.5) * z
        d = np.hypot(xx - cx, yy - cy) / z
        light = np.maximum(light, 0.30 + 0.35 * np.clip(1 - d / 2.0, 0, 1))
    rgb = a[..., :3] * light[..., None]
    night_rows.append(Image.fromarray((np.dstack([rgb, a[..., 3:]]) * 255).astype(np.uint8), "RGBA"))
night = Image.new("RGBA", scene.size, (10, 10, 10, 255))
for i, img in enumerate(night_rows):
    night.alpha_composite(img, (0, i * (img.height + 8)))
night.save(f"{out_dir}/preview_night.png")
