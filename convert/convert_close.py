#!/usr/bin/env python3
"""The close-up of the world map shown after a race, one for each way round (capture/capm.lua, ref/map/close.npz).

usage: convert_close.py ROM.zip TOOLSDIR OUTDIR REFDIR "Virtua Racing Deluxe.bin" [PREVIEW.png]
Writes OUTDIR/CLOSE0.BIN (east) and CLOSE1.BIN (west), big endian. u32 where each part starts:
 0 256 colours, number 1 is the sea                    4 landmarks: u32 count, for each {u16 ticks of its round, u16 n, s16 foot, u16 0}
 1 tiles, 16 x 16 pixels as four of 8 x 8, a byte each    and n x {u16 until, u8 picture (255: none), u8 0, s16 x, s16 y (top left)}
 2 32 rows of 64 x u16 tile numbers                    5 u16: first of 8 views of the turning sign, FINISH
 3 pictures: {u32 pixels, u32 colours, u16 w, u16 h}    6 cars: 9 x 3 views {u16 picture, u16 w, u16 h}: up the first road, level, down
 7 pixels and colours                                  8 bytes of them, and 9 bytes of the tiles
"""
import struct, sys
import numpy as np
from PIL import Image
VIEW = sys.argv.pop() if len(sys.argv) > 6 else None
CARTRIDGE = sys.argv.pop()
REF = sys.argv.pop()
from convert_car import rom, pixels, palette_word, reduce15 as reduce_car, OUT
from render_world import SPRITE_TABLE
from extract_orunners import load, tile_pixels
import formula
formula_car = formula.Car(open(CARTRIDGE, "rb").read())
z = np.load(f"{REF}/map/close.npz"); rec = z["items"]; px = tile_pixels(load(sys.argv[1])[1])
SIDE, T, CX, CY, CMD, PIC, X, Y, WI, HE, WORD = range(11)
CARS, SIGN = (0x330, 0x320, 0x328), 0x1C00
lut = z["lut"].astype(int)
c15 = lambda v: v & 0x7FFF


def page(vram, g):
    w = vram[g * 512:g * 512 + 512].reshape(16, 32); t = px[8192 + (w & 0x1FFF)]
    t = np.where((w >> 14 & 1)[..., None, None] == 1, t[..., ::-1], t); t = np.where((w >> 15 & 1)[..., None, None] == 1, t[..., ::-1, :], t)
    return np.where(t & 15, t | ((w >> 4 & 0x1FF) >> 1 << 4)[..., None, None], 0).swapaxes(1, 2).reshape(256, 512)


def rounds(seen):
    """The shortest round of ticks that explains what was seen: {tick: picture and place}"""
    if len(set(seen.values())) == 1: return 4, [(4, next(iter(seen.values())))]
    for p in range(8, 129, 2):
        m = {}
        if not all(m.setdefault(t % p, v) == v for t, v in seen.items()): continue
        k = sorted(m); starts = [t for a, t in zip([k[-1]] + k, k) if m[a] != m[t]]
        if p / len(starts) < 3.5: continue
        # each begins somewhere between two that were seen
        snap = sorted({(t & ~1) % p: m[t] for t in starts}.items())
        return p, [(b, v) for (a, v), b in zip(snap, [t for t, _ in snap[1:]] + [p])] if snap[0][0] == 0 else [(snap[0][0], snap[-1][1])] + [(b, v) for (a, v), b in zip(snap, [t for t, _ in snap[1:]] + [p])]
    raise ValueError("no round")


