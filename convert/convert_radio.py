#!/usr/bin/env python3
"""Pack the eighteen songs of the Mega Radio Station, and its jingle. usage: convert_radio.py RECDIR OUTDIR [times]     (recordings: record/radio.sh)
SONG11.PCM to SONG28.PCM, SONG29.PCM is the jingle; the format is that of convert_songs.py. The songs go round after a while: each is
cut after so many rounds that it lasts more than two minutes, and there it starts again. The presenter's general remarks are mixed in at
chance places, as often as in the arcade (0x1926E, 0x1966C); those about the cars are not in the songs.
With "times" it reads the finished songs and writes remarks.bin, when the game may say those."""
import os, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
REC, OUT = sys.argv[1:3]
HZ = 44100
CODES = "E1 E2 E3 E4 E5 E6 E7 E8 E9 EA EC ED EF F0 F1 F2 F3 F4".split()

def read(name):                                     # the recording clips on loud notes: rebuild the tops at half level
    raw = f"{REC}/{name}.f32"
    if not os.path.exists(raw):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{REC}/{name}.wav", "-af",
                        "pan=mono|c0=0.5*c0,aformat=sample_fmts=dblp,adeclip=threshold=2", "-f", "f32le", part := f"{raw}.{os.getpid()}"], check=True); os.replace(part, raw)      # whole or not at all: others may be waiting for it
    return np.fromfile(raw, "<f4")

def start(name, x):
    t = next(float(p[1]) for p in map(str.split, open(f"{REC}/{name}.log")) if len(p) == 5 and p[3] == "idx")
    x = x[int(t * HZ):]; return x[max(0, np.nonzero(np.abs(x) > .004)[0][0] - 200):]

def remark(code):
    t = [(float(p[1]), p[2]) for p in map(str.split, open(f"{REC}/v4.log")) if len(p) == 5 and p[3] == "idx"]
    a, b = next((a, b) for (a, c), (b, _) in zip(t[::2], t[1::2]) if c == code)
    x = read("v4")[int(a * HZ):int(b * HZ)]; on = np.nonzero(np.abs(x) > .004)[0]; return x[on[0]:on[-1] + 1]

SCRIPTS = [["88", "8c", "8a"], ["8c", "8a"], ["88", "86"], ["88", "8a", "86"]]
def script(n, size, seed):
    """What is said into a song of N samples: (sample, code). One script in every eight seconds or so. The first words are the game's own,
    so the song has nine seconds before them. SIZE: samples of each remark."""
    r = np.random.default_rng(seed); t = 9; last = -1; out = []
    while True:
        t += 2 + r.exponential(7); k = int(r.integers(4)); k = (k + 1) % 4 if k == last else k; last = k
        for c in SCRIPTS[k]:
            i = int(t * HZ)
            if i + size[c] > n - HZ: return out
            out.append((i, c)); t += size[c] / HZ + .1

def talk(x, seed):
    say = script(len(x), {c: len(remark(c)) for c in ("86", "88", "8a", "8c")}, seed)
    for i, c in say: v = remark(c); x[i:i + len(v)] += v
    return len(say)

# The remarks about the player's car (0x19294: 0 A0 + car, 1 A8 + car, 2 83) cannot be in the song: the game says them, in the pauses the others leave.
LINES, CAR_SCRIPTS = (3.25, 4.03, 1.83), [(0, 1, 2), (1, 2), (0, 2), (0, 1), (1,), (0,)]     # the last two are for short pauses, the arcade has none so short
def pauses(n, size, seed):
    """Sixteen u16 for a song: time in 1/30 s << 2 | line"""
    r = np.random.default_rng(100 + seed); out = []; free = 9.5; last = -1
    for i, c in script(n, size, seed) + [(120 * HZ, "88")]:
        fit = [k for k in range(6) if free + .4 + sum(LINES[l] + .1 for l in CAR_SCRIPTS[k]) + .3 < i / HZ]
        if len(fit) > 2: fit = [k for k in fit if k < 4 and k != last] or fit
        if fit and free < 110:
            last = k = int(r.choice(fit)); room = i / HZ - free - .7 - sum(LINES[l] + .1 for l in CAR_SCRIPTS[k]); t = free + .4 + room / 2
            for l in CAR_SCRIPTS[k]: out.append(int(t * 30) << 2 | l); t += LINES[l] + .1
        free = i / HZ + size[c] / HZ
    return np.array((out[:15] + [0] * 16)[:16], ">u2")

def spectra(x, hop=441):                            # one line per 10 ms
    edge = np.unique(np.geomspace(3, 900, 41).astype(int)); n = (len(x) - 2048) // hop + 1; win = np.hanning(2048); at = np.arange(2048)
    e = np.concatenate([np.add.reduceat(np.abs(np.fft.rfft(x[np.arange(i, min(i + 2000, n))[:, None] * hop + at] * win)), edge, 1)[:, :-1] for i in range(0, n, 2000)])
    e = np.diff(np.log1p(e * 60), axis=0); return e - e.mean(0)

