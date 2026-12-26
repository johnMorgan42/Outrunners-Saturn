#!/usr/bin/env python3
"""Make SOUND.BIN and the music tracks from recordings of the arcade game (see record/).
usage: convert_sound.py RECDIR OUTDIR [effects]        (effects: leave the music as it is)
SOUND.BIN is loaded to sound memory as it is: {start u32, length u16, loop u16, pitch u16, level u8, 8 bit u8} per
sound, then the samples. ENG0.BIN to ENG7.BIN replace sounds 0 and 1 by the engine of each car. Lengths are in samples; loop 0xFFFF = play once; pitch is the sound chip's octave and step."""
import math, os, struct, subprocess, sys, wave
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

def resample(x, to):
    n = len(x); m = int(n * to / HZ)
    X = np.fft.rfft(x)[:m // 2 + 1]
    return np.fft.irfft(X, m) * m / n

def pitch(hz):
    o = math.floor(math.log2(hz / HZ) + 1e-9)
    return (o & 15) << 11 | min(1023, round((hz / HZ / 2 ** o - 1) * 1024))

def loop(x, lo, hi, fade):
    """Cut the piece that repeats best and blend its end into the sound before its start."""
    w = int(.12 * HZ); a = x[fade:fade + w]; best = max(range(int(lo * HZ), int(hi * HZ)), key=lambda k:
        float((a * x[fade + k:fade + k + w]).sum() / np.sqrt((x[fade + k:fade + k + w] ** 2).sum() + 1e-9)))
    y = x[fade:fade + best].copy(); r = np.linspace(0, 1, fade)
    y[-fade:] = y[-fade:] * (1 - r) + x[:fade] * r
    return y

head, data = [], b""
COUNT = 38
def add(x, rate, loops, eight, gain):
    global data
    x = resample(x, rate) if rate != HZ else x
    peak = np.abs(x).max(); level = min(255, round(-20 * math.log10(min(1, peak * gain)) / .375))
    x = x / peak
    if len(data) & 1: data += b"\0"
    head.append(struct.pack(">IHHHBB", COUNT * 12 + len(data), len(x), 0 if loops else 0xFFFF, pitch(rate), level, eight))
    v = np.round(x * 127).astype("i1") if eight else np.round(x * 32000).astype(">i2")
    if eight and not loops: v[np.flatnonzero(np.abs(v.astype(int)) > 1)[-1] + 1:] = 0       # nothing but rounding is left there: a faint high note
    data += v.tobytes()

cut = lambda x, t, a, b: x[int((t + a) * HZ):int((t + b) * HZ)].astype(float)
ENGINE = [0, 2, 5, 4, 3, 3, 6, 1]                                           # of each car, from the arcade's table at 0x12026
engines = []
for k in range(7):                                                          # 0, 1: engine, slow and fast
    head, data = [], b""
    e, te = read(f"eng{k}"), times(f"eng{k}")
    for rev in ("50", "B0"): add(loop(cut(e, te[f"10={rev},12=20"], .5, 1.6), .35, .6, 2205), 22050, 1, 0, 1)
    engines.append((head, data))
ROOM = max(len(d) for h, d in engines) + 3 & ~3
head, data = list(engines[0][0]), engines[0][1].ljust(ROOM, b"\0")
for car, k in enumerate(ENGINE):                                            # both heads, then the samples, for the same places
    open(f"{OUT}/ENG{car}.BIN", "wb").write(b"".join(engines[k][0]) + engines[k][1].ljust(ROOM, b"\0"))
e, te = read("eng"), times("eng")
for k in ("10=0,18=1", "18=3", "18=2"):                                     # 2-4: braking, sliding, off the road
    if k == "18=3" or k == "18=2": add(loop(cut(e, te[k], .8, 2.2), .5, .9, 4410), 22050, 1, 1, .7)
    # the brakes' note wavers, and comes round after 2 seconds: a shorter piece is one shrill, steady tone
    else: add(loop(cut(e, te[k], .8, 3.6), 1.9, 2.2, 4410), 8000, 1, 1, .7)
SHOTS = [("fx", "3e", .8), ("fx", "24", 2.8), ("fx", "53", 1.3), ("fx", "3f", 3.2), ("fx", "31", .55), ("fx", "32", .5),
         ("fx", "33", 1), ("fx", "26", 2), ("fx", "34", 2.05), ("fx", "27", 2.4), ("fx2", "52", 1.5), ("fx2", "35", 1.5),
         ("fx2", "36", .9), ("fx2", "37", 1.5), ("fx2", "39", 1.05), ("fx2", "2c", .9), ("fx2", "2d", 1.65)]
FINISH = [("fx3", "44", .52), ("fx3", "3c", .9), ("fx3", "45", .65), ("fx3", "2e", 1.6), ("fx3", "59", .28), ("fx3", "5a", 1.6), ("fx3", "48", .8), ("fx4", "51", 2), ("fx4", "23", 2.3)]
RATE = {"3e": 11025, "3f": 8000, "31": 11025, "32": 8000, "26": 8000, "34": 8000, "52": 8000, "2c": 11025,      # those with no high notes
        "44": 11025, "3c": 11025, "45": 11025, "2e": 8000, "5a": 8000, "48": 11025, "51": 5512, "23": 4000,
        "53": 11025, "31": 11025, "33": 11025, "36": 11025, "37": 11025, "39": 11025, "34": 8000, "27": 12000}
def shot(rec, code, secs):
    lead = .6 if code == "24" else .015
    x = cut(read(rec), times(rec)[code], lead, lead + secs)
    n = int(.08 * HZ) if code != "24" else HZ // 2
    if code in ("24", "27", "2e", "5a"): n = HZ // 2
    x[-n:] *= np.linspace(1, 0, n)
    add(x, RATE.get(code, 15000), 0, 1, .8)
for s in SHOTS: shot(*s)
for k in range(7):                                                          # 22-28: the engines of the computer's cars, high revs, small
    e, te = read(f"eng{k}"), times(f"eng{k}")
    add(loop(cut(e, te["10=B0,12=20"], .5, 1.6), .25, .42, 2205), 11025, 1, 1, .8)
for s in FINISH: shot(*s)                                                   # 29-35: in the scenes at the finish. 36, 37: jungle, elephants
assert len(head) == COUNT
blob = b"".join(head) + data
print("sounds", len(head), "bytes", len(blob)); assert len(blob) <= 0x76800        # the announcer and the songs play from what is behind it
open(f"{OUT}/SOUND.BIN", "wb").write(blob)

if len(sys.argv) > 3: sys.exit()

# music: the arcade's eleven songs, in the order of its own list; (code, seconds, fade). Two come round exactly and need no fade.
SONGS = [("01", 204, 4), ("02", 215, 4), ("03", 200, 4), ("04", 214.3, 4), ("05", 207, 4), ("06", 159.1, .03), ("07", 176, 3),
         ("08", 200, 4), ("0E", 200, 4), ("12", 176.5, 4), ("0D", 145.4, .03)]
for i, (code, secs, fade) in enumerate(SONGS):
    x = read("M" + code); t = times("M" + code)[code.lower()]
    x = cut(x, t, 0, secs)
    x *= min(.17 / x.std(), 1.1 / np.percentile(np.abs(x), 99.99))              # all about as loud
    n = int(fade * HZ); x[-n:] *= np.linspace(1, 0, n)
    x = np.clip(np.round(x * 32767), -32768, 32767).astype("<i2")
    x = np.pad(x, (0, -len(x) % 588))
    print("track", i + 2, code, "%.1f s" % (len(x) / HZ), "peak", np.abs(x).max(), "rms", int(x.std()))
    np.stack([x, x], 1).tofile(f"{OUT}/TRACK{i + 2:02d}.RAW")
