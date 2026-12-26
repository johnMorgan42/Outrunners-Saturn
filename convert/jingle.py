#!/usr/bin/env python3
"""Adds the jingle of the Mega Drive game's code to SAYB.BIN (convert_voices.py), as line 3, behind the three of the menus and the map.
usage: jingle.py jingle.wav GENDIR"""
import math, os, struct, sys, wave
import numpy as np
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "convert_voices.py")).read(); space = {"np": np, "math": math}
exec(src[src.index("STEP = ["):src.index("def find")] + src[src.index("def pack"):src.index("def bank")], space)      # its table and its packer, without the recordings
w = wave.open(sys.argv[1]); x = np.frombuffer(w.readframes(-1), "<i2").reshape(-1, w.getnchannels()).mean(1) / 65536
S = np.abs(np.fft.rfft(x)) ** 2; print("of its energy below 4000 Hz: %.3f" % (S[:int(4000 * len(x) / 44100)].sum() / S.sum()))
data, n, level, snr = space["pack"](x); level = 8
b = open(f"{sys.argv[2]}/SAYB.BIN", "rb").read(); count, = struct.unpack(">I", b[:4])
if count != 3: raise SystemExit("SAYB.BIN has %d lines, not 3" % count)
rows = [struct.unpack_from(">III", b, 4 + 12 * i) for i in range(3)]; body = b[40:]; body += b"\0" * (-len(body) % 4)
head = struct.pack(">I", 4) + b"".join(struct.pack(">III", a + 12, m, l) for a, m, l in rows) + struct.pack(">III", 52 + len(body), n, level)
open(f"{sys.argv[2]}/SAYB.BIN", "wb").write(head + body + data); print("SAYB", len(head + body + data), "jingle", n / 8000, "s", round(snr), "dB, levels", [r[2] for r in rows], level)
