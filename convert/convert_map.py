#!/usr/bin/env python3
"""The world map shown after a race, one for each way round the world. Adds to what convert_menu.py wrote.

usage: convert_map.py orunners.zip TOOLSDIR OUTDIR REFDIR "Virtua Racing Deluxe.bin"
Writes OUTDIR/MENU.BIN: two pictures (east, west), each 256 colours and 320 x 224 pixels, then places, signs and small cars.

Every piece of road has colour numbers of its own, so it lights up by a change of three colours. Numbers from 80, three each:
0 the first road, 1 the first fork, 2 to 16 the level roads (first the one after the first fork, then the two after that ...,
from the top), 17 to 26 the forks at their ends, 27 to 46 the slanted roads up and down from each of those forks.
"""
import struct, sys
import numpy as np
from PIL import Image
CARTRIDGE, REF = sys.argv.pop(), sys.argv.pop()
import formula
from convert_car import rom, pixels, palette_word, OUT

PLAIN, NODE = (248, 248, 184), [(56, 240, 248), (0, 120, 128), (24, 168, 232)]      # colours that change: the road, the forks
ROADS = 80                                              # first colour number of the roads
load = lambda name: np.array(Image.open(f"{REF}/map/{name}.png").convert("RGB"))[:, :320].astype(int)
c15 = lambda c: (c[0] * 31 + 127) // 255 | (c[1] * 31 + 127) // 255 << 5 | (c[2] * 31 + 127) // 255 << 10
is_ = lambda a, c: (a == c).all(-1)
be16 = lambda a: np.asarray(a).astype(">u2").tobytes()
east, west = load("east_plain"), load("west_plain")

# Middle of the forks and of the ends, by step and from the top
FORKS = {0: [(24, 108), (75, 108), (132, 88), (121, 129), (189, 68), (178, 109), (167, 150), (246, 48), (235, 89), (224, 130), (213, 171)],
         1: [(304, 108), (253, 108), (207, 88), (196, 129), (161, 68), (150, 109), (139, 150), (115, 48), (104, 89), (93, 130), (82, 171)]}
ENDS = {0: [(305, 27), (294, 68), (283, 109), (272, 150), (261, 191)], 1: [(68, 27), (58, 68), (46, 109), (35, 150), (25, 191)]}
START = {0: (13, 150), 1: (293, 150)}
level = lambda d, r: 2 + d * (d - 1) // 2 + r                       # step d = 1 to 5, r from the top


