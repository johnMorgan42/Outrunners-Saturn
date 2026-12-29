#!/usr/bin/env python3
"""The still scenes of the idle game: eight car portraits and the best time of each of the ten courses (capture/capi.lua, ref/menu/idle.npz).

usage: convert_idle.py ROM.zip TOOLSDIR OUTDIR REFDIR [PREVIEW.png]
Writes, big endian:
PORT0.BIN to PORT7.BIN: 256 colours, 320 x 224 pixels.
COURSE0.BIN to COURSE9.BIN (goals 21 to 30): u32 bytes of the tiles, 256 colours, 28 rows of 86 x u16 tile numbers, tiles of 8 x 8, a byte each.
IDLE.BIN: u32 where each part starts: 0 pictures {u32 pixels, u32 colours, u16 w, u16 h}, 1 pixels and colours, 2 bytes of them,
    3 where the eight colour tables of the letters lie in them (32 bytes each, by car), 4 ten x {3 letters, u8 car}, the arcade's own first records.
    Pictures: 0, 1 the banner's halves, 2 ribbon, 3-12 course names, 13-36 cars, three views each, 37 " 38 ' 39-48 digits 49-74 A to Z, 75-100 large A to Z.
"""
import struct, sys
import numpy as np
from PIL import Image
VIEW = sys.argv.pop() if len(sys.argv) > 5 else None
REF = sys.argv.pop()
from convert_car import rom, reduce15, OUT
from extract_orunners import load, tile_pixels
z = np.load(f"{REF}/menu/idle.npz"); px = tile_pixels(load(sys.argv[1])[1]); lut = z["lut"].astype(int)
BANKS = {i: 3 for i in range(8)} | {21: 2, 22: 2, 23: 2, 24: 3, 25: 3, 26: 3, 27: 3, 28: 3, 29: 2, 30: 2}
WORDS = [0x10B0, 0x10C0, 0x10A0, 0x1090, 0x1080, 0x10E0, 0x10F0, 0x10D0]        # letters in the colour of each car
rgb = lambda u: np.stack([u & 31, u >> 5 & 31, u >> 10 & 31], -1)
colours = lambda i: z[f"pal{i}"].astype(int) & 0x7FFF
rgb8 = lambda i: (rgb(colours(i)[:0x1000]) * 255 // 31).astype(np.uint8)
table = lambda i: z[f"lut{i}"].astype(int) if f"lut{i}" in z else lut


def part(cmd, n, word, scene):
    own, rom.lut = rom.lut, table(scene); im = np.array(rom.part(cmd & 0x2300, n, word, rgb8(scene))); rom.lut = own
    c = (im[..., :3].astype(int) * 31 + 127) // 255; return np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, -2, c[..., 0] | c[..., 1] << 5 | c[..., 2] << 10))


def back(i, bank=None):
    def page(w):
        w = w.reshape(16, 32).astype(int); t = px[8192 * (BANKS[i] if bank is None else bank) + (w & 0x1FFF)]
        t = np.where((w >> 14 & 1)[..., None, None] == 1, t[..., ::-1], t); t = np.where((w >> 15 & 1)[..., None, None] == 1, t[..., ::-1, :], t)
        return colours(i)[0x1000 + (t | ((w >> 4 & 0x1FF) >> 1 << 4)[..., None, None])].swapaxes(1, 2).reshape(256, 512)
    p = [page(w) for w in z[f"pages{i}"]]; return np.vstack([np.hstack(p[:2]), np.hstack(p[2:])])


def limit(im, most):
    """The picture as numbers from 1, and the colours; the rarest colours give way to their nearest neighbours"""
    used, n = np.unique(im, return_counts=True)
    if len(used) > most:
        keep = np.sort(used[np.argsort(-n * (1 + rgb(used).std(-1)))[:most]])
    else: keep = used
    near = ((rgb(used)[:, None] - rgb(keep)[None]) ** 2).sum(-1).argmin(1)
    return (near[np.searchsorted(used, im)] + 1).astype(np.uint8), [0] + keep.tolist() + [0] * (255 - len(keep)), len(used)


views = []
for i in range(8):
    im = back(i)[:224, :320].copy()
    for cmd, n, x, y, w, h, word in z[f"spr{i}"].tolist():
        if cmd not in (0x231, 0x232): continue
        v = part(cmd, n, word, i); x0 = x - v.shape[1] + 1 if cmd & 3 == 1 else x; y0 = y - v.shape[0] // 2; a = im[y0:y0 + v.shape[0], x0:x0 + v.shape[1]]; a[v >= 0] = v[v >= 0]
    m, pal, n = limit(im, 255); open(f"{OUT}/PORT{i}.BIN", "wb").write(np.array(pal).astype(">u2").tobytes() + m.tobytes()); print("portrait", i, "colours", n); views.append((rgb(np.array(pal))[m] * 8, np.zeros((224, 320, 3), int)))
for i in range(21, 31):
    im = np.roll(back(i), -492, 1)[96:320, :688]; m, pal, n = limit(im, 255); kinds, tiles, cells = {}, bytearray(), []
    for y in range(0, 224, 8):
        for x in range(0, 688, 8):
            b = m[y:y + 8, x:x + 8].tobytes()
            if b not in kinds: kinds[b] = len(kinds); tiles += b
            cells.append(kinds[b])
    f = struct.pack(">I", len(tiles)) + np.array(pal).astype(">u2").tobytes() + np.array(cells).astype(">u2").tobytes() + bytes(tiles); assert len(f) <= 0x16000, len(f)      # STILL_FILE in main.c
    open(f"{OUT}/COURSE{i - 21}.BIN", "wb").write(f); print("course", i, "colours", n, "bytes", len(f)); s = int(z[f"reg{i}"][9]) - 492; views.append((rgb(np.array(pal))[m[:, s:s + 320]] * 8, np.zeros((224, 320, 3), int)))

tex, infos = bytearray(), b""
def store(p, t):
    global infos
    p = np.pad(p, ((0, 0), (0, -p.shape[1] % 8))); tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex)
    if t is not None: tex.extend(np.array(t).astype(">u2").tobytes())
    infos += struct.pack(">IIHH", len(tex), la, p.shape[1], p.shape[0]); tex.extend((p[:, ::2].astype(np.uint8) << 4 | p[:, 1::2].astype(np.uint8)).tobytes())
