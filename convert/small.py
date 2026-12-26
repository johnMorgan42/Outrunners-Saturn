#!/usr/bin/env python3
"""The small Virtua Formula. usage: small.py "Virtua Racing Deluxe.bin" GENDIR [PREVIEW.png]     (after convert_idle.py, convert_lap.py and portrait.py)
IDLE.BIN: three pictures of it, 101 to 103, are added behind the others, and the first records follow them; nothing else is counted anew.
    Its letters are the blue car's: the table for car 8 is the one of car 2.
LOAD8.BIN: like LOAD0.BIN, with its portrait and name. All nine LOAD files then have nine small cars.
lap.bin: its 16 colours and 40 x 12 pixels go behind the eight others, before the numbers 1 and 2."""
import struct, sys
import numpy as np
from PIL import Image
import formula as F
from portrait import pack

GEN = sys.argv[2]; car = F.Car(open(sys.argv[1], "rb").read())
rgb = lambda v: np.stack([v & 31, v >> 5 & 31, v >> 10 & 31], -1)


def view(yaw, wide, tilt=6):
    """From in front, the nose to the left"""
    v = F.draw(car.points, car.faces, F.about(1, yaw), tilt=tilt, focus=wide, fine=8, ground=0, size=(160, 80)); return F.cut(v, (80, 40))[0]


def reduce(v, colours):
    """Numbers from 1 and 15-bit colours"""
    solid = v >= 0; c = v[solid]; u = np.unique(c); p = np.zeros(v.shape, np.uint8)
    if len(u) <= colours: p[solid] = np.searchsorted(u, c) + 1; return p, u.tolist() + [0] * (colours - len(u))
    q = Image.fromarray((rgb(c)[None] * 8).astype("u1")).quantize(colours, Image.Quantize.MEDIANCUT, kmeans=4, dither=Image.Dither.NONE); pal = (np.array((q.getpalette() + [0] * 48)[:3 * colours]).reshape(-1, 3) + 4) // 8
    p[solid] = np.array(q)[0] + 1; return p, (np.minimum(pal, 31) @ (1, 32, 1024)).tolist()


four = lambda p: (p[:, ::2] << 4 | p[:, 1::2]).astype("u1").tobytes()
words = lambda t: np.array(t).astype(">u2").tobytes()

# IDLE.BIN
b = open(f"{GEN}/IDLE.BIN", "rb").read(); a, t, n, tables, first = struct.unpack(">5I", b[:20]); infos, tex = bytearray(b[a:t][:101 * 12]), bytearray(b[t:t + n]); shown = []
if len(b) - first != 40: raise SystemExit("IDLE.BIN is not as expected")
for yaw, wide in ((88, 255), (62, 268), (33, 280)):
    v = view(yaw, wide); p, c = reduce(v, 15); tex += b"\0" * (-len(tex) % 32); infos += struct.pack(">IIHH", len(tex) + 32, len(tex), p.shape[1], p.shape[0]); tex += words([0] + [0x8000 | i for i in c]) + four(p); shown.append(v)
tex += b"\0" * (-len(tex) % 32)
at = 20 + len(infos); open(f"{GEN}/IDLE.BIN", "wb").write(struct.pack(">5I", 20, at, len(tex), tables, at + len(tex)) + infos + tex + b[first:]); print("idle", at + len(tex) + 40, "small cars", [v.shape[::-1] for v in shown])


def picture(k):
    p, c, w, h = struct.unpack_from(">IIHH", infos, 12 * k); m = np.frombuffer(bytes(tex[p:p + w * h // 2]), "u1").reshape(h, -1)
    return np.stack([m >> 4, m & 15], -1).reshape(h, w), np.frombuffer(bytes(tex[c:c + 32]), ">u2").astype(int) & 0x7FFF, bytes(tex[c:c + 32]), bytes(tex[p:p + w * h // 2])


# LOAD0.BIN to LOAD8.BIN
cars, body = b"", bytearray()
for k in [13 + 3 * i for i in range(8)] + [101]:
    m, _, c, p = picture(k); cars += struct.pack(">IIHH", len(body) + 32, len(body), m.shape[1], m.shape[0]); body += c + p; body += b"\0" * (-len(body) % 32)
b = open(f"{GEN}/PORT8.BIN", "rb").read(); im = np.frombuffer(b[:512], ">u2").astype(int)[np.frombuffer(b[512:], "u1").reshape(224, 320)]
for i, c in enumerate("VIRTUA FORMULA"):                    # as convert_load.py does
    if c == " ": continue
    m, p, *_ = picture(75 + ord(c) - 65); h, w = m.shape; w8, h8 = w * 5 // 8, h * 5 // 8; m = np.array(Image.fromarray(m).resize((w8, h8), 0)); x, y = 32 + 18 * i - w8 // 2, 20 - h8 // 2
    m = m[:, max(0, -x):max(0, 320 - x)]; x = max(x, 0); s = im[y:y + h8, x:x + m.shape[1]]; s[m > 0] = p[m[m > 0]]
for k in range(9):
    own = pack(im) if k == 8 else open(f"{GEN}/LOAD{k}.BIN", "rb").read()[:512 + 320 * 224]; open(f"{GEN}/LOAD{k}.BIN", "wb").write(own + cars + body)
print("loading", len(own + cars + body))

# lap.bin
b = open(f"{GEN}/lap.bin", "rb").read(); ONE = 32 + 240
v = view(88, 185)[:, :40]; v = np.pad(v, ((0, 0), (0, 40 - v.shape[1])), constant_values=-1); v = np.where(v == 0, -1, v); v = v[(v >= 0).any(1)][-12:]; v = np.pad(v, ((12 - len(v), 0), (0, 0)), constant_values=-1)
p, c = reduce(v, 13); open(f"{GEN}/lap.bin", "wb").write(b[:8 * ONE] + words([0] + [0x8000 | i for i in c] + [0x8000, 0xFFFF]) + four(p) + b[8 * ONE:]); print("lap", len(b) + ONE)

if len(sys.argv) > 3:
    sheet = np.full((60, 260, 3), 90, "u1"); x = 2
    for v in shown + [v]: s = sheet[2:2 + v.shape[0], x:x + v.shape[1]]; s[v >= 0] = rgb(v[v >= 0]) * 8; x += v.shape[1] + 4
    for i, k in enumerate((13, 14, 15)): m, c, *_ = picture(k); s = sheet[32:32 + m.shape[0], 2 + 60 * i:2 + 60 * i + m.shape[1]]; s[m > 0] = (rgb(c) * 8)[m[m > 0]]
    big = np.vstack([rgb(im) * 8, np.zeros((0, 320, 3), int)]).astype("u1"); Image.fromarray(big).resize((960, 672)).save(sys.argv[3].replace(".png", "b.png")); Image.fromarray(sheet).resize((1300, 300), 0).save(sys.argv[3])
