#!/usr/bin/env python3
"""The little car that carries the lap time across the sky after a checkpoint. usage: convert_lap.py orunners.zip TOOLSDIR REFDIR OUTDIR
Writes lap.bin: for each of the eight cars 16 colours and 40 x 12 pixels of 4 bits; the numbers 1 and 2, 8 x 12 each, in colours 14 (black)
and 15 (white) of the car; then 16 colours and twelve letters of 8 x 8: 0 to 9, ' and ". Last 16 colours for the letters in white that also
serve the word BEHIND, and that word, 56 x 12."""
import struct, sys
sys.path.insert(0, sys.argv[2])
import numpy as np
from PIL import Image
import render_world as W

rom, OUT = W.Rom(sys.argv[1]), sys.argv[4]
v = np.fromfile(sys.argv[3] + "/hud_pal.bin", "<u2").astype(int)[0x4000:0x8000]
HUD = np.stack([v >> 12 & 1 | v << 1 & 30, v >> 13 & 1 | v >> 3 & 30, v >> 14 & 1 | v >> 7 & 30], -1).astype(np.uint8) * 8
PAL = rom.palette(0)
word = lambda kind: rom.u16(rom.u32(0x32BA4 + 4 * rom.u16(0x9510 + 2 * kind)))
c15 = lambda rgb: int(rgb[0]) >> 3 | int(rgb[1]) >> 3 << 5 | int(rgb[2]) >> 3 << 10 | 0x8000
pack = lambda q: (q[:, ::2] << 4 | q[:, 1::2]).astype("u1").tobytes()
base = lambda kind: rom.u16(0x9DCC + 2 * kind) // 3
SIDE = next(384 - base(k) for k in range(8) if 0 <= 384 - base(k) < 52)       # the picture of the car from the side, among its 52
out, show = b"", []
for kind in range(8):
    im = rom.part(0x2234, base(kind) + SIDE, word(kind), PAL); a = np.array(im); a[a[..., 3] == 110] = 0      # without its shadow
    im = Image.fromarray(a).convert("RGBa"); box = im.getbbox(); im = im.crop(box); by = max(4, im.width / 40, im.height / 12); small = im.resize((int(im.width / by), int(im.height / by)), Image.BOX).convert("RGBA"); a = np.array(small)
    rows = np.nonzero((a[..., 3] > 127).any(1))[0]; a = a[rows[0]:rows[-1] + 1]
    a = np.pad(a, ((12 - len(a), 0), (0, 40 - a.shape[1]), (0, 0))); solid = a[..., 3] > 127
    flat = Image.fromarray(a[..., :3][solid][None]).quantize(13, dither=0); table = np.array(flat.getpalette()[:39] + [0] * 39)[:39].reshape(13, 3)
    q = np.zeros((12, 40), "u1"); q[solid] = np.array(flat)[0] + 1
    colours = [0] + [c15(c) for c in table] + [0x8000, 0xFFFF]
    out += struct.pack(">16H", *colours) + pack(q)
    show.append(np.concatenate([[[0, 90, 200]], table, [[0, 0, 0], [255, 255, 255]]]).astype("u1")[q]); print("car", kind, "picture", base(kind) + SIDE, im.size)
one = next(i for i in range(W.SPRITE_COUNT) if rom.u16(W.SPRITE_TABLE + 12 * i) == 0xB02 and rom.u16(W.SPRITE_TABLE + 12 * i + 2) == 0xE9F8)
for i in (one, one + 1):
    a = np.array(rom.part(0x34, i, 0x1080, HUD)).astype(int); a = a[:, np.nonzero(a[..., 3].any(0))[0][0]:][:, :8]
    q = np.where(a[..., 3] == 0, 0, np.where(a[..., :3].sum(-1) > 380, 15, 14)); q = np.pad(q, ((0, 12 - len(q)), (0, 8 - q.shape[1]))).astype("u1")
    out += pack(q); show.append(np.pad((q * 17)[..., None].repeat(3, 2), ((0, 0), (0, 32), (0, 0))).astype("u1"))
letters = [0xA9E1 + 8 * d for d in range(10)] + [0xA999, 0xA971]; out += struct.pack(">16H", *([0] + [c15(HUD[0xC0 + i]) for i in range(1, 16)]))
for a in letters:
    d = rom.spr[(0xD0000 | a) * 4:][:32].reshape(8, 4); q = np.stack([d >> 4, d & 15], -1).reshape(8, 8); q = np.where(q == 15, 0, q).astype("u1")
    out += pack(q); show.append(np.pad(HUD[0xC0 + q.astype(int)], ((0, 4), (0, 32), (0, 0))))
used = {int(c) for a in letters for d in [rom.spr[(0xD0000 | a) * 4:][:32]] for c in np.stack([d >> 4, d & 15]).ravel()} - {0, 15}
a = np.array(rom.part(0x34, 9783, 0x1680, HUD)); solid = a[..., 3] > 127; table = np.unique(a[..., :3][solid], axis=0); late = [c15(HUD[0x90 + i]) for i in range(16)]
free = [i for i in range(1, 16) if i not in used]; q = np.zeros((12, 56), "u1"); assert a.shape[:2] == q.shape and len(table) <= len(free)
for i, c in zip(free, table): late[i] = c15(c); q[solid & (a[..., :3] == c).all(-1)] = i
out += struct.pack(">16H", 0, *late[1:]) + pack(q)
open(f"{OUT}/lap.bin", "wb").write(out); print("lap", len(out))
if len(sys.argv) > 5: Image.fromarray(np.vstack([np.hstack(show[k:k + 4] ) for k in (0, 4)] + [np.hstack(show[8:10] + show[10:12]), np.hstack(show[12:16]), np.hstack(show[16:20]), np.hstack(show[18:22])])).resize((960, 432), 0).save(sys.argv[5])
