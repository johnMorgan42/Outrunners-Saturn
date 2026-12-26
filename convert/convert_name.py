#!/usr/bin/env python3
"""The arcade's name entry: a certificate by a road at sunset, the crew beside their car, letters that circle round and cars driving past.

usage: convert_name.py ROM.zip TOOLSDIR OUTDIR REFDIR [PREVIEW.png]
REFDIR/menu/name.npz is a recording of it (capture/nam.lua): map pages 1 and 2, the palettes every 20 fields, the pictures of each car's crew, the
passing cars and their way. Writes NAME.BIN, big endian: u32 where each part starts, then the parts:
    0 pictures {u32 pixels, u32 colours, u16 w, u16 h}, 1 pixels and colours, 2 their bytes (a number, not a place),
    3 where the letters' four colour tables lie (a number): front, chosen, behind,
    4 the circle: 128 x s16 {x, y, width and height of a letter 16 wide}, a letter takes 4 steps, 0 is the front,
    5 crews: 9 x 3 x s16 {picture, x, y, 0}, the car first, to be drawn from the car on; the ninth is there only with REFDIR/menu/name8.npz
    6 the way of a passing car: s16 count, then {x, y, scale / 4096} for the right lane and the left lane, a step each 2 fields
    7 cars: s16 count, then {field, picture, lane}
    8 palettes: s16 count, s16 first of the colours that change, then count x 256 colours
    9 the first palette once more, then the picture, 320 x 224 pixels
Pictures: 0-31 the letters A to Z ! ? . > < ED, 32-94 small letters from ! to _, 95-104 course names (goals 21 to 30), 105-131 crews, then the passing cars."""
import glob, struct, sys
import numpy as np
from PIL import Image
VIEW = sys.argv.pop() if len(sys.argv) > 5 else None
REF = sys.argv.pop()
from convert_car import rom, reduce15, OUT
from extract_orunners import load, tile_pixels
z = np.load(f"{REF}/menu/name.npz"); px = tile_pixels(load(sys.argv[1])[1])
pals = z["pals"].astype(int) & 0x7FFF
split = lambda u: np.stack([u & 31, u >> 5 & 31, u >> 10 & 31], -1)
PAL = (split(pals[3][:0x1000]) * 255 // 31).astype(np.uint8)
FULL = 0x2D000                                              # room for the pictures


def part(cmd, n, word):
    im = np.array(rom.part(cmd & 0x2300, n, word, PAL)); c = (im[..., :3].astype(int) * 31 + 127) // 255
    return np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, -2, c[..., 0] | c[..., 1] << 5 | c[..., 2] << 10))


def small(v, w, h): return np.array(Image.fromarray(v.astype(np.int32)).resize((w, h), Image.Resampling.NEAREST))


# the background: the certificate over the road
def page(w):
    w = w.reshape(16, 32).astype(int); t = px[8192 * 3 + (w & 0x1FFF)]
    t = np.where((w >> 14 & 1)[..., None, None] == 1, t[..., ::-1], t); t = np.where((w >> 15 & 1)[..., None, None] == 1, t[..., ::-1, :], t)
    return (t | ((w >> 4 & 0x1FF) >> 1 << 4)[..., None, None]).swapaxes(1, 2).reshape(256, 512)[:224, :320]
road, paper = page(z["road"]), page(z["paper"]); im = np.where((paper & 15 > 0) & (np.arange(224)[:, None] >= 8), paper, road) + 0x1000
used = np.unique(im); way = pals[2:, used]                                      # each colour through the evening
ways, which = np.unique(way.T, axis=0, return_inverse=True); which = which.reshape(-1); print("colours", len(ways), "of", len(used))
if len(ways) > 255:                                                            # the rarest give way to their nearest neighbours
    n = np.bincount(which, np.bincount(np.searchsorted(used, im).ravel(), minlength=len(used)), len(ways)); keep = np.sort(np.argsort(-n)[:255])
    d = (np.abs(split(ways)[:, None] - split(ways[keep])[None]) ** 2).sum((-1, -2)); near = d.argmin(1); which = near[which]; ways = ways[keep]
still = (ways == ways[:, :1]).all(1); order = np.argsort(~still, kind="stable"); place = np.argsort(order); ways = ways[order]; first = 1 + int(still.sum())
back = (place[which][np.searchsorted(used, im)] + 1).astype(np.uint8)
table = np.zeros((ways.shape[1], 256), int); table[:, 1:len(ways) + 1] = ways.T
last = len(table)
while last > 1 and (table[last - 1] == table[last - 2]).all(): last -= 1
table = table[:last]; print("palettes", last, "changing from", first)

tex, infos = bytearray(), []
def store(p, t):
    p = np.pad(p, ((0, 0), (0, -p.shape[1] % 8))); tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex)
    if t is not None: tex.extend(np.array(t).astype(">u2").tobytes())
    infos.append(struct.pack(">IIHH", len(tex), la, p.shape[1], p.shape[0])); tex.extend((p[:, ::2].astype(np.uint8) << 4 | p[:, 1::2].astype(np.uint8)).tobytes())
def picture(v): v = np.pad(v, ((0, 0), (0, -v.shape[1] % 8)), constant_values=-1); store(*reduce15(v))


LETTERS = list(range(9185, 9211)) + [9169, 9184, 9173, 9213, 9211, 9212]        # A to Z ! ? . > < ED
def tinted(glyphs, words):
    """One picture for each, and a colour table for each word"""
    every = [np.stack([part(0, n, w) for w in words], -1) for n in glyphs]
    keys = sorted({tuple(c) for v in every for c in v.reshape(-1, len(words)).tolist()} - {(-1,) * len(words)}); assert len(keys) <= 15, len(keys)
    number = {c: j + 1 for j, c in enumerate(keys)}; number[(-1,) * len(words)] = 0
    return [np.array([[number[tuple(c)] for c in r] for r in v.tolist()]) for v in every], [[0] + [0x8000 | max(c[k], 0) for c in keys] + [0] * (15 - len(keys)) for k in range(len(words))]
