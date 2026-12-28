#!/usr/bin/env python3
"""Pack the songs of the Mega Drive version that the port did not have. usage: convert_mega.py RECDIR OUTDIR [NUMBER...]     (recordings: record/record_mega.py; only these numbers of the sound test)
SONG30.PCM to SONG37.PCM, SONG38.PCM is the thirteen seconds of BEGINNER START; the format is that of convert_songs.py.
Each song is cut after so many rounds that it lasts more than two minutes, and there it starts again."""
import sys, wave
from concurrent.futures import ProcessPoolExecutor
import numpy as np
HZ = 44100
# number in the sound test, name in the port, seconds until it starts again as round_of found them in the USA version's recordings (0: it ends by itself).
# Knowing this, every recording gives the same length: MEGA DRIVER sounds as much alike after 166.8 s. By the game's sound driver, MEGA DRIVER has 13.9 s
# before its round and then rounds of 27.8 s, STAFF ROLL 14.9 s and rounds of 99.3 s, so 152.9 and 213.5 s are where a round ends.
SONGS = [(10, "MEGA DRIVER", 152.93), (34, "TRAVEL SEAWARD", 154.18), (31, "DREAM FLYING", 33.71), (33, "MEGA DRIVE TITLE", 79.25), (35, "MEGA DRIVE CAR SELECT", 136.71),
         (37, "MEGA DRIVE MODE SELECT", 47.43), (39, "MEGA DRIVE FINISH", 273.42), (40, "MEGA DRIVE STAFF ROLL", 213.49), (38, "BEGINNER START", 0)]

def spectra(x, hop=441):                            # one line per 10 ms
    edge = np.unique(np.geomspace(3, 900, 41).astype(int)); n = (len(x) - 2048) // hop + 1; win = np.hanning(2048); at = np.arange(2048)
    e = np.concatenate([np.add.reduceat(np.abs(np.fft.rfft(x[np.arange(i, min(i + 2000, n))[:, None] * hop + at] * win)), edge, 1)[:, :-1] for i in range(0, n, 2000)])
    e = np.diff(np.log1p(e * 60), axis=0); return e - e.mean(0)

def round_of(x, about):
    """Length of a round of about so many seconds in samples, to about a millisecond, and how alike two rounds are."""
    e = spectra(x); n = len(e); f = np.fft.rfft(e, 2 * n, axis=0); ac = np.fft.irfft((f * f.conj()).sum(1), 2 * n)[:n]
    c = np.concatenate([[0], np.cumsum((e ** 2).sum(1))]); k = np.arange(n); r = ac / np.sqrt(np.maximum(c[n - k] * (c[n] - c[k]), 1))
    near = round(about * 100); r[:near - 3] = 0; r[near + 4:] = 0; best = int(r.argmax()) * 441; found = []
    for at in range(10 * HZ, len(x) - best - 8 * HZ, 10 * HZ):          # both rounds in steps of 1 ms
        a, b = spectra(x[at:at + 4 * HZ], 44), spectra(x[at + best - 1100:at + best - 1100 + 4 * HZ + 2200], 44)
        q = [(a * b[j:j + len(a)]).sum() for j in range(len(b) - len(a) + 1)]; found.append(int(np.argmax(q)) * 44 - 1100)
    return best + int(np.median(found)), float(r.max()), [int(v / 44.1) for v in found]

def song(arg):
    i, (code, name, about) = arg; w = wave.open(f"{sys.argv[1]}/{code:02d}.wav"); assert w.getframerate() == HZ
    x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).mean(1) / 32768; x -= x.mean()
    on = np.nonzero(np.abs(x) > .004)[0]; x = x[max(0, on[0] - 200):on[-1] + 1]
    if not about: out = x; note = "plays once"
    else:
        L, ok, spread = round_of(x.astype("f4"), about); n = L * -(-120 * HZ // L); assert n <= len(x), (name, L / HZ)
        out = x[:n].copy(); note = "round %.3f s, %d of them, alike %.2f, ms %s" % (L / HZ, n // L, ok, spread)
    out *= min(.17 / out.std(), 1.1 / np.percentile(np.abs(out), 99.99)); k = int(.03 * HZ); out[-k:] *= np.linspace(1, 0, k)
    n = -(-len(out) // 1984) * 1984; out = np.interp(np.arange(n) * (len(out) / n), np.arange(len(out)), out)       # whole sectors, or it would stumble there
    s = np.clip(np.round(out * 32767), -32768, 32767).astype(np.int32); b = s.reshape(-1, 31, 64)
    peak = np.abs(b).max(2); shift = np.zeros_like(peak)
    for q in range(1, 9): shift[peak > (127 << q - 1)] = q
    y = np.clip((b + (1 << shift >> 1)[..., None]) >> shift[..., None], -128, 127)
    head = np.zeros((len(b), 64), "u1"); head[:, :31] = shift
    np.concatenate([head, y.astype("i1").view("u1").reshape(len(b), -1)], 1).tofile(f"{sys.argv[2]}/SONG{i:02d}.PCM")
    return f"song {i} {name}: {len(s) / HZ:.1f} s, level {s.std():.0f}, {note}"

if __name__ == "__main__":
    todo = [s for s in enumerate(SONGS, 30) if not sys.argv[3:] or str(s[1][0]) in sys.argv[3:]]
    with ProcessPoolExecutor(3) as ex:
        for r in ex.map(song, todo): print(r, flush=True)
