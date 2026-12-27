#!/usr/bin/env python3
"""Pack the arcade's eleven songs so that the game can read them ahead and play them from sound memory while it loads.
usage: convert_songs.py OUTDIR [NUMBER...]        (after convert_music.py: TRACK02.RAW to TRACK12.RAW become SONG00.PCM to SONG10.PCM)
44.1 kHz, one channel. A sector holds 31 blocks of 64 samples: first a shift for each block (64 bytes with padding),
then the samples as signed bytes, to be shifted up by it."""
import sys
import numpy as np
OUT = sys.argv[1]
for n in map(int, sys.argv[2:] or range(11)):
    x = np.fromfile(f"{OUT}/TRACK{n + 2:02d}.RAW", "<i2")[::2].astype(np.int32)
    b = np.pad(x, (0, -len(x) % (31 * 64))).reshape(-1, 31, 64)
    peak = np.abs(b).max(2); shift = np.zeros_like(peak)
    for s in range(1, 9): shift[peak > (127 << s - 1)] = s
    y = np.clip((b + (1 << shift >> 1)[..., None]) >> shift[..., None], -128, 127)
    err = b - (y << shift[..., None])
    head = np.zeros((len(b), 64), "u1"); head[:, :31] = shift
    np.concatenate([head, y.astype("i1").view("u1").reshape(len(b), -1)], 1).tofile(f"{OUT}/SONG{n:02d}.PCM")
    print("song", n, "sectors", len(b), "noise %.0f dB below the music" % (10 * np.log10((b.astype(float) ** 2).sum() / (err.astype(float) ** 2).sum())))