# How long a round of each song is and from where on it is one, in seconds, as round_of found them in the first recordings. A song that comes round
# after 35 seconds does so after 70 as well: knowing this, every recording gives the same length.
ROUNDS = {"E1": (63.230, 1), "E2": (34.365, 3), "E3": (35.563, 8), "E4": (59.069, 2), "E5": (110.142, 0), "E6": (62.219, 0), "E7": (93.864, 0), "E8": (234.806, 0), "E9": (51.113, 0),
          "EA": (109.050, 0), "EC": (227.736, 0), "ED": (173.881, 4), "EF": (94.246, 0), "F0": (116.609, 3), "F1": (115.871, 12), "F2": (63.161, 0), "F3": (31.556, 15), "F4": (29.161, 27)}

def round_of(x, about):
    """Length of a round in samples, to the sample, and how alike two rounds are. ABOUT: the length in seconds"""
    e = spectra(x); n = len(e); f = np.fft.rfft(e, 2 * n, axis=0); ac = np.fft.irfft((f * f.conj()).sum(1), 2 * n)[:n]
    c = np.concatenate([[0], np.cumsum((e ** 2).sum(1))]); k = np.arange(n); r = ac / np.sqrt(np.maximum(c[n - k] * (c[n] - c[k]), 1))
    near = round(about * 98), round(about * 102); best = near[0] + int(r[slice(*near)].argmax())
    i = int(120 * HZ); w = 2 * HZ; a = x[i:i + w]; lo = best * 441 - 1500; b = x[i + lo:i + lo + w + 3000]     # to the sample
    m = 1 << 18; q = np.fft.irfft(np.fft.rfft(b, m) * np.fft.rfft(a, m).conj(), m)[:3001]; L = lo + int(q.argmax())
    same = [float((e[j:j + 200] * e[j + best:j + best + 200]).sum() / np.sqrt((e[j:j + 200] ** 2).sum() * (e[j + best:j + best + 200] ** 2).sum() + 1)) for j in range(0, n - best - 200, 100)]
    return L, float(np.median(same))

def song(arg):
    i, name = arg; x = start("M" + name, read("M" + name))
    if name == "EE": out = x; note = "jingle"
    else:
        secs, begin = ROUNDS[name]; L, ok = round_of(x, secs); at = begin * HZ if begin > 2 else 0
        n = at + L * max(1, -(-(130 * HZ - at) // L)); n = min(n, len(x)); out = x[:n].copy()
        note = "%d remarks, " % talk(out, i) + "round %.3f s from %d s on, alike %.2f" % (L / HZ, begin, ok)
    out *= min(.17 / out.std(), 1.1 / np.percentile(np.abs(out), 99.99)); k = int(.03 * HZ); out[-k:] *= np.linspace(1, 0, k)
    n = -(-len(out) // 1984) * 1984; out = np.interp(np.arange(n) * (len(out) / n), np.arange(len(out)), out)       # whole sectors, or it would stumble there
    s = np.clip(np.round(out * 32767), -32768, 32767).astype(np.int32)
    b = s.reshape(-1, 31, 64)
    peak = np.abs(b).max(2); shift = np.zeros_like(peak)
    for q in range(1, 9): shift[peak > (127 << q - 1)] = q
    y = np.clip((b + (1 << shift >> 1)[..., None]) >> shift[..., None], -128, 127)
    head = np.zeros((len(b), 64), "u1"); head[:, :31] = shift
    np.concatenate([head, y.astype("i1").view("u1").reshape(len(b), -1)], 1).tofile(f"{OUT}/SONG{i:02d}.PCM")
    return f"song {i} {name}: {len(s) / HZ:.1f} s, {note}, peak {np.abs(s).max()}"

if __name__ == "__main__":
    size = {"86": 33723, "88": 114520, "8a": 82290, "8c": 89000}
    table = [pauses(os.path.getsize(f"{OUT}/SONG{11 + i}.PCM") // 2048 * 1984, size, 11 + i) for i in range(18)] if sys.argv[3:] == ["times"] else None
    if table: np.array(table, ">u2").tofile(f"{OUT}/remarks.bin"); print("remarks about the cars", [int((t > 0).sum()) for t in table]); sys.exit()
    todo = [(11 + i, c) for i, c in enumerate(CODES + ["EE"])]
    if len(sys.argv) > 3: todo = [t for t in todo if t[1] in sys.argv[3:]]
    with ProcessPoolExecutor(3) as ex:
        for r in ex.map(song, todo): print(r, flush=True)
