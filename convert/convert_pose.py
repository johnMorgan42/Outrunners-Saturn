#!/usr/bin/env python3
"""The people who stand beside each car once its gears are chosen and the boards have slid away: two for each of the arcade's eight cars, and the two
of Virtua Formula (poses.py). The man in the red shirt, who poses with them, is in BOARD.BIN.

usage: convert_pose.py ROM.zip TOOLSDIR REFDIR OUTDIR
Writes OUTDIR/POSE.BIN, big endian: u32 where the pixels start, u32 their bytes; 18 pictures {u32 pixels, u32 colours, u16 w, u16 h}, two for each car;
at 0x100 18 items as in RING.BIN: where they stand left of the car, for automatic. For manual they are 160 further to the right.
"""
import struct
import sys
import numpy as np
sys.path.insert(0, sys.argv[2])
from render_world import Rom
import poses
rom = Rom(sys.argv[1]); u = np.load(f"{sys.argv[3]}/menu/ring.npz")["pal"].astype(int)[:0x1000] & 0x7FFF
PAL = np.stack([u & 31, u >> 5 & 31, u >> 10 & 31], -1).astype(np.uint8)         # as they are, 5 bits each

# {picture, colours, x of the middle, y of the lowest row}, from the arcade's sprite list. The first of the third car
# is the only one whose colour 15 is see-through
CREW = [((2966, 0x1500, 57, 209), (2967, 0x1510, 94, 209)), ((2968, 0x1580, 60, 210), (2969, 0x1590, 90, 206)), ((2970, 0x1560, 60, 212), (2971, 0x1570, 96, 213)),
        ((9624, 0x1540, 61, 208), (2973, 0x1550, 98, 209)), ((8817, 0x1520, 60, 214), (8818, 0x1530, 87, 213)), ((8819, 0x15E0, 52, 211), (8820, 0x15F0, 96, 211)),
        ((8821, 0x15A0, 56, 208), (8822, 0x15B0, 104, 208)), ((8823, 0x15C0, 48, 211), (8824, 0x15D0, 86, 210))]
infos, items, tex = b"", b"", bytearray()


def add(v, x, y):
    """v: 15-bit colours, -1 where nothing is"""
    h, w = v.shape; left, top = x - (w - 1) // 2, y - h + 1; rows, cols = np.nonzero((v >= 0).any(1))[0], np.nonzero((v >= 0).any(0))[0]
    v = v[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]; left += cols[0]; top += rows[0]; h, w = v.shape; v = np.pad(v, ((0, 0), (0, -w % 8)), constant_values=-1); tones = np.unique(v[v >= 0]); assert len(tones) < 16, len(tones)
    p = np.where(v < 0, 0, np.searchsorted(tones, v) + 1).astype(np.uint8)
    item = struct.pack(">BBhhHH", len(infos) // 12, 0, left, top, p.shape[1], h); at = len(tex); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes()); tex.extend(b"\0" * (-len(tex) % 32))
    info = struct.pack(">IIHH", at, len(tex), p.shape[1], h); tex.extend(np.array(([0] + [0x8000 | int(t) for t in tones] + [0x8000] * 15)[:16]).astype(">u2").tobytes())
    return info, item


people = []
for two in CREW:
    for i, word, x, y in two:
        im = np.array(rom.part(0x34 if i == 2970 else 0x134, i, word, PAL)).astype(int)
        v = im[..., 0] | im[..., 1] << 5 | im[..., 2] << 10; people.append((np.where(im[..., 3] == 255, v, -1), x, y))
people += [(poses.figure(poses.DRIVER), 57, 212), (poses.figure(poses.MECHANIC), 104, 213)]
for v, x, y in people: a, b = add(v, x, y); infos += a; items += b
start = 0x100 + len(items) + 3 & ~3
data = (struct.pack(">II", start, len(tex)) + infos).ljust(0x100, b"\0") + items.ljust(start - 0x100, b"\0") + bytes(tex)
assert len(data) <= 0xA800, hex(len(data))              # POSE_MEM in main.c
open(f"{sys.argv[4]}/POSE.BIN", "wb").write(data)
print("poses: file", len(data), "pixels", len(tex))