def lines(side):
    """[(number, x0, y0, x1, y1)]"""
    f, e = FORKS[side], ENDS[side]
    at = lambda d, r: (f + e)[1 + d * (d - 1) // 2 + r]
    out = [(0, *START[side], *f[0]), (2, *f[0], *f[1])]
    for d in range(1, 5):
        for r in range(d):
            x, y = at(d, r)
            for down in (0, 1):
                xe, ye = at(d + 1, r + down); corner = x - (ye - y) * 11 / 42
                out += [(27 + 2 * (d * (d - 1) // 2 + r) + down, x, y, corner, ye), (level(d + 1, r + down), corner, ye, xe, ye)]
    return out


def away(x, y, l):
    _, x0, y0, x1, y1 = l; dx, dy = x1 - x0, y1 - y0
    t = np.clip(((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy), 0, 1)
    return np.hypot(x - x0 - t * dx, y - y0 - t * dy)


class Colours:
    """Numbers 1 to 79 for everything that stays as it is"""
    def __init__(self): self.n = {}
    def of(self, c): return self.n.setdefault(c15(c), len(self.n) + 1)


table = Colours()


def picture(side, a):
    out = np.zeros((224, 320), int); all_lines = lines(side)
    for c in np.unique(a.reshape(-1, 3), axis=0):
        c = tuple(int(v) for v in c)
        if c != PLAIN and c not in NODE: out[is_(a, c)] = table.of(c)
    for y, x in np.argwhere(is_(a, PLAIN)):
        near = min(all_lines, key=lambda l: away(x, y, l))
        off = side == 0 and x < 20 and y < 115 or side == 1 and x > 308 and y < 115     # the road to the other half of the world
        out[y, x] = table.of(PLAIN) if off else ROADS + 3 * near[0]
    for k, c in enumerate(NODE):
        for y, x in np.argwhere(is_(a, c)):
            n = min(range(11), key=lambda i: abs(FORKS[side][i][0] - x) + abs(FORKS[side][i][1] - y))
            assert abs(FORKS[side][n][0] - x) + abs(FORKS[side][n][1] - y) < 12 or c == NODE[2], (x, y)
            out[y, x] = ROADS + 3 * (1 if n == 0 else 16 + n) + k
    return out


def numbered(o, clear): return np.where(clear, 0, np.array([[table.of(tuple(int(v) for v in p)) for p in row] for row in o]) if o.size else 0)


pics = [picture(0, east), picture(1, west)]
signs = []                                              # (left, top from the middle of the fork or end, pixels)
for n in (197, 203, 193, 196, 194, 201, 195):           # a CHECKPOINT sign turning round once
    a = load(f"east_{n}"); f = [0, 1, 3, 6, 10]
    cut = lambda p: np.stack([p[FORKS[0][k][1] - 24:FORKS[0][k][1] - 4, FORKS[0][k][0] - 14:FORKS[0][k][0] + 15] for k in f])
    s, p = cut(a), cut(east); o = s[2]
    keep = ((s == o).all(-1).sum(0) >= 4) & ((s != p).any(-1).sum(0) >= 3)
    keep &= (o[..., 0] - o[..., 1] > 60) & (o[..., 2] < 120) & (o[..., 1] < 130) | (o.min(-1) > 200) | (o.max(-1) < 60) | (abs(o - o.mean(-1, keepdims=True)).max(-1) < 12)
    keep &= ~is_(o, PLAIN)
    signs.append((-14, -24, numbered(o, ~keep)))
a, b, box = load("east_193"), load("east_194"), (slice(172, 188), slice(216, 276))
signs.append((216 - 261, 172 - 191, numbered(a[box], (a[box] == b[box]).all(-1))))                 # FINISH
for name, plain, x0, x1 in (("east_215", east, 0, 136), ("west_215", west, 184, 320)):         # which way round
    a = load(name)[155:, x0:x1]; clear = (a == plain[155:, x0:x1]).all(-1)
    signs.append((x0, 155, numbered(a, clear)))
cars = []
for k in range(9):                                      # small cars from the side, 15 colours each; the last is Virtua Formula
    v = pixels(rom.u16(0x9DCC + 2 * k) // 3 + 48, palette_word(k), pad=1) if k < 8 else formula.pose(formula.Car(open(CARTRIDGE, "rb").read()), 48)[0]
    rgb = np.stack([v & 31, v >> 5 & 31, v >> 10 & 31], -1).astype(np.float32) * 255 / 31; on = (v >= 0).astype(np.float32)
    rows = np.nonzero(on.any(1))[0]; cols = np.nonzero(on.any(0))[0]; w = slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)
    rgb, on = rgb[w] * on[w][..., None], on[w]; size = 38, max(1, round(38 * on.shape[0] / on.shape[1]))
    small = [np.array(Image.fromarray(np.ascontiguousarray(c)).resize(size, Image.Resampling.BOX)) for c in (on, *np.moveaxis(rgb, -1, 0))]
    solid = small[0] > .45; col = np.clip(np.stack(small[1:], -1) / np.maximum(small[0], .01)[..., None], 0, 255).astype(np.uint8)
    q = Image.fromarray(col[solid][None]).quantize(15, Image.Quantize.MEDIANCUT, kmeans=2, dither=Image.Dither.NONE)
    pal = np.array((q.getpalette() + [0] * 45)[:45]).reshape(15, 3); idx = np.zeros(solid.shape, int); idx[solid] = np.array(q)[0] + 1
    cars.append(([0] + [c15(tuple(int(v) for v in c)) for c in pal], idx))
    signs.append((-20, 3 - size[1], idx))
assert len(table.n) < ROADS, len(table.n)

fixed = [0] * 256
for c, n in table.n.items(): fixed[n] = c
for i in range(47):
    three = [c15(c) for c in NODE] if i == 1 or 17 <= i < 27 else [c15(PLAIN)] * 3
    fixed[ROADS + 3 * i:ROADS + 3 * i + 3] = three
out = b"".join(be16(fixed) + p.astype(np.uint8).tobytes() for p in pics)
places = b"".join(struct.pack(">hh", *p) for s in (0, 1) for p in FORKS[s] + ENDS[s] + [START[s]])      # 17 of each
lit = be16([c15((248, 56, 8)), c15((248, 0, 8)), c15((72, 8, 0)), c15((168, 0, 16))])                    # road, then the fork's three
head = places + lit + b"".join(be16(c[0]) for c in cars); assert len(signs) == 19
at = len(head) + 12 * len(signs); listed, data = b"", b""
for x, y, p in signs:
    p = np.pad(p, ((0, 0), (0, -p.shape[1] % 4))); listed += struct.pack(">hhhhI", x, y, p.shape[1], p.shape[0], at + len(data)); data += p.astype(np.uint8).tobytes()
open(f"{OUT}/MENU.BIN", "wb").write(out + head + listed + data)
total = len(out + head + listed + data); assert total <= 0x40000, total
print("map: colours", len(table.n), "menu file", total)

if __name__ == "__main__" and len(sys.argv) > 4:        # a look at it: the route right, right, left, right, right
    pal = np.array([(c & 31, c >> 5 & 31, c >> 10 & 31) for c in fixed]) * 8
    for i in range(47): pal[ROADS + 3 * i:ROADS + 3 * i + 3] = [(i * 53 % 200 + 55, i * 97 % 200 + 55, i * 31 % 200 + 55)] * 3
    ims = []
    for s in (0, 1):
        p = pics[s].copy()
        for n, k, (fx, fy) in [(i % 7, 0, FORKS[s][i]) for i in range(11)] + [(7, 0, ENDS[s][2]), (10 + s, 0, ENDS[s][0]), (12, 0, ENDS[s][4]), (8 + s, 0, (0, 0))]:
            x, y, g = signs[n]
            for yy, xx in np.argwhere(g): p[min(fy + y + yy, 223), min(max(fx + x + xx, 0), 319)] = g[yy, xx]
        ims.append(pal[p])
    Image.fromarray(np.concatenate(ims, 1).astype(np.uint8)).resize((1920, 672), 0).save(sys.argv[4])
