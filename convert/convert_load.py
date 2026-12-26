#!/usr/bin/env python3
"""What is shown while the disc is read: the portrait of a car with its name, and the small cars that drive along the bottom.

usage: convert_load.py GENDIR        (after convert_idle.py)
Writes LOAD0.BIN to LOAD7.BIN, big endian: 256 colours, 320 x 224 pixels, eight pictures {u32 pixels, u32 colours, u16 w, u16 h}
counted from behind them, and what they point to (16 colours each, two pixels a byte).
"""
import struct, sys
import numpy as np
from PIL import Image

GEN = sys.argv[1]; NAMES = ["MAD POWER", "SPEED BUSTER", "EASY HANDLING", "SMOOTH OPERATOR", "BAD BOY", "ROAD MONSTER", "QUICK REACTOR", "WILD CHASER"]
CAR, LARGE = 13, 75                                     # pictures in IDLE.BIN: three views of each car, large A to Z
idle = open(f"{GEN}/IDLE.BIN", "rb").read(); infos, body, *_ = struct.unpack(">5I", idle[:20])
split = lambda c: np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], -1).astype(int)


def picture(n):
    """Pixels, colours, and the bytes of both"""
    at, lut, w, h = struct.unpack_from(">IIHH", idle, infos + 12 * n); own = idle[body + lut:][:32], idle[body + at:][:w * h // 2]
    b = np.frombuffer(own[1], np.uint8).reshape(h, w // 2); return np.stack([b >> 4, b & 15], -1).reshape(h, w), np.frombuffer(own[0], ">u2").astype(int) & 0x7FFF, own


tex, cars = bytearray(), b""
for k in range(8):
    v, _, (lut, pixels) = picture(CAR + 3 * k); at = len(tex); tex += lut + pixels; tex += b"\0" * (-len(tex) % 32)
    cars += struct.pack(">IIHH", at + 32, at, v.shape[1], v.shape[0])
for k, name in enumerate(NAMES):
    f = open(f"{GEN}/PORT{k}.BIN", "rb").read(); pal = np.frombuffer(f[:512], ">u2").astype(int); im = pal[np.frombuffer(f[512:], np.uint8).reshape(224, 320)].copy()
    for i, c in enumerate(name):                        # as at the end of still_name() in main.c
        if c == " ": continue
        v, p, _ = picture(LARGE + ord(c) - 65); h, w = v.shape; w8, h8 = w * 5 // 8, h * 5 // 8
        v = np.array(Image.fromarray(v.astype(np.uint8)).resize((w8, h8), Image.Resampling.NEAREST)); x, y = 32 + 18 * i - w8 // 2, 20 - h8 // 2
        v = v[:, max(0, -x):max(0, 320 - x)]; x = max(x, 0); a = im[y:y + h8, x:x + v.shape[1]]; a[v > 0] = p[v[v > 0]]
    used, n = np.unique(im, return_counts=True)
    keep = np.sort(used[np.argsort(-n * (1 + split(used).std(-1)))[:255]]); near = ((split(used)[:, None] - split(keep)[None]) ** 2).sum(-1).argmin(1)
    out = np.array([0] + keep.tolist() + [0] * (255 - len(keep))).astype(">u2").tobytes() + (near[np.searchsorted(used, im)] + 1).astype(np.uint8).tobytes() + cars + bytes(tex)
    open(f"{GEN}/LOAD{k}.BIN", "wb").write(out); print("loading", k, "colours", len(used), "bytes", len(out))