big, luts = tinted(LETTERS, [0x90, 0xC0, 0x1080]); tables = 0
for t in luts: tex.extend(np.array(t).astype(">u2").tobytes())
for v in big: n = -v.shape[1] % 8; store(np.pad(v, ((0, 0), (n // 2, n - n // 2))), None)      # 16 x 16, drawn at twice the size and more
little, lut = tinted([527 + c for c in range(33, 96)], [0xF0]); orange = len(tex); tex.extend(np.array(lut[0]).astype(">u2").tobytes())
for v in little:
    store(v[:8, :8], None)
infos = [i[:4] + bytes(4) + i[8:] if k < 32 else i[:4] + struct.pack(">I", orange) + i[8:] for k, i in enumerate(infos)]
for name in z["names"]:
    lines = str(name).split(); a = np.full((19, 128), -1)                        # as recorded: the first line's middle at 228, the second 9 lines down
    lines = [" ".join(lines[:-1]), lines[-1]] if len(lines) > 1 else lines
    for y, s in enumerate(lines):
        for i, c in enumerate(s):
            if c != " ": v = part(0x34, 527 + ord(c), 0xD0)[:8, :8]; x = 64 - 4 * len(s) + 8 * i; y0 = 9 * y + (c in "gpqy"); b = a[y0:y0 + v.shape[0], x:x + v.shape[1]]; b[v >= 0] = v[v >= 0]
    picture(a)
crews = []
for items in z["crews"].tolist():
    for cmd, n, x, y, w, h, word in items:
        crews += [len(infos), x - w // 2 + 1, y - h + 1, 0]; picture(small(part(cmd, n, word), w, h))
if glob.glob(f"{REF}/menu/name8.npz"):                      # Virtua Formula, the ninth car, from crew.py
    ninth = np.load(f"{REF}/menu/name8.npz")
    for name, (x, y) in zip(("car", "first", "second"), ninth["places"].tolist()):
        v = ninth[name].astype(int); crews += [len(infos), x - v.shape[1] // 2 + 1, y - v.shape[0] + 1, 0]; picture(v)
cars, base = sorted({(n, w) for _, n, _, w in z["cars"].tolist()}), len(infos); wide = {n: w for n, w in z["wide"].tolist()}
for n, word in cars:
    v = part(0x2234, n, word); picture(small(v, 96, round(v.shape[0] * 96 / v.shape[1])))
tex.extend(b"\0" * (-len(tex) % 32)); print("pictures", len(infos), "bytes", len(tex)); assert len(tex) <= FULL

# the circle: seventeen measured places from the front to the back, the other half mirrored
REST = z["circle"].astype(float); ring = np.zeros((128, 4), int)
for k in range(128):
    s = k / 4; s2 = s if s <= 16 else 32 - s; i = min(int(s2), 15); p = [REST[min(max(abs(j), 0), 16)] * ([1, 1, 1, 1]) for j in (i - 1, i, i + 1, i + 2)]
    p = [np.array(q) for q in p]
    if i == 0: p[0][0] = 2 * REST[0][0] - REST[1][0]
    if i == 15: p[3][0] = 2 * REST[16][0] - REST[15][0]
    f = s2 - i; v = p[1] + 0.5 * f * (p[2] - p[0] + f * (2 * p[0] - 5 * p[1] + 4 * p[2] - p[3] + f * (3 * (p[1] - p[2]) + p[3] - p[0])))
    ring[k] = np.round(v); ring[k, 0] = round(v[0] if s <= 16 else 2 * 224 - v[0])
paths = z["paths"]; runs = [[int(t), base + [n for n, _ in cars].index(n), int(m)] for t, n, m, _ in z["cars"].tolist()]
be = lambda a: np.array(a).astype(">i2").tobytes()
parts = [b"".join(infos), bytes(tex), None, None, be(ring), be(crews), be([paths.shape[1]]) + be(paths), be([len(runs)]) + be(runs), be([len(table), first]) + np.array(table).astype(">u2").tobytes(), np.array(table[0]).astype(">u2").tobytes() + back.tobytes()]
at, where = 40, []
for i, p in enumerate(parts):
    if p is None: where.append(len(tex) if i == 2 else tables); continue
    parts[i] = p = p + bytes(-len(p) % 4); where.append(at); at += len(p)
out = struct.pack(">10I", *where) + b"".join(p for p in parts if p); open(f"{OUT}/NAME.BIN", "wb").write(out); print("NAME.BIN", len(out))
if VIEW:
    show = [(split(table[k])[back] * 8).astype(np.uint8) for k in (0, len(table) // 3, len(table) - 1)]
    sheet = np.full((448, 960, 3), 90, np.uint8); x = y = tall = 0
    for i in infos:
        p, l, w, h = struct.unpack(">IIHH", i); t = np.frombuffer(bytes(tex[l:l + 32]), ">u2").astype(int); q = np.frombuffer(bytes(tex[p:p + w * h // 2]), np.uint8).reshape(h, w // 2); q = np.stack([q >> 4, q & 15], -1).reshape(h, w)
        if x + w > 960: x, y, tall = 0, y + tall + 2, 0
        s = sheet[y:y + h, x:x + w]; m = q[:s.shape[0]] > 0; s[m] = (split(t) * 8)[q[:s.shape[0]][m]]; x += w + 2; tall = max(tall, h)
    Image.fromarray(np.vstack([np.hstack(show), sheet])).save(VIEW)
