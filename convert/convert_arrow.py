#!/usr/bin/env python3
"""The arrow that the arcade shows below the car after a fork. usage: convert_arrow.py orunners.zip TOOLSDIR REFDIR OUTDIR
Writes arrow.bin: 72 x 40 pixels of 4 bits, pointing to the right, then its three tables of 16 colours."""
import struct, sys
sys.path.insert(0, sys.argv[2])
import numpy as np
import render_world as W

rom, OUT = W.Rom(sys.argv[1]), sys.argv[4]
v = np.fromfile(sys.argv[3] + "/hud_pal.bin", "<u2").astype(int)[0x4000:0x8000]
PAL = np.stack([v >> 12 & 1 | v << 1 & 30, v >> 13 & 1 | v >> 3 & 30, v >> 14 & 1 | v >> 7 & 30], -1).astype(np.uint8) * 8
index = next(i for i in range(W.SPRITE_COUNT) if rom.u16(W.SPRITE_TABLE + 12 * i) == 0x2812 and rom.u16(W.SPRITE_TABLE + 12 * i + 2) == 0x428)
ims = np.stack([np.array(rom.part(0x34, index, w, PAL)).astype(int) for w in (0x1190, 0x11A0, 0x11B0)])
c = np.where(ims[..., 3] == 110, 0, ims[..., 0] >> 3 | ims[..., 1] >> 3 << 5 | ims[..., 2] >> 3 << 10); show = ims[0, ..., 3] > 0
keys = sorted({tuple(c[:, y, x]) for y, x in zip(*np.nonzero(show))}); print("arrow", index, show.shape, "colours", len(keys)); assert len(keys) < 16 and show.shape == (40, 72)
q = np.zeros(show.shape, "u1")
for i, k in enumerate(keys): q[show & (c == np.array(k)[:, None, None]).all(0)] = i + 1
out = (q[:, ::2] << 4 | q[:, 1::2]).tobytes()
for t in range(3): out += struct.pack(">16H", *([0] + [0x8000 | int(k[t]) for k in keys] + [0] * 15)[:16])
open(f"{OUT}/arrow.bin", "wb").write(out)
if len(sys.argv) > 5:
    from PIL import Image
    Image.fromarray(np.hstack(list(ims.astype("u1")))).save(sys.argv[5])