def picture(v): v = np.pad(v, ((0, 0), (0, -v.shape[1] % 8)), constant_values=-1); store(*reduce15(v))
sprites = {i: z[f"spr{i}"].tolist() for i in range(21, 31)}
for n in (9166, 9167, 9168):
    q = next(q for q in sprites[21] if q[1] == n); picture(part(q[0], n, q[6], 21))
for i in range(21, 31):
    q = [q for q in sprites[i] if q[6] == 0xD0]; im = np.full((18, 136), -1)
    for cmd, n, x, y, w, h, word in q:
        v = part(cmd, n, word, i)[:8, :8]; x0, y0 = x - 160 + 68 - 3, y - 7 - 62; a = im[y0:y0 + 8, x0:x0 + 8]; a[v[:a.shape[0]] >= 0] = v[:a.shape[0]][v[:a.shape[0]] >= 0]
    picture(im)
starts = []
for i in range(21, 31):
    q = sorted((q[2], q[1], q[6]) for q in sprites[i] if 0x1080 <= q[6] < 0x1100); starts.append((bytes(n - 9185 + 65 for _, n, _ in q[:3]), WORDS.index(q[0][2]), i))
where = {c: i for _, c, i in starts}; print("first records", starts)
for k in range(8):
    own = [(i, q) for i in range(21, 31) for q in sprites[i] if q[6] in (0x320, 0x328, 0x330) and q[3] in range(130, 142)]
    q = next(((i, q) for i, q in own if [s for s in starts if s[2] == i][0][1] == k), None)
    if q is None:                                    # its picture on the title
        t = np.load(f"{REF}/menu/title.npz"); r = next(r for r in t["items"].tolist() if r[3] == {4: 512, 7: 128}[k] and r[6] < 60); kind, first, word, i = 0x2234, r[3], r[8], 21; size = {4: (52, 19), 7: (50, 22)}[k]
    else: i, q = q; kind, first, word, size = q[0], q[1], q[6], q[4:6]
    whole = part(kind, first, word, i).shape
    for n in range(3):                               # from the side, and two more to turn it round
        im = part(kind, first + n, word, i); w, h = im.shape[1] * size[0] / whole[1], im.shape[0] * size[1] / whole[0]
        picture(np.array(Image.fromarray(im.astype(np.int32)).resize((round(w), round(h)), Image.Resampling.NEAREST)))
glyphs = [9170, 9171] + list(range(9174, 9184)) + list(range(9185, 9211)); every = []
for n in glyphs: every.append(np.stack([part(0, n, w, where[k]) for k, w in enumerate(WORDS)], -1))
keys = sorted({tuple(c) for v in every for c in v.reshape(-1, 8).tolist()} - {(-1,) * 8}); assert len(keys) <= 15, len(keys)
tex.extend(b"\0" * (-len(tex) % 32)); tables = len(tex)
for k in range(8): tex.extend(np.array([0] + [0x8000 | max(c[k], 0) for c in keys] + [0] * (15 - len(keys))).astype(">u2").tobytes())
number = {c: j + 1 for j, c in enumerate(keys)}; number[(-1,) * 8] = 0
for v in every: store(np.array([[number[tuple(c)] for c in r] for r in v.tolist()]), None)
for n in range(5626, 5652): picture(part(0, n, 0x120, 0))
tex.extend(b"\0" * (-len(tex) % 32)); a = 20; b = a + len(infos); c = b + len(tex)
out = struct.pack(">5I", a, b, len(tex), tables, c) + infos + bytes(tex) + b"".join(n + bytes([k]) for n, k, _ in starts); assert len(infos) == 101 * 12 and len(tex) <= 0x2D000
open(f"{OUT}/IDLE.BIN", "wb").write(out); print("idle", len(out), "letters' colours", len(keys))
if VIEW:
    Image.fromarray(np.vstack([np.hstack([a for a, _ in views[k:k + 6]] + [b for _, b in views[k:k + 6]]) for k in range(0, 18, 6)]).astype(np.uint8)).resize((1920, 336)).save(VIEW)
    sheet = np.full((400, 640, 3), 90); x = y = tall = 0
    for k in range(101):
        p, l, w, h = struct.unpack(">IIHH", infos[k * 12:k * 12 + 12]); l = tables if 37 <= k < 75 else l; t = np.frombuffer(bytes(tex[l:l + 32]), ">u2").astype(int); q = np.frombuffer(bytes(tex[p:p + w * h // 2]), np.uint8).reshape(h, w // 2); q = np.stack([q >> 4, q & 15], -1).reshape(h, w)
        if x + w > 640: x, y, tall = 0, y + tall + 2, 0
        s = sheet[y:y + h, x:x + w]; s[q > 0] = (rgb(t) * 8)[q[q > 0]]; x += w + 2; tall = max(tall, h)
    Image.fromarray(sheet.astype(np.uint8)).save(VIEW.replace(".png", "b.png"))
