#!/usr/bin/env python3
"""The arcade's music outside a race, as tracks behind the eleven songs. usage: convert_tunes.py RECDIR OUTDIR
RECDIR: M0F.wav car selection, M0A.wav line-up at the start, M0B.wav map after a race, recorded with record/tunes.sh (each from second 15)"""
import os, sys, wave, numpy as np
for n, (code, secs, fade) in enumerate([("0F", 197.08, .02), ("0A", 4.2, .1), ("0B", 113.2, 3)]):
    hz = 44100; wav, middle = f"{sys.argv[1]}/M{code}.wav", f"{sys.argv[1]}/M{code}.middle.f32"
    if os.path.exists(middle): x = np.fromfile(middle, "<f4").astype(float) * 2          # from the web page: both sides in one, at half level
    else:
        with wave.open(wav) as w: assert w.getframerate() == hz; x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, w.getnchannels()).mean(1) / 32768
    x = x[15 * hz:][:int(secs * hz)]; y = x[:2 * hz] if code == "0A" else x
    x = x * min(.17 / y.std(), 1.1 / np.percentile(np.abs(y), 99.99))
    k = int(fade * hz); x[-k:] *= np.linspace(1, 0, k)
    x = np.clip(np.round(x * 32767), -32768, 32767).astype("<i2"); x = np.pad(x, (0, -len(x) % 588))
    np.stack([x, x], 1).tofile(f"{sys.argv[2]}/TRACK{13 + n}.RAW"); print("track", 13 + n, code, round(len(x) / hz, 1), "s, first sound at", round(int(np.argmax(np.abs(x) > 600)) / hz, 3))
