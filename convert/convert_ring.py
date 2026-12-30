#!/usr/bin/env python3
"""The car selection: nine cars in a ring that turns. Eight were recorded from the arcade (capture/cap_sel4.lua, ref/menu/ring.npz), in
128 steps, 16 from car to car. The ninth, Virtua Formula, is drawn from its model where the yellow car would be; to make room the ring now
has 144 steps, still 16 from car to car, and what was recorded is moved to fit: each car along its own way, the beach as a whole.

usage: convert_ring.py ROM.zip TOOLSDIR REFDIR OUTDIR "Virtua Racing Deluxe.bin" [PREVIEW.png]
Writes OUTDIR/RING.BIN, big endian. u32 where each part starts:
 0 sky: 256 colours, then 1024 x 224 pixels            4 the driver: 48 items turning right, 50 turning left, 2 leaning
 1 pictures: {u32 pixels, u32 colours, u16 w, u16 h}   5 names: 9 x u32 to a list
 2 a byte for each: the picture 8 ticks later          6 lettering: u32 to a list that blinks, u32 to 8 lists of 8 ticks
 3 144 x u32: lists of the ring, one for each step     7 pixels and colours   8 bytes of them
 9 144 x u16: how far the sky is moved, 0 to 1023
10 JUST A MOMENT and PLEASE for link play: 16 colours, then 216 x 21 and 96 x 21 pixels of 4 bits, each filled up to 8 bytes
11 WELCOME! for the way in: 8 x {u32 pixels, u32 left edge, u16 w, u16 h}, then 5 x 16 colours and the pixels; places count from the colours
A list is u16 count and items {u8 picture, u8 flags, s16 x, s16 y, u16 w, u16 h}. Flags: 1 turned over left to right; 2 moves
by itself: x, y are the middle of its foot and w its scale (256 = 1), otherwise the top left corner.
"""
import os
import struct
import sys
import numpy as np
from PIL import Image
import formula
sys.path.insert(0, sys.argv[2])
CARTRIDGE, PREVIEW = sys.argv[5], sys.argv[6] if len(sys.argv) > 6 else None
from render_world import Rom, SPRITE_TABLE
from extract_orunners import load, tile_pixels
SHADOW, CROWD = 0x07FE, (0x12C, 0x12E, 0x130, 0x21C)
rom = Rom(sys.argv[1]); z = np.load(f"{sys.argv[3]}/menu/ring.npz")
rom.lut = z["lut"].astype(int); raw, vram = z["pal"].astype(int), z["vram"].astype(int)
u = raw[:0x1000] & 0x7FFF; PAL = (np.stack([u & 31, u >> 5 & 31, u >> 10 & 31], -1) * 255 // 31).astype(np.uint8)
W, N, STEP, CMD, PIC, X, Y, WI, HE, WORD, SCROLL = range(11)
rec = z["items"]; rec = rec[~np.isin(rec[:, WORD], (0x80, 0x90, 0xA0, 0xB0, 0xC0, 0xD0, 0xE0, 0xF0, 0x640))]      # not WELCOME, nor the seconds
at_tick = {}
for r in rec.tolist(): at_tick.setdefault((r[W], r[N]), []).append(r)

CARS, STEPS = 9, 9 * 16; NINTH = 0x5000                     # its pictures: NINTH + the arcade's number among the 52 of a car
keys = {}                                               # (picture, colours, command) -> number
def pic(r): return keys.setdefault((r[PIC], r[WORD], r[CMD] & 0x2300), len(keys))
def size(i): s = rom.u16(SPRITE_TABLE + 12 * i); return (s & 255) * 4, s >> 8

# what follows each picture of the crowd, 8 ticks later
follow = {}
CLOCK = 1196                                            # they all change at this tick and every 8 from there
right = [n for w, n in sorted(at_tick) if w == 1]
for n in right:
    a, b = at_tick[1, n], at_tick.get((1, n + 1))
    if not b or (n + 1 - CLOCK) % 8 or a[0][STEP] != b[0][STEP]: continue
    a, b = [[r for r in l if r[WORD] in CROWD] for l in (a, b)]
    if len(a) != len(b): continue
    for p, q in zip(a, b):
        if p[WORD] == q[WORD] and abs(p[X] - q[X]) < 3: follow.setdefault(pic(p), {}).setdefault(pic(q), 0); follow[pic(p)][pic(q)] += 1
follow = {a: max(b, key=b.get) for a, b in follow.items()}
def back(p, k):                                         # the picture k steps before
    for _ in range(k): p = next(a for a, b in follow.items() if b == p)
    return p

def place(r, moving=False):
    """One item"""
    c, w, h = r[CMD], r[WI], r[HE]; turned = c >> 6 & 1
    if moving:
        k = (r[N] - CLOCK) // 8 % 30; p = back(pic(r), k); s = max(round(256 * h / size(r[PIC])[1]), 1)
        assert c & 15 == 4, hex(c)
        return struct.pack(">BBhhHH", p, 2 | turned, r[X], r[Y], s, 0)
    left = {0: (w - 1) // 2, 1: w - 1}.get(c & 3, 0); up = {0: (h - 1) // 2, 1: h - 1}.get(c >> 2 & 3, 0)
    return struct.pack(">BBhhHH", pic(r), turned, r[X] - left, r[Y] - up, w, h)

DRIVER, LETTERS = 0x346, lambda r: r[WORD] in (0xC00, 0xCB0, 0xCC0, 0x1CA0) or 0x1080 <= r[WORD] <= 0x10F0
listed = lambda items: struct.pack(">H", len(items)) + b"".join(items)

steps = {}
for n in right:                                         # the last time it was seen there: the first may be half drawn
    l = at_tick[1, n]; steps[l[0][STEP]] = l
assert len(steps) == 128

# nine cars
base = [rom.u16(0x9DCC + 2 * k) // 3 for k in range(8)]
IS_CAR = lambda r: r[WORD] in (0x320, 0x328, 0x330)
one = lambda r, k: IS_CAR(r) and base[k] <= r[PIC] < base[k] + 52
def between(a, b, f):                                   # a moved towards b
    r = list(a)
    for i in (X, Y, WI, HE): r[i] = round(a[i] + (b[i] - a[i]) * f)
    if (a[CMD] ^ b[CMD]) & 0x40 or a[PIC] != b[PIC]: n = a if f < .5 else b; r[CMD], r[PIC], r[WI], r[HE] = n[CMD], n[PIC], n[WI], n[HE]
    return r
def spot(k, turn):                                      # car k, turn (0 to 1) of the ring away from the front
    s = turn * 128; a, b = (next(r for r in steps[(int(s) + j + 16 * k) % 128] if one(r, k)) for j in (0, 1)); return between(a, b, s % 1)
largest = {}
def ninth(turn):                                        # as the yellow car
    r = spot(0, turn); n = r[PIC] - base[0]; r[HE] = r[HE] / size(r[PIC])[1]; largest[n] = max(largest.get(n, 0), r[HE]); r[PIC] = NINTH + n; return r
def beach(s):
    f = s * 128 / STEPS; a, b = steps[int(f)], steps[(int(f) + 1) % 128]; f %= 1; out = []
    for r in a:
        if IS_CAR(r) or r[WORD] == DRIVER or LETTERS(r): continue
        n = follow[pic(r)] if r[WORD] in CROWD and (steps_tick(a) - CLOCK) // 8 != (steps_tick(b) - CLOCK) // 8 else None
        near = [q for q in b if q[WORD] == r[WORD] and abs(q[X] - r[X]) < 24 and abs(q[Y] - r[Y]) < 8 and (r[WORD] in CROWD or q[PIC] == r[PIC]) and (n is None or pic(q) == n)]
        if near:
            q = min(near, key=lambda q: abs(q[X] - r[X] - drift(r, f))); m = list(r)
            for i in (X, Y): m[i] = round(r[i] + (q[i] - r[i]) * f)
            r = m
        out.append(r)
    return out
steps_tick = lambda l: l[0][N]
scroll = [steps[s][0][SCROLL] & 1023 for s in range(128)]
def drift(r, f): return 8
car = formula.Car(open(CARTRIDGE, "rb").read()); arts9 = {}
SHARP = lambda n: 1 if n == 24 else .72                  # all but the one that stands still are kept smaller: the title needs 0x29DA0 bytes behind them
LOW, BIG = 10, 1.2                                      # seen from as low at the front as at the sides, or its long nose rises behind the driver; and a little larger than
                                                        # its model is beside the arcade's cars, as it is so flat that it looked small among them
def drawn(r):
    """Its item, for its picture drawn as large as it is ever seen"""
    n = r[PIC] - NINTH; k = largest[n]
    if n not in arts9: arts9[n] = formula.pose(car, n, tilt=LOW, focus=formula.FOCUS * BIG * k * SHARP(n), fine=8)
    v, dx, dy = arts9[n]; f = r[HE] / k / SHARP(n); r = list(r); r[WI], r[HE] = max(1, round(v.shape[1] * f)), max(1, round(v.shape[0] * f)); return r
def whole(s):
    l = beach(s); cars = [spot(k, (s - 16 * k) % STEPS / STEPS) for k in range(8)] + [ninth((s - 16 * 8) % STEPS / STEPS)]
    return l + sorted(cars, key=lambda r: r[Y])
turned = [whole(s) for s in range(STEPS)]
turned = [[drawn(r) if r[PIC] >= NINTH else r for r in l] for l in turned]
seen = lambda b: -200 < struct.unpack(">h", b[2:4])[0] < 320 and (b[1] & 2 or struct.unpack(">h", b[2:4])[0] + struct.unpack(">H", b[6:8])[0] > 0)
ring = [listed([i for i in (place(r, r[WORD] in CROWD) for r in l) if seen(i)]) for l in turned]
slide = [round(-1024 * s / STEPS) % 1024 for s in range(STEPS)]
driver = lambda w, n: next(r for r in at_tick[w, n] if r[WORD] == DRIVER)
START = 1077 + 78                                       # a turn: its first tick is 8 later
man = [place(driver(1, START + 8 + t)) for t in range(48)] + [place(driver(0, START + 8 + t)) for t in range(50)]
rest = [driver(1, START + t) for t in (56, 64)]; man += [place(r) for r in rest]
names = []
for car in range(8):
    n = [n for n in right if at_tick[1, n][0][STEP] == car * 16 and any(0x1080 <= r[WORD] <= 0x10F0 for r in at_tick[1, n]) and at_tick[1, n + 1 if (1, n + 1) in at_tick else n][0][STEP] == car * 16][-1]
    l = [r for r in at_tick[1, n] if 0x1080 <= r[WORD] <= 0x10F0 or r[WORD] == 0x1CA0]; names.append(listed([place(r) for r in l]))
a = at_tick[1, [n for n in right if at_tick[1, n][0][STEP] == 0 and any(0x1080 <= r[WORD] <= 0x10F0 for r in at_tick[1, n])][-1]]
letter = next(r for r in a if 0x1080 <= r[WORD] <= 0x10F0); l = []
for i, c in enumerate("VIRTUA FORMULA"):
    if c != " ": q = list(letter); q[PIC], q[WORD], q[X] = 9185 + ord(c) - 65, 0x10A0, 160 + round((i - 6.5) * 13); q[WI], q[HE] = size(q[PIC]); l.append(q)
names.append(listed([place(r) for r in l + [r for r in a if r[WORD] == 0x1CA0]]))      # automatic or 6 speeds, like the first car
n = next(n for n in right if any(r[WORD] == 0xC00 and r[Y] < 60 for r in at_tick[1, n]))
blink = listed([place(r) for r in at_tick[1, n] if r[WORD] == 0xC00 and r[Y] < 60])
signs = [listed([place(r) for r in at_tick[1, 1160 + 8 * k] if r[WORD] in (0xC00, 0xCB0, 0xCC0) and r[Y] >= 60]) for k in range(8)]

# the sky
px = tile_pixels(load(sys.argv[1])[1])
def page(g):
    w = vram[g * 512:g * 512 + 512].reshape(16, 32); t = px[w & 0x1FFF]
    t = np.where((w >> 14 & 1)[..., None, None] == 1, t[..., ::-1], t); t = np.where((w >> 15 & 1)[..., None, None] == 1, t[..., ::-1, :], t)
    return (t | ((w >> 4 & 0x1FF) >> 1 << 4)[..., None, None]).swapaxes(1, 2).reshape(256, 512)
TOP = 153
sky = np.vstack([np.hstack([page(1), page(2)]), np.hstack([page(3), page(4)])])[TOP:TOP + 224]
c = raw[0x1000 + sky] & 0x7FFF; rgb = (np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], -1) * 255 // 31).astype(np.uint8)
q = Image.fromarray(rgb).quantize(255, Image.Quantize.MEDIANCUT, kmeans=2, dither=Image.Dither.NONE)
pal = (np.array((q.getpalette() + [0] * 768)[:765]).reshape(255, 3) * 31 + 127) // 255
sky = np.r_[0, pal[:, 0] | pal[:, 1] << 5 | pal[:, 2] << 10].astype(">u2").tobytes() + (np.array(q) + 1).astype(np.uint8).tobytes()

# the pictures
def reduce15(im):
    """4bpp pixels and 16 colours: up to 14 of its own, and the shadow"""
    solid, dark = im[..., 3] == 255, im[..., 3] == 110; p = np.zeros(solid.shape, np.uint8); col = im[solid][:, :3]
    u = np.unique(col, axis=0) if len(col) else np.zeros((1, 3), np.uint8)
    if len(u) <= 14:
        pal = u; p[solid] = (col[:, None] == u[None]).all(2).argmax(1) + 1 if len(col) else 0
    else:
        q = Image.fromarray(col[None]).quantize(14, Image.Quantize.MEDIANCUT, kmeans=4, dither=Image.Dither.NONE)
        pal = np.array((q.getpalette() + [0] * 42)[:42]).reshape(14, 3); p[solid] = np.array(q)[0] + 1
    p[dark] = 15; pal = (pal.astype(int) * 31 + 127) // 255
    t = [0] + [0x8000 | int(r | g << 5 | b << 10) for r, g, b in pal]
    return p, (t + [0x8000] * 16)[:15] + [SHADOW]

infos, tex, arts = b"", bytearray(), []
for i, word, cmd in keys:
    if i >= NINTH:
        v = arts9[i - NINTH][0]; im = np.zeros(v.shape + (4,), np.uint8); im[v >= 0] = np.stack([v & 31, v >> 5 & 31, v >> 10 & 31, 0 * v], -1)[v >= 0] * 255 // 31; im[v >= 0, 3] = 255
    else: im = np.array(rom.part(cmd, i, word, PAL))
    if i >= NINTH: im[(im[..., 3] == 255) & (im[..., :3].max(-1) == 0)] = 0, 0, 0, 255
    im = im; im = np.pad(im, ((0, 0), (0, -im.shape[1] % 8), (0, 0))); p, t = reduce15(im); arts.append(im)
    tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(np.array(t).astype(">u2").tobytes())
    infos += struct.pack(">IIHH", len(tex), la, p.shape[1], p.shape[0]); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
assert len(keys) < 256, len(keys)
tex.extend(b"\0" * (-len(tex) % 32))

# what the arcade shows a player who is done while the other one still chooses
v = np.fromfile(f"{sys.argv[3]}/hud_pal.bin", "<u2").astype(int)[0x4000:0x8000]
INK = np.stack([v >> 12 & 1 | v << 1 & 30, v >> 13 & 1 | v >> 3 & 30, v >> 14 & 1 | v >> 7 & 30], -1).astype(np.uint8) * 8
moment = [np.array(rom.part(0x34, i, 0x16C0, INK)).astype(int) for i in (9290, 9292)]; assert [a.shape[:2] for a in moment] == [(21, 216), (21, 96)]
moment = [np.where(a[..., 3] == 0, 0, 0x8000 | np.where(a[..., 3] == 110, 0, a[..., 0] >> 3 | a[..., 1] >> 3 << 5 | a[..., 2] >> 3 << 10)) for a in moment]
inks = sorted(set(np.concatenate([a.ravel() for a in moment]).tolist()) | {0}); assert len(inks) < 16
dots = [np.searchsorted(inks, a).astype("u1") for a in moment]
moment = struct.pack(">16H", *(inks + [0] * 16)[:16]) + b"".join((lambda b: b + b"\0" * (-len(b) % 8))((a[:, ::2] << 4 | a[:, 1::2]).tobytes()) for a in dots)

# WELCOME!, over the scene until the view has pulled back to the car: five sets of colours that run along the letters
HELLO = (5648, 56), (5630, 88), (5637, 120), (5628, 152), (5640, 184), (5638, 216), (5630, 248), (5652, 280)      # picture, its middle
sets = [[np.array(rom.part(0x30, i, word, INK)) for i, _ in HELLO] for word in range(0x100, 0x150, 0x10)]
dyes = {}                                                     # the colours of a dot in all five sets -> its number
def dots_of(k):
    a = np.stack([s[k] for s in sets]); h, w = a.shape[1:3]; out = np.zeros((h, w), "u1")
    for y, x in zip(*np.nonzero(a[0, ..., 3])):
        c = tuple(0x8000 | (0 if v[3] == 110 else int(v[0]) >> 3 | int(v[1]) >> 3 << 5 | int(v[2]) >> 3 << 10) for v in a[:, y, x]); out[y, x] = dyes.setdefault(c, len(dyes) + 1)
    return out
glyphs = [dots_of(k) for k in range(8)]; assert len(dyes) < 16 and all(g.shape[1] % 8 == 0 for g in glyphs)
table, laid, dots = b"", {}, bytearray(np.array([[0] + [c[k] for c in dyes] + [0] * (15 - len(dyes)) for k in range(5)]).astype(">u2").tobytes())
for g, (i, x) in zip(glyphs, HELLO):
    if i not in laid: dots.extend(b"\0" * (-len(dots) % 8)); laid[i] = len(dots); dots.extend((g[:, ::2] << 4 | g[:, 1::2]).tobytes())
    table += struct.pack(">IIHH", laid[i], x - (g.shape[1] - 1) // 2, g.shape[1], g.shape[0])
assert len(dots) <= 4352, len(dots)                           # HELLO_SIZE in main.c
hello = table + bytes(dots).ljust(4352, b"\0")

OLD = "OUTRUNNERS_131" in os.environ                         # as Outrunners 1.3.1 has it, without the words: the web page still makes that disc
out = bytearray(40 if OLD else 48)
def put(b): out.extend(b"\0" * (-len(out) % 4)); a = len(out); out.extend(b); return a
def many(ls): a = [put(l) for l in ls]; return put(struct.pack(f">{len(a)}I", *a))
parts = [put(sky), put(infos), put(bytes(follow.get(i, i) for i in range(len(keys)))), many(ring), put(b"".join(man)), many(names), many([blink] + signs), put(bytes(tex)), len(tex), put(np.array(slide).astype(">u2").tobytes())] + ([] if OLD else [put(moment), put(hello)])
out[:4 * len(parts)] = struct.pack(f">{len(parts)}I", *parts)
assert len(tex) <= 0x52260 and len(out) <= 0xA2000, (len(tex), len(out))
open(f"{sys.argv[4]}/RING.BIN", "wb").write(out)
print("ring: pictures", len(keys), "bytes", len(tex), "crowd", len(follow), "file", len(out), "most at once", max(struct.unpack(">H", l[:2])[0] for l in ring))

if PREVIEW:                                   # a look at some steps
    views = []
    def draw(im, l):
        for k in range(struct.unpack(">H", l[:2])[0]): item(im, l[2 + 10 * k:12 + 10 * k])
    def item(im, b):
        p, f, x, y, w, h = struct.unpack(">BBhhHH", b); a = Image.fromarray(arts[p])
        if f & 2: s = w; w, h = max(1, a.width * s >> 8), max(1, a.height * s >> 8); x -= (w - 1) // 2; y -= h - 1
        if f & 1: a = a.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        a = a.resize((w, h), 0); im.paste(a, (x, y), a)
    for s in (0, 128, 4, 140, 100, 64):
        im = Image.fromarray(np.roll(rgb, -slide[s], 1)[:, :320]); draw(im, ring[s]); item(im, man[98]); draw(im, names[s // 16]); draw(im, blink); draw(im, signs[0]); views.append(np.array(im))
    Image.fromarray(np.vstack([np.hstack(views[:3]), np.hstack(views[3:])])).save(PREVIEW)
