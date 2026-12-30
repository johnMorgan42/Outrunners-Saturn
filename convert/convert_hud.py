#!/usr/bin/env python3
"""The arcade's lettering, clock and speedometer as character graphics for the text layer.

usage: convert_hud.py orunners.zip TOOLSDIR REFDIR OUTDIR
Writes HUD.BIN: {u16 tiles, u16 pictures, u16 cells, u16 ink tiles}, BANKS x {u16 number, 15 colours}, the pictures {u16 w, u16 h, u16 first cell, 0},
the cells {bank << 12 | tile}, then the tiles, 32 bytes each. The first 64 tiles are the letters from the space on, in bank 0.
After them come the ink tiles: the letters of INK in the arcade's other colours. Four sets stand 6 lines lower, as beside STAGE and LAP
(two tiles for each letter, upper and lower; white, yellow, red, orange), then one set of yellow letters in line with the cells.
Then the last letter of FINAL STAGE, which shares its cell with the left edge of the clock: two tiles for each tens digit and two without one.
Last the clock, 3 x 3 tiles for each digit from left to right and down: ten for the tens, then ten for the ones. They need no cells.
Then the same twenty 18, 12 and 6 dots wide instead of 24: a digit that changes turns round, as in the arcade.
REFDIR/hud_pal.bin is the arcade's palette memory during a race."""
import os, struct, sys
sys.path.insert(0, sys.argv[2])
import numpy as np
import render_world as W

rom, OUT = W.Rom(sys.argv[1]), sys.argv[4]
v = np.fromfile(sys.argv[3] + "/hud_pal.bin", "<u2").astype(int)[0x4000:0x8000]
PAL = np.stack([v >> 12 & 1 | v << 1 & 30, v >> 13 & 1 | v >> 3 & 30, v >> 14 & 1 | v >> 7 & 30], -1).astype(np.uint8) * 8
FREE = [0x6F, 0x7B, 0x7C, 0x7D, 0x7E, 0x5E, 0x5F]           # colour banks no stage or car uses


def part(i, word):
    im = np.array(rom.part(0x34, i, word, PAL)).astype(int)
    c = im[..., 0] >> 3 | im[..., 1] >> 3 << 5 | im[..., 2] >> 3 << 10
    return np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, 0, c))


def on(w, h, *parts):
    """A canvas of w x h cells with pictures at (x, y)"""
    a = np.full((h * 8, w * 8), -1)
    for v, x, y in parts:
        for r in range(v.shape[0]):
            for c in range(v.shape[1]):
                if v[r, c] >= 0 and 0 <= y + r < a.shape[0] and 0 <= x + c < a.shape[1]: a[y + r, x + c] = v[r, c]
    return a


pics, banks = [], [[] for _ in FREE]
def add(bank, a): pics.append((bank, a))

letters = [part(i + 527, 0x90) for i in range(32, 96)]
add(1, on(18, 6, (part(9323, 0x16D0), 4, 0)))               # 0 READY, 1 GO
add(2, on(10, 5, (part(9324, 0x16C0), 0, 0)))
add(3, on(6, 2, (part(9339, 0x1680), 1, 4)))                # 2 STAGE, 3 LAP
add(3, on(6, 2, (part(9338, 0x1680), 1, 4)))
clock = [part(4042 + d, 0x640)[:, 3:20] for d in range(10)]     # 17 dots wide with the black edge on the left
bar = [part(i, 0x1600) for i in range(4090, 4121, 2)]
for a in [np.full((1, 1), -1)] + bar:                       # 4-20: rev counter, empty to full
    a = on(8, 4, (a, 0, 0)); a[24:, 9:] = -1; add(5, a)
for d in range(10): add(6, on(1, 2, (part(4123 + d, 0x1620), 0, 0)))     # 21-30: speed
add(6, on(3, 2, (part(4121, 0x1630), 0, 1)))                # 31 km/h
add(6, on(7, 2, (part(4068, 0x1610), 0, 0)))                # 32 AUTO
for i in range(4069, 4089): add(6, on(7, 2, (part(i, 0x1610), 0, 0)))    # 33-52: 1 of 2, 2 of 2, 1 of 3, ...

