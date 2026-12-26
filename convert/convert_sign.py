#!/usr/bin/env python3
"""The arcade's OUCH! and CRASH, which stand below the car after a hit. usage: convert_sign.py orunners.zip TOOLSDIR OUTDIR
Writes sign.bin: for each of the two 16 colours and 80 x 40 pixels of 4 bits (the third of the arcade's four sizes)."""
import struct, sys
sys.path.insert(0, sys.argv[2])
import numpy as np
import render_world as W

rom, OUT = W.Rom(sys.argv[1]), sys.argv[3]
PAL, out, show = rom.palette(0), b"", []
for size, at, word in ((0x2714, 0xE7F3, 0x16D0), (0x2312, 0xBA69, 0x16C0)):
    i = next(i for i in range(W.SPRITE_COUNT) if rom.u16(W.SPRITE_TABLE + 12 * i) == size and rom.u16(W.SPRITE_TABLE + 12 * i + 2) == at)
    a = np.array(rom.part(0x34, i, word, PAL)); h, w = a.shape[:2]; a = np.pad(a, ((40 - h, 0), ((80 - w) // 2, 80 - w - (80 - w) // 2), (0, 0)))
    c = np.where(a[..., 3] == 0, 0, np.where(a[..., 3] == 110, 0x8000, 0x8000 | a[..., 0].astype(int) >> 3 | a[..., 1].astype(int) >> 3 << 5 | a[..., 2].astype(int) >> 3 << 10))
    keys = [0] + sorted(set(c.ravel()) - {0}); assert len(keys) <= 16; q = np.searchsorted(keys, c).astype("u1")
    out += struct.pack(">16H", *(int(k) for k in keys + [0] * (16 - len(keys)))) + (q[:, ::2] << 4 | q[:, 1::2]).tobytes(); show.append(a)
open(f"{OUT}/sign.bin", "wb").write(out); print("signs", len(out))
if len(sys.argv) > 4:
    from PIL import Image
    Image.fromarray(np.hstack(show)).resize((960, 240), 0).save(sys.argv[4])
