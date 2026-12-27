#!/usr/bin/env python3
"""The arcade's eleven songs from its recordings, as TRACK02.RAW to TRACK12.RAW for convert_songs.py. usage: convert_music.py RECDIR OUTDIR [NUMBER...]
NUMBER: only these, counted from 0"""
import os, subprocess, sys
import numpy as np
REC, OUT = sys.argv[1:3]
HZ = 44100

def read(name):
    # the recording clips on loud notes: rebuild the tops at half level
    raw = f"{REC}/{name}.f32"
    if not os.path.exists(raw):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{REC}/{name}.wav", "-af",
                        "pan=mono|c0=0.5*c0,aformat=sample_fmts=dblp,adeclip=threshold=2", "-f", "f32le", part := f"{raw}.{os.getpid()}"], check=True); os.replace(part, raw)      # whole or not at all: others may be waiting for it
    return np.fromfile(raw, "<f4")

def times(name):
    t = {}
    for l in open(f"{REC}/{name}.log"):
        p = l.split()
        if len(p) == 5 and p[3] == "idx": t.setdefault(p[2], float(p[1]))
    return t

# in the order of the arcade's own list; (code, seconds, fade). Two come round exactly and need no fade.
SONGS = [("01", 204, 4), ("02", 215, 4), ("03", 200, 4), ("04", 214.3, 4), ("05", 207, 4), ("06", 159.1, .03), ("07", 176, 3),
         ("08", 200, 4), ("0E", 200, 4), ("12", 176.5, 4), ("0D", 145.4, .03)]
for i, (code, secs, fade) in enumerate(SONGS):
    if sys.argv[3:] and str(i) not in sys.argv[3:]: continue
    x = read("M" + code); t = times("M" + code)[code.lower()]
    x = x[int(t * HZ):int((t + secs) * HZ)].astype(float)
    x *= min(.17 / x.std(), 1.1 / np.percentile(np.abs(x), 99.99))              # all about as loud
    n = int(fade * HZ); x[-n:] *= np.linspace(1, 0, n)
    x = np.clip(np.round(x * 32767), -32768, 32767).astype("<i2")
    x = np.pad(x, (0, -len(x) % 588))
    print("track", i + 2, code, "%.1f s" % (len(x) / HZ), "peak", np.abs(x).max(), "rms", int(x.std()))
    np.stack([x, x], 1).tofile(f"{OUT}/TRACK{i + 2:02d}.RAW")
