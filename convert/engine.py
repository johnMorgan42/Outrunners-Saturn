#!/usr/bin/env python3
"""The engine of Virtua Formula, ENG8.BIN: two sound heads and their samples, like ENG0.BIN to ENG7.BIN (convert_sound.py).

usage: engine.py GENDIR [TRY.wav]
engine.wav: the Formula car of Virtua Racing Deluxe on the grid, from idling to full revs (its note is then 386 Hz) and held there.
The game plays sound 0 at (note / 142.75 Hz) and sound 1 at (note / 227.25 Hz) of its speed and fades between them; note goes from 73 to
312 Hz. The two loops here are cut so that both agree at every point of the rev counter and 312 Hz comes out as the full 386."""
import struct, sys, wave, math
import numpy as np
HZ, RATE, TOP, LEVEL = 44100, 22050, 386.2, 34       # level: about as loud as the yellow car
FULL = 312.25


# The two notes, taken apart: how loud each overtone was in the 32X game, and its phase
LOW = [(525.224, -1.362019), (436.726, -1.451394), (91.42, -2.216277), (89.49, 1.792125), (156.626, 0.577326), (63.491, -1.439438),
         (102.613, -1.730344), (21.192, 0.450667), (20.549, 2.674415), (22.48, -2.394183), (15.361, -2.466735), (23.9, 1.46404),
         (14.443, 2.023025), (33.949, -1.772509), (22.301, 0.893122), (42.041, 1.985004), (12.889, -0.701989), (40.385, -1.003297),
         (12.381, -2.099176), (23.371, 1.924023), (16.848, 1.860198), (35.095, -1.642883), (17.149, -1.220433)]           # heard at 161.1 Hz
HIGH = [(208.039, -1.388108), (583.649, 0.919357), (775.026, -2.587726), (380.788, 3.092937), (481.426, 1.864724), (225.174, -1.737697),
         (293.154, -0.078481), (124.89, -0.676939), (146.631, -1.779389), (129.823, 0.547636), (94.318, 2.057877), (136.405, 1.58447),
         (19.239, -1.805478), (87.816, 3.075902), (72.79, 3.127886), (87.07, -2.558263), (59.606, 0.832023), (56.198, -1.390718),
         (70.409, -0.98186), (58.212, -0.741115), (29.519, -3.114726), (17.847, 0.525241), (36.874, 1.24611)]           # heard at 386.27 Hz


def loop(overtones, sounds):
    """The note that is heard there, held. sounds: how high it is to be, in Hz"""
    a = [r * np.exp(1j * p) for r, p in overtones]; rng = np.random.default_rng(8); beats = round(sounds * .5); n = round(beats / sounds * RATE)
    t = np.arange(n) / n; wander = sum(np.sin(2 * np.pi * (k * t + rng.random())) / k for k in (3, 5, 7, 11)) * .035; phase = beats * t + wander; y = np.zeros(n)
    for h, c in enumerate(a, 1):
        if h * sounds * 1.05 > RATE / 2: break
        y += abs(c) * np.cos(2 * np.pi * h * phase + np.angle(c)) * (1 + .12 * np.sin(2 * np.pi * (rng.integers(4, 14) * t + rng.random())))
    half = 2 * np.pi * phase * .5 if beats % 2 == 0 else 2 * np.pi * phase
    y *= 1 + .22 * np.cos(half); noise = np.fft.irfft(np.fft.rfft(rng.normal(size=n)) * np.exp(-((np.fft.rfftfreq(n, 1 / RATE) - 1100) / 900) ** 2), n)
    y += noise / noise.std() * y.std() * .13 * (1 + np.cos(2 * np.pi * phase)) ; print("engine note at", round(sounds), "bytes", 2 * n); return y


heads, data = [], b""
for y in (loop(LOW, 142.75 * TOP / FULL), loop(HIGH, 227.25 * TOP / FULL)):
    y = y / np.abs(y).max(); heads.append(struct.pack(">IHHHBB", 38 * 12 + len(data), len(y), 0, 15 << 11, LEVEL, 0)); data += np.round(y * 32000).astype(">i2").tobytes()
old = open(f"{sys.argv[1]}/ENG0.BIN", "rb").read(); print("heads of the yellow car", [struct.unpack(">IHHHBB", old[i:i + 12]) for i in (0, 12)], "these", [struct.unpack(">IHHHBB", h) for h in heads])
ROOM = len(old)                                             # not a byte more: the tyres' sound follows it in the sound memory
assert len(data) <= ROOM - 24; open(f"{sys.argv[1]}/ENG8.BIN", "wb").write((b"".join(heads) + data).ljust(ROOM, b"\0"))

if len(sys.argv) > 2:                                       # as sound_step() plays them, from idling to full revs and back
    revs = [586, 762, 1056, 1238, 1446, 1696, 1974, 2256, 2498]; out = []
    for name in ("ENG0", "ENG8"):
        b = open(f"{sys.argv[1]}/{name}.BIN", "rb").read(); at = [0., 0.]; s = [np.frombuffer(b[24 + struct.unpack(">I", b[12 * i:12 * i + 4])[0] - 456:], ">i2")[:struct.unpack(">H", b[12 * i + 4:12 * i + 6])[0]].astype(float) for i in (0, 1)]
        lv = [b[12 * i + 10] * .375 for i in (0, 1)]
        for k in range(8 * 60):
            r = 8 + int(240 * (.5 - .5 * math.cos(k / 480 * 2 * math.pi))); hz = np.interp(r, range(0, 257, 32), revs); mix = 0 if r < 80 else 96 if r > 176 else r - 80; idle = (80 - r) / 6 if r < 80 else 0
            vol = (None if mix == 96 else idle + mix / 8 if mix < 48 else 6 + mix - 48, None if mix == 0 else (96 - mix) / 8 if mix > 48 else 6 + 48 - mix); f = np.zeros(735)
            for i in (0, 1):
                step = hz / (1142, 1818)[i] * .5; p = at[i] + step * np.arange(735); at[i] = (p[-1] + step) % len(s[i])
                if vol[i] is not None: f += np.interp(p % len(s[i]), np.arange(len(s[i]) + 1), np.r_[s[i], s[i][0]]) * 10 ** (-(vol[i] * .375 + lv[i]) / 20)
            out.append(f)
    y = np.concatenate(out) * .5; w = wave.open(sys.argv[2], "wb"); w.setparams((1, 2, HZ, 0, "NONE", "")); w.writeframes(np.clip(y, -32000, 32000).astype("<i2").tobytes())
    print("loudness", *(int(y[i:i + 44100].std()) for i in range(0, len(y) - 1000, 44100)))
