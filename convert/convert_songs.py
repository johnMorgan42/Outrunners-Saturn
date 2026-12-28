#!/usr/bin/env python3
"""Pack the arcade's eleven songs so that the game can read them ahead and play them from sound memory while it loads.
usage: convert_songs.py OUTDIR [NUMBER...]        (after convert_music.py: TRACK02.RAW to TRACK12.RAW become SONG00.PCM to SONG10.PCM)
44.1 kHz, one channel. A sector holds 31 blocks of 64 samples: first a shift for each block (64 bytes with padding),
then the samples as signed bytes, to be shifted up by it."""
import sys
import numpy as np
from pack import PART, sectors
OUT = sys.argv[1]
for n in map(int, sys.argv[2:] or range(11)):
    count = 0
    with open(f"{OUT}/TRACK{n + 2:02d}.RAW", "rb") as f, open(f"{OUT}/SONG{n:02d}.PCM", "wb") as to:
        while len(x := np.frombuffer(f.read(PART * 4), "<i2")[::2]): s = sectors(np.pad(x.astype(np.int32), (0, -len(x) % 1984))); to.write(s.tobytes()); count += len(s)
    print("song", n, "sectors", count)
