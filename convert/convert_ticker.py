#!/usr/bin/env python3
"""The letters and colours of the song names that slide past at the bottom, as the arcade draws them (0x192F5, 0x193DB).
usage: convert_ticker.py orunners.zip TOOLSDIR REFDIR OUTDIR
Writes ticker.bin: 8 tables of 16 colours, 64 letters from '@' on (8 x 8, 32 bytes each; '`' is the note), then the lines, 28 bytes each:
where the line comes to rest, and its text. The first eleven are the songs, then MEGA RADIO STATION, then eight of the Mega Drive version's (convert_mega.py)
and the one the arcade plays from the goal on."""
import struct, sys
sys.path.insert(0, sys.argv[2])
import numpy as np
import render_world as W

rom, OUT = W.Rom(sys.argv[1]), sys.argv[4]
v = np.fromfile(sys.argv[3] + "/hud_pal.bin", "<u2").astype(int)[0x4000:0x8000]
PAL = np.stack([v >> 12 & 1 | v << 1 & 30, v >> 13 & 1 | v >> 3 & 30, v >> 14 & 1 | v >> 7 & 30], -1).astype(np.uint8) * 8


def part(i, word):
    im = np.array(rom.part(0x34, i, word, PAL)).astype(int)
    c = im[..., 0] >> 3 | im[..., 1] >> 3 << 5 | im[..., 2] >> 3 << 10
    return np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, 0, c))


tones = [rom.u16(0x19561 + 2 * i) for i in range(8)]
sets = [np.stack([part(i + 527, w) for i in range(64, 128)]).reshape(-1) for w in tones]
index, tables = {}, [[0] * 16 for _ in tones]                 # one number for each group of pixels that has one colour in every table
q = np.zeros(len(sets[0]), "u1")
for k, c in enumerate(zip(*sets)):
    if c[0] < 0: continue
    if c not in index:
        index[c] = len(index) + 1; assert index[c] < 16
        for t, x in zip(tables, c): t[index[c]] = int(x) | 0x8000
    q[k] = index[c]
print("colours", len(index))
lines = b""
for i in range(12):
    a = rom.u32(0x1942C + 4 * i) & 0xFFFFFF if i < 11 else 0x1954C
    text = bytes(rom.u8(a + 2 + k) if hasattr(rom, "u8") else rom.b[a + 2 + k] if not callable(rom.b) else rom.b(a + 2 + k, 1)[0] for k in range(26))
    lines += struct.pack(">H", rom.u16(a)) + text.split(b"\0")[0].ljust(26, b"\0"); print(rom.u16(a), text.split(b"\0")[0])
for text in ("Mega Driver", "Travel Seaward", "Dream Flying", "Mega Drive Title", "Mega Drive Car Select", "Mega Drive Mode Select", "Mega Drive Finish",
             "Mega Drive Staff Roll", "Dream Flying"): text = "` " + text; lines += struct.pack(">H", 160 - 4 * len(text)) + text.encode().ljust(26, b"\0")     # centred like the others
open(f"{OUT}/ticker.bin", "wb").write(b"".join(struct.pack(">16H", *t) for t in tables) + (q[::2] << 4 | q[1::2]).tobytes() + lines)
