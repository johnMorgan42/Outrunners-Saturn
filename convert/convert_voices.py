#!/usr/bin/env python3
"""Pack the arcade's announcer and menu sounds. usage: convert_voices.py RECDIR OUTDIR [cars]     (recordings: record/voices.sh)
SAYM.BIN: the menus, SAYB.BIN: the welcome and the map, SAYR.BIN: the race, SAYL.BIN and SAYCn.BIN: the radio presenter, about the last stage and about car n.
With "cars" only the last ones are made.
A file is {count u32}, {place u32, samples u32, level u32} per line, then the lines: 8000 Hz, 4 bits a sample (IMA ADPCM, high half first)."""
import math, os, struct, subprocess, sys
import numpy as np
REC, OUT = sys.argv[1:3]
STEP = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767]

def find(code, takes=("w1", "w2", "w3", "w4", "v5", "v1", "v2", "v3", "v4", "v6")):               # the longest recording of it, as floats at half level
    for v in takes:
        if not os.path.exists(f"{REC}/{v}.log"): continue
        lines = [l.split() for l in open(f"{REC}/{v}.log")]
        t = [(float(p[1]), p[2]) for p in lines if len(p) == 5 and p[3] == "idx"]
        for (a, c), (b, _) in zip(t[::2], t[1::2]):
            if c != code: continue
            raw = f"{REC}/{v}.f32"                                  # the recording clips on loud notes: rebuild the tops
            if not os.path.exists(raw):
                subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{REC}/{v}.wav", "-af",
                                "pan=mono|c0=0.5*c0,aformat=sample_fmts=dblp,adeclip=threshold=2", "-f", "f32le", part := f"{raw}.{os.getpid()}"], check=True); os.replace(part, raw)      # whole or not at all: others may be waiting for it
            return np.memmap(raw, "<f4", "r")[int(a * 44100):int(b * 44100)].astype(float)

def pack(x):
    x = np.pad(x, (0, -len(x) % 44100)); m = len(x) * 80 // 441; X = np.fft.rfft(x)[:m // 2 + 1]; x = np.fft.irfft(X, m) * m / len(x)
    loud = np.nonzero(np.abs(x) > .004)[0]; x = x[max(0, loud[0] - 40):loud[-1] + 400]; x = x[:len(x) & ~7]
    peak = np.abs(x).max(); s = np.round(x / peak * 30000).astype(int).tolist()
    p = k = 0; out = []; e = 0
    for v in s:
        d = v - p; st = STEP[k]; c = 8 if d < 0 else 0; d = abs(d); q = st >> 3
        if d >= st: c |= 4; d -= st; q += st
        if d >= st >> 1: c |= 2; d -= st >> 1; q += st >> 1
        if d >= st >> 2: c |= 1; q += st >> 2
        p = max(-32768, min(32767, p - q if c & 8 else p + q)); e += (v - p) ** 2
        k = max(0, min(88, k + (-1, -1, -1, -1, 2, 4, 6, 8)[c & 7])); out.append(c)
    o = np.array(out, "u1"); return (o[::2] << 4 | o[1::2]).tobytes(), len(s), min(255, round(-20 * math.log10(min(1, peak * .8)) / .375)), 10 * math.log10(sum(v * v for v in s) / e)

def bank(name, codes, room):                       # the radio presenter is 3 dB louder, as the songs are
    head, data = struct.pack(">I", len(codes)), b""
    for c in codes:
        if c not in done: done[c] = pack(find(c))
        b, n, level, snr = done[c]; level -= 8 * (c[0] in "8a"); head += struct.pack(">III", 4 + 12 * len(codes) + len(data), n, level); data += b
    print(name, len(head + data), " ".join("%s:%.1fs/%ddB" % (c, done[c][1] / 8000, done[c][3]) for c in codes)); assert len(head + data) <= room
    open(f"{OUT}/{name}", "wb").write(head + data)
done = {}
if len(sys.argv) < 4:
    bank("SAYM.BIN", "4e 21 58 62 66 61 65 60 64 63 67".split(), 0x14000)      # the eight are said when a car is picked, in the order of the cars
    bank("SAYB.BIN", "b1 5e 5f".split(), 0xE000)
    bank("SAYR.BIN", "3d 90 91 40 41 43 8d 82".split(), 0x12000)     # the last is the radio presenter's greeting; SAYL.BIN takes its place in the last stage
    bank("SAYL.BIN", ["8b"], 0x6000)
for n in range(8): bank(f"SAYC{n}.BIN", ["%x" % (0xA0 + n), "%x" % (0xA8 + n)], 0x7800)       # they take the place of the greeting (82) too
bank("say83.bin", ["83"], 0x2000)
