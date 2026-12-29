#!/usr/bin/env python3
"""The arcade's choice of automatic or manual gears: two boards that come down behind the car (capture/tm.lua, mkboard.py).

usage: convert_board.py ROM.zip TOOLSDIR REFDIR OUTDIR
Writes OUTDIR/BOARD.BIN, big endian: u32 where the pixels start, u32 their bytes; pictures {u32 pixels, u32 colours, u16 w, u16 h};
at 0x600 a list of items as in RING.BIN. Pictures: each board (half size) in 4 states of its border and dark; then 9 pieces of
lettering in 6 shades that come and go, and dark; then the driver, 6, and the 3 of the pose he strikes when the choice is made. Items: the 9 pieces (automatic, novice, manual, speed, 2 to 6),
the driver's 4 steps to the right, 4 back to the left, then standing left 2 and right 2, then his pose left 1 and right 2.
"""
import struct
import sys
import numpy as np
from PIL import Image
sys.path.insert(0, sys.argv[2])
from render_world import Rom
rom = Rom(sys.argv[1]); z = np.load(f"{sys.argv[3]}/menu/ring.npz"); b = np.load(f"{sys.argv[3]}/menu/board.npz")
rom.lut = z["lut"].astype(int); u = z["pal"].astype(int)[:0x1000] & 0x7FFF
PAL = (np.stack([u & 31, u >> 5 & 31, u >> 10 & 31], -1) * 255 // 31).astype(np.uint8)
SHADOW = 0x07FE
infos, tex, arts = b"", bytearray(), []

def picture(p, tables):
    """One set of 4-bit pixels, with several colour tables"""
    global infos
    p = np.pad(p, ((0, 0), (0, -p.shape[1] % 8))).astype(np.uint8)
    tex.extend(b"\0" * (-len(tex) % 32)); at = len(tex); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
    for t in tables:
        tex.extend(b"\0" * (-len(tex) % 32)); infos += struct.pack(">IIHH", at, len(tex), p.shape[1], p.shape[0])
        tex.extend(np.array((list(t) + [0x8000] * 16)[:16]).astype(">u2").tobytes())

for name in ("auto", "manual"):
    c = b[name + "_pal"]; c = 0x8000 | c >> 19 & 31 | (c >> 11 & 31) << 5 | (c >> 3 & 31) << 10; c[:, 0] = 0
    picture(b[name], c)

def five(c): return 0x8000 | int(c[0]) >> 3 | int(c[1]) >> 3 << 5 | int(c[2]) >> 3 << 10
for i in (9366, 9369, 9367, 9371, *range(9372, 9377)):
    ims = np.stack([np.array(rom.part(0x2034, i, w, PAL)) for w in range(0x348, 0x355, 2)]); solid, dark = ims[0, ..., 3] == 255, ims[0, ..., 3] == 110
    keys, inv = np.unique(ims[:, solid, :3].swapaxes(0, 1).reshape(solid.sum(), -1), axis=0, return_inverse=True); assert len(keys) < 15
    p = np.zeros(solid.shape, np.uint8); p[solid] = inv.ravel() + 1; p[dark] = 15
    picture(p, [([0] + [five(k[3 * s:3 * s + 3]) for k in keys] + [0x8000] * 15)[:15] + [SHADOW] for s in range(7)])
for i in (9214, 9215, 9216, 9217, 9225, 9226, 9222, 9223, 9224):
    im = np.array(rom.part(0x2034, i, 0x346, PAL)); solid, dark = im[..., 3] == 255, im[..., 3] == 110; p = np.zeros(solid.shape, np.uint8)
    q = Image.fromarray(im[solid][None, :, :3]).quantize(14, Image.Quantize.MEDIANCUT, kmeans=4, dither=Image.Dither.NONE)
    pal = np.array((q.getpalette() + [0] * 42)[:42]).reshape(14, 3); p[solid] = np.array(q)[0] + 1; p[dark] = 15
    picture(p, [[0] + [five(np.minimum(c + 4, 255)) for c in pal] + [SHADOW]])

def item(pic, turned, x, y, w, h): return struct.pack(">BBhhHH", pic, turned, x - (w - 1) // 2, y - h + 1, w, h)
T, D = 10, 10 + 63                                      # the numbers and places are the arcade's, from its sprite list
items = [item(T, 0, 84, 116, 136, 50), item(T + 7, 0, 84, 152, 96, 23), item(T + 14, 0, 236, 116, 128, 52), item(T + 21, 0, 268, 206, 56, 27)]
for n in range(5):
    w, h = struct.unpack(">HH", infos[12 * (T + 28 + 7 * n) + 8:][:4]); items.append(item(T + 28 + 7 * n, 0, 213 if n == 0 else 212, 209, w, h))
SIZE = [(47, 96), (47, 97), (41, 98), (40, 97)]
items += [item(D + k, 1, 129 + 20 * k, 231 if k == 0 else 233, *SIZE[k]) for k in range(4)]
items += [item(D + k, 0, 189 - 20 * k, 231 if k == 0 else 233, *SIZE[k]) for k in range(4)]
items += [item(D + 4 + k, 0, 120, 231, 61, 97) for k in (0, 1)] + [item(D + 4 + k, 1, 199, 231, 61, 97) for k in (0, 1)]
items += [item(D + 6, 0, 120, 231, 61, 97), item(D + 7, 1, 199, 233, 40, 104), item(D + 8, 1, 199, 233, 40, 106)]
tex.extend(b"\0" * (-len(tex) % 32))
head = 8 + len(infos); assert head <= 0x600
out = b"".join(items); start = 0x600 + len(out) + 3 & ~3
data = (struct.pack(">II", start, len(tex)) + infos).ljust(0x600, b"\0") + out.ljust(start - 0x600, b"\0") + bytes(tex)
assert len(data) <= 0x15000 and len(tex) <= 0x28000, (hex(len(data)), hex(len(tex)))
open(f"{sys.argv[4]}/BOARD.BIN", "wb").write(data)
print("boards: pictures", len(infos) // 12, "pixels", len(tex), "file", len(data))