for side in (0, 1):
    q = rec[rec[:, SIDE] == side]; times = sorted(set(q[:, T].tolist())); by = {t: q[q[:, T] == t].tolist() for t in times}
    vram, raw = z[f"vid{side}"].astype(int), z[f"pal{side}"].astype(int)
    u = raw[:0x1000] & 0x7FFF; PAL = (np.stack([u & 31, u >> 5 & 31, u >> 10 & 31], -1) * 255 // 31).astype(np.uint8)
    # the map: colours as numbers from 2, 1 where nothing covers the sea
    a, b, c, d = (vram[0x1FF40 // 2] & 127, vram[0x1FF40 // 2] >> 8, vram[0x1FF42 // 2] & 127, vram[0x1FF42 // 2] >> 8)
    big = np.vstack([np.hstack([page(vram, a), page(vram, b)]), np.hstack([page(vram, c), page(vram, d)])])
    col = np.where(big, raw[0x1000 + big] & 0x7FFF, -1); used = np.unique(col[col >= 0]); assert len(used) < 250
    number = np.where(col < 0, 1, np.searchsorted(used, col) + 2); pal = [0, 0 | 23 << 5 | 31 << 10] + used.tolist()
    kinds, tiles, cells = {}, bytearray(), []
    for y in range(32):
        for x in range(64):
            t = number[y * 16:y * 16 + 16, x * 16:x * 16 + 16].astype(np.uint8); b = b"".join(t[j:j + 8, i:i + 8].tobytes() for j in (0, 8) for i in (0, 8))
            if b not in kinds: kinds[b] = len(kinds); tiles += b
            cells.append(kinds[b])
    # the landmarks
    still = [t for a, t, b in zip(times, times[1:], times[2:]) if by[a][0][CX:CY + 1] == by[t][0][CX:CY + 1] == by[b][0][CX:CY + 1]]
    marks = []
    for t in still:
        left = list(range(len(marks)))
        for r in by[t]:
            if r[WORD] in CARS or r[WORD] == SIGN: continue
            near = [(r[PIC] not in marks[k][1], abs(r[X] - marks[k][2]) + abs(r[Y] - marks[k][3]), k) for k in left if marks[k][0] == r[WORD] and abs(r[X] - marks[k][2]) < 10 and abs(r[Y] - marks[k][3]) < 9]
            if near: k = min(near)[2]; left.remove(k)
            else: marks.append((r[WORD], set(), r[X], r[Y], {})); k = len(marks) - 1
            marks[k][1].add(r[PIC]); marks[k][4][t] = (r[PIC], r[X], r[Y], r[CMD])
    keys, infos, tex, arts = {}, b"", bytearray(), []
    def add(key, p, t):
        global infos
        if key in keys: return keys[key]
        tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(np.array(t).astype(">u2").tobytes()); infos += struct.pack(">IIHH", len(tex), la, p.shape[1], p.shape[0])
        tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes()); keys[key] = len(keys); arts.append((p, t)); return keys[key]
    def landmark(i, word, cmd):
        rom.lut, own = lut, rom.lut; im = np.array(rom.part(cmd & 0x2300, i, word, PAL)); rom.lut = own
        im = np.pad(im, ((0, 0), (0, -im.shape[1] % 8), (0, 0))); c = (im[..., :3].astype(int) * 31 + 127) // 255
        v = np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, -2, c[..., 0] | c[..., 1] << 5 | c[..., 2] << 10))
        return add((i, word), *reduce_car(v))
    out = bytearray(40)
    def put(b): out.extend(b"\0" * (-len(out) % 4)); a = len(out); out.extend(b); return a
    listed = struct.pack(">I", len(marks)); rows = []
    for word, _, _, foot, seen in marks:
        p, runs = rounds({t: seen.get(t) for t in still}); listed += struct.pack(">HHhH", p, len(runs), foot, 0); row = []
        for until, v in runs:
            if v is None: listed += struct.pack(">HBBhh", until, 255, 0, 0, 0); row.append((until, None)); continue
            i, x, y, cmd = v; s = rom.u16(SPRITE_TABLE + 12 * i); w, h = (s & 255) * 4, s >> 8; assert cmd & 0x4F == 4, hex(cmd)
            n = landmark(i, word, cmd); listed += struct.pack(">HBBhh", until, n, 0, x - (w - 1) // 2, y - h + 1); row.append((until, (n, x - (w - 1) // 2, y - h + 1)))
        rows.append((p, row))
    first = [landmark(9625 + k, SIGN, 0x34) for k in range(8)][0]; finish = landmark(9633, SIGN, 0x34)
    cars = b""
    for k in range(8):
        base, own = rom.u16(0x9DCC + 2 * k) // 3, rom.u16(0x9DCC + 4) // 3
        for i in (356, 384, 386):
            j = base + i - own; s = rom.u16(SPRITE_TABLE + 12 * j); v = pixels(j, palette_word(k)); wide = v.shape[1]; seen = next(r for r in q.tolist() if r[PIC] == i and r[WORD] in CARS)
            scale = seen[WI] / ((rom.u16(SPRITE_TABLE + 12 * i) & 255) * 4)
            cars += struct.pack(">HHH", add((j, "car", k), *reduce_car(v)), round(wide * scale), round((s >> 8) * scale))
    for i in (356, 384, 386):                               # Virtua Formula, in the yellow car's poses and just as large
        own = rom.u16(0x9DCC + 4) // 3; seen = next(r for r in q.tolist() if r[PIC] == i and r[WORD] in CARS); scale = seen[WI] / ((rom.u16(SPRITE_TABLE + 12 * i) & 255) * 4)
        v = formula.pose(formula_car, i - own, focus=formula.FOCUS * scale * 1.5, fine=8)[0]; cars += struct.pack(">HHH", add((i - own, "car", 8), *reduce_car(v)), round(v.shape[1] / 1.5), round(v.shape[0] / 1.5))
    assert len(keys) < 255
    tex.extend(b"\0" * (-len(tex) % 32))
    parts = [put(np.array(pal + [0] * (256 - len(pal))).astype(">u2").tobytes()), put(bytes(tiles)), put(np.array(cells).astype(">u2").tobytes()), put(infos), put(listed),
             put(struct.pack(">HH", first, finish)), put(cars), put(bytes(tex)), len(tex), len(tiles)]
    out[:40] = struct.pack(">10I", *parts); assert len(tiles) <= 0x40000 and len(tex) <= 0x2D000 and len(out) <= 0x7C000, (len(tiles), len(tex), len(out))
    open(f"{OUT}/CLOSE{side}.BIN", "wb").write(out)
    print("close-up", side, "tiles", len(kinds), "colours", len(pal), "landmarks", len(marks), "pictures", len(keys), "bytes", len(tex), "file", len(out), "rounds", sorted({p for p, _ in rows}))
    if VIEW:
        full = np.array(pal)[number]; im = np.stack([full & 31, full >> 5 & 31, full >> 10 & 31], -1) * 8
        for p, row in rows:
            v = next(v for u, v in row if u > 0)
            if v is None: continue
            n, x, y = v; g, t = arts[n]; t = np.array(t)
            for yy, xx in np.argwhere(g):
                if 0 <= y + yy < 512 and 0 <= x + xx < 1024: c = t[g[yy, xx]]; im[y + yy, x + xx] = (0, 0, 0) if c == 0x7FE else (c & 31, c >> 5 & 31, c >> 10 & 31) * np.array(8)
        views = [im] if side == 0 else views + [im]
if VIEW: Image.fromarray(np.vstack(views).astype(np.uint8)).save(VIEW)
