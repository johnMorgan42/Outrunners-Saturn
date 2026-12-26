#!/usr/bin/env python3
"""YOU'RE IN CAR NUMBER 1 ! (or 2), which the arcade shows before a race, for the text layer.
usage: convert_number.py orunners.zip TOOLSDIR REFDIR OUTDIR [SHEET.png]
Writes number.bin: {u16 tiles, u16 w, u16 h, u16 0}, 16 colours for each of the nine cars (Virtua Formula has the blue of the third), two pictures of w x h cells, then the tiles, 32 bytes each.
Tile 0 is empty. And flag.bin: 16 colours for each car, then the flags with 1 and 2, 40 x 40 pixels of 4 bits."""
import struct, sys
sys.path.insert(0, sys.argv[2])
import numpy as np
import render_world as W

rom, OUT = W.Rom(sys.argv[1]), sys.argv[4]
v = np.fromfile(sys.argv[3] + "/hud_pal.bin", "<u2").astype(int)[0x4000:0x8000]
PAL = np.stack([v >> 12 & 1 | v << 1 & 30, v >> 13 & 1 | v >> 3 & 30, v >> 14 & 1 | v >> 7 & 30], -1).astype(np.uint8) * 8
WIDE, HIGH = 30, 6

def part(i, word):
    im = np.array(rom.part(0x34, i, word, PAL)).astype(int)
    c = im[..., 0] >> 3 | im[..., 1] >> 3 << 5 | im[..., 2] >> 3 << 10
    return np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, 0, c))

def canvas(*parts):
    a = np.full((HIGH * 8, WIDE * 8), -1)
    for p, x, y in parts:
        h, w = p.shape; q = a[y:y + h, x:x + w]; p = p[:q.shape[0], :q.shape[1]]; q[p >= 0] = p[p >= 0]
    return a

# the arcade's places, moved by a few points to need fewer tiles; the corner of the picture is at (40, 80) on the screen
words = canvas((part(9293, 0x16C0), 0, 3), (part(9294, 0x16C0), 12, 27), (part(9295, 0x16C0), 221, 27))
KINDS = [0x10B0, 0x10C0, 0x10A0, 0x1090, 0x1080, 0x10E0, 0x10F0, 0x10D0, 0x10A0]        # the number has the colour of the car
digit = lambda n, w: canvas((part(9311 + n, w), 196 if n == 0 else 188, 8))
numbers = [np.stack([digit(n, w) for w in KINDS], -1) for n in (0, 1)]
pens = [tuple(t) for t in np.unique(np.concatenate([n.reshape(-1, len(KINDS)) for n in numbers]), axis=0) if t[0] >= 0]
colours = [int(c) for c in np.unique(words) if c >= 0]; FIRST = len(colours) + 1
print("colours", len(colours), len(pens)); assert len(colours) + len(pens) < 16
tiles, cells = [bytes(32)], []
for n in numbers:
    q = np.zeros(words.shape, "u1")
    for i, c in enumerate(colours): q[words == c] = i + 1
    for i, t in enumerate(pens): q[(n == t).all(-1)] = FIRST + i
    for y in range(0, HIGH * 8, 8):
        for x in range(0, WIDE * 8, 8):
            t = q[y:y + 8, x:x + 8]; k = (t[:, ::2] << 4 | t[:, 1::2]).tobytes()
            if k not in tiles: tiles.append(k)
            cells.append(tiles.index(k))
print("tiles", len(tiles))
be = lambda l: struct.pack(">%dH" % len(l), *l)
table = [([0] + colours + [int(t[k]) for t in pens] + [0] * 15)[:16] for k in range(len(KINDS))]
open(f"{OUT}/number.bin", "wb").write(be([len(tiles), WIDE, HIGH, 0]) + b"".join(map(be, table)) + be(cells) + b"".join(tiles))

# the flag that stands on the car while the view flies up to it, with the same number (0x33A32 in the arcade program lists its colours)
FPAL = rom.palette(0)
def fpart(f, i, word):
    a = np.array(rom.part(f, i, word, FPAL)).astype(int); return np.where(a[..., 3] == 0, -1, np.where(a[..., 3] == 110, 0, a[..., 0] >> 3 | a[..., 1] >> 3 << 5 | a[..., 2] >> 3 << 10))
flags = []
for n in (0, 1):
    per = []
    for w in KINDS:
        a = np.full((37, 40), -1); p = fpart(0x36, 4819, w); a[37 - p.shape[0]:, :p.shape[1]] = p[:, :40]
        d = fpart(0x34, 4821 + n, w); x, y = 21 - d.shape[1] // 2, 37 - 22 - d.shape[0]; q = a[y:y + d.shape[0], x:x + d.shape[1]]; q[d >= 0] = d[:, :q.shape[1]][d >= 0]; per.append(a)
    flags.append(np.stack(per, -1))
fpens = [tuple(t) for t in np.unique(np.concatenate([f.reshape(-1, len(KINDS)) for f in flags]), axis=0) if t[0] >= 0]; print("flag colours", len(fpens)); assert len(fpens) < 16
out = b"".join(be(([0] + [0x8000 | int(t[k]) for t in fpens] + [0] * 15)[:16]) for k in range(len(KINDS)))
for f in flags:
    q = np.zeros((40, 40), "u1")
    for i, t in enumerate(fpens): q[3:][(f == t).all(-1)] = i + 1
    out += (q[:, ::2] << 4 | q[:, 1::2]).tobytes()
open(f"{OUT}/flag.bin", "wb").write(out); print("flag", len(out))
if len(sys.argv) > 5:
    from PIL import Image
    rgb = lambda c: np.where((c < 0)[..., None], (90, 120, 160), np.stack([(c & 31) << 3, (c >> 5 & 31) << 3, (c >> 10 & 31) << 3], -1)).astype("u1")
    Image.fromarray(np.vstack([np.hstack([rgb(f[..., k]) for k in range(len(KINDS))]) for f in flags])).resize((1280, 296), 0).save(sys.argv[5])