for b, a in [(0, np.hstack(letters))] + pics: banks[b] += [int(c) for c in np.unique(a) if c >= 0 and c not in banks[b]]
banks[4] = [int(c) for c in np.unique(np.hstack(clock)) if c >= 0]
INK = "0123456789'\"OFPRE-STAGINLM"                         # the same in ink() in main.c
inks = [(0, 0x90), (0, 0xB0), (0, 0xC0), (3, 0xF0)]       # bank and the arcade's colours; orange has no room in the letters' own bank
for b, word in inks: banks[b] += [int(c) for c in np.unique(np.hstack([part(ord(g) + 527, word) for g in INK])) if c >= 0 and c not in banks[b]]
for b in banks: print("bank", len(b), end=" ")
assert all(len(b) <= 15 for b in banks)
tiles, index, cells, table = [], {}, [], []


def tile(b, t):
    q = np.where(t < 0, 0, 0)
    for i, c in enumerate(banks[b]): q[t == c] = i + 1
    k = (q[:, ::2] << 4 | q[:, 1::2]).astype(np.uint8).tobytes()
    return k


for g in letters: tiles.append(tile(0, g))
index[tiles[0]] = 0
ink = []
for b, word in inks:
    for g in INK:
        a = np.full((16, 8), -1); a[6:14] = part(ord(g) + 527, word); ink += [tile(b, a[:8]), tile(b, a[8:])]
ink += [tile(0, part(ord(g) + 527, 0xB0)) for g in INK]
for a in clock + [None]:                                    # E in red, with the edge of a tens digit in its last column
    e = np.full((16, 8), -1); e[6:14] = part(ord("E") + 527, 0xC0)
    if a is not None: e[:, 7] = np.where(a[:16, 0] >= 0, a[:16, 0], e[:, 7])
    ink += [tile(0, e[:8]), tile(0, e[8:])]
for x in (7, 1):                                            # the clock's tens and ones: 18 dots apart as in the arcade, and no cell has both
    for a in clock: a = on(3, 3, (a, x, 0)); ink += [tile(4, a[i // 3 * 8:][:8, i % 3 * 8:][:, :8]) for i in range(9)]
def narrow(a, w):                                           # as the arcade's sprite chip draws it: around the middle of its 24 dots
    out = np.full((a.shape[0], 24), -1); out[:, 11 - (w - 1) // 2:][:, :w] = a[:, np.arange(w) * 24 // w]; return out
if "OUTRUNNERS_131" not in os.environ:                      # the web page still makes that disc, whose clock does not turn
    for wide in (18, 12, 6):
        for x in (4, -2):
            for d in range(10): a = on(3, 3, (narrow(part(4042 + d, 0x640), wide), x, 0)); ink += [tile(4, a[i // 3 * 8:][:8, i % 3 * 8:][:, :8]) for i in range(9)]
for b, a in pics:
    h, w = a.shape[0] // 8, a.shape[1] // 8; table.append((w, h, len(cells), 0))
    for y in range(h):
        for x in range(w):
            k = tile(b, a[y * 8:y * 8 + 8, x * 8:x * 8 + 8])
            if k not in index: index[k] = len(tiles); tiles.append(k)
            cells.append(b << 12 | index[k])
print("tiles", len(tiles), "ink", len(ink), "cells", len(cells), "pictures", len(pics)); assert len(tiles) <= 512
be = lambda x: np.asarray(x).astype(">u2").tobytes()
data = struct.pack(">4H", len(tiles), len(table), len(cells), len(ink)) + b"".join(be([n] + b + [0] * (15 - len(b))) for n, b in zip(FREE, banks))
data += b"".join(struct.pack(">4H", *t) for t in table) + be(cells); data += bytes(-len(data) % 4)
print("kept in memory", len(data)); assert len(data) <= 0xBC0      # map_under in main.c lies behind it
open(f"{OUT}/HUD.BIN", "wb").write((data + b"".join(tiles + ink)).ljust(2048, b"\0"))
