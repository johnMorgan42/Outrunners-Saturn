#!/usr/bin/env python3
"""The moving title: sky and road slide past, the logo comes together, the cars drive by (capture/capb.lua, ref/menu/title.npz).

usage: convert_title.py ROM.zip TOOLSDIR OUTDIR REFDIR [PREVIEW.png]
Writes OUTDIR/TITLE.BIN (background) and OUTDIR/TITLE2.BIN (everything that moves over it), big endian.
TITLE.BIN: u32 bytes of the tiles; 256 colours; 18 rows of 128 and 10 rows of 64 x u16 tile numbers; tiles of 8 x 8, a byte each.
    The first 144 lines are sky, 1024 wide. The road below them is 512 wide.
TITLE2.BIN: u32 where each part starts: 0 pictures {u32 pixels, u32 colours, u16 w, u16 h}; 1 tracks; 2 pixels and colours; then
    3 bytes of them, 4 number of tracks, 5 ticks in all, 6 number of pictures. A track is {u16 first tick, u16 ticks, s16 x, s16 y (top left), s16 dx, s16 dy a
    tick, u16 w, u16 h, u8 picture, 3 x 0}, in draw order. A tick is two fields.
"""
import struct, sys
import numpy as np
from PIL import Image
VIEW = sys.argv.pop() if len(sys.argv) > 5 else None
REF = sys.argv.pop()
from convert_car import rom, reduce15, OUT
from render_world import SPRITE_TABLE
from extract_orunners import load, tile_pixels
z = np.load(f"{REF}/menu/title.npz"); rec = z["items"].tolist(); px = tile_pixels(load(sys.argv[1])[1])
vram, raw, lut = z["vram"].astype(int), z["pal"].astype(int), z["lut"].astype(int)
rgb = lambda u: np.stack([u & 31, u >> 5 & 31, u >> 10 & 31], -1)
PAL = (rgb(raw[:0x1000] & 0x7FFF) * 255 // 31).astype(np.uint8)


def page(g, bank):
    w = vram[g * 512:g * 512 + 512].reshape(16, 32); t = px[8192 * bank + (w & 0x1FFF)]
    t = np.where((w >> 14 & 1)[..., None, None] == 1, t[..., ::-1], t); t = np.where((w >> 15 & 1)[..., None, None] == 1, t[..., ::-1, :], t)
    return raw[0x1000 + (t | ((w >> 4 & 0x1FF) >> 1 << 4)[..., None, None])].swapaxes(1, 2).reshape(256, 512) & 0x7FFF


sky = np.vstack([np.hstack([page(2, 1), page(3, 1)]), np.hstack([page(4, 1), page(5, 1)])])[114:258]
road = page(1, 3)[128:208]
used = np.unique(np.r_[sky.ravel(), road.ravel()]); print("colours", len(used), end=" ")
near = lambda pal, v: ((rgb(v)[..., None, :] - rgb(np.array(pal))) ** 2).sum(-1).argmin(-1)
if len(used) > 254:                                  # merge the closest ones
    n = {c: int((sky == c).sum() + (road == c).sum()) for c in used.tolist()}
    while len(n) > 254:
        k = np.array(list(n)); d = ((rgb(k)[:, None] - rgb(k)[None]) ** 2).sum(-1); cnt = np.array([n[c] for c in k.tolist()])
        cost = d * np.minimum(cnt[:, None], cnt[None]) + np.eye(len(k), dtype=int) * 10 ** 12; a, b = divmod(int(cost.argmin()), len(k))
        if cnt[a] > cnt[b]: a, b = b, a
        n[int(k[b])] += n.pop(int(k[a]))
    used = np.array(sorted(n))
kinds, tiles, cells = {}, bytearray(), []
for im in (sky, road):
    m = np.searchsorted(used, im) if np.isin(im, used).all() else near(used, im)
    m = (m + 1).astype(np.uint8)
    for y in range(0, im.shape[0], 8):
        for x in range(0, im.shape[1], 8):
            b = m[y:y + 8, x:x + 8].tobytes()
            if b not in kinds: kinds[b] = len(kinds); tiles += b
            cells.append(kinds[b])
out = struct.pack(">I", len(tiles)) + np.r_[0, used, np.zeros(255 - len(used), int)].astype(">u2").tobytes() + np.array(cells).astype(">u2").tobytes() + bytes(tiles)
assert len(tiles) <= 0x40000 and len(out) <= 0x34000, len(out)
open(f"{OUT}/TITLE.BIN", "wb").write(out)

keys, infos, tex, arts = {}, b"", bytearray(), []
def picture(i, word, cmd, w, h):
    """Kept at the size it is seen in when that is a good deal smaller"""
    global infos
    s = rom.u16(SPRITE_TABLE + 12 * i); small = (w, h) if (s & 255) * 4 * (s >> 8) > 1.5 * w * h else None; key = (i, word, cmd & 0x340, small)
    if key in keys: return keys[key]
    own = rom.lut; rom.lut = lut; im = rom.part(cmd & 0x2300, i, word, PAL); rom.lut = own
    if cmd & 0x40: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)       # drawn mirrored: the cars that drive to the other side
    if small: im = im.resize(small, Image.Resampling.NEAREST)
    im = np.array(im); im = np.pad(im, ((0, 0), (0, -im.shape[1] % 8), (0, 0))); c = (im[..., :3].astype(int) * 31 + 127) // 255
    p, t = reduce15(np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, -2, c[..., 0] | c[..., 1] << 5 | c[..., 2] << 10)))
    tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(np.array(t).astype(">u2").tobytes()); infos += struct.pack(">IIHH", len(tex), la, p.shape[1], p.shape[0])
    tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes()); keys[key] = len(keys); arts.append((p, t, (s & 255) * 4 if not small else w)); return keys[key]


by = {}
for r in rec: by.setdefault(r[0], []).append(r[1:])
tracks, live, after = [], [], {}
for t in range(max(by) + 1):
    now, left = [], list(live); live = []
    for _, cmd, i, x, y, w, h, word in by.get(t, []):
        if y - h > 224 or y + h < 0: continue
        assert cmd & 0xF in (0, 4), hex(cmd)
        n = picture(i, word, cmd, w, h); x0 = x - (w - 1) // 2; y0 = y - h + 1 if cmd & 4 else y - h // 2; best = None
        for k in left:
            q = tracks[k]; m = t - q["t"]
            if q["key"] != (n, w, h): continue
            dx, dy = x0 - q["at"][-1][0], y0 - q["at"][-1][1]
            if m > 1 and (dx, dy) != q["d"]: continue
            if abs(dx) > 40 or abs(dy) > 12: continue
            if best is None or abs(dx) + abs(dy) < best[0]: best = (abs(dx) + abs(dy), k, dx, dy)
        if best: k = best[1]; left.remove(k); tracks[k]["d"] = best[2:]; tracks[k]["at"].append((x0, y0))
        else: k = len(tracks); tracks.append({"key": (n, w, h), "t": t, "at": [(x0, y0)], "d": (0, 0)})
        live.append(k); now.append(k)
    for a, b in zip(now, now[1:]): after.setdefault(a, set()).add(b)
# an order that suits every tick
need = {k: 0 for k in range(len(tracks))}
for a in after:
    for b in after[a]: need[b] += 1
order, free = [], sorted(k for k in need if not need[k])
while free:
    k = free.pop(0); order.append(k)
    for b in sorted(after.get(k, ())):
        need[b] -= 1
        if not need[b]: free.append(b)
print("tiles", len(kinds), "file", len(out), "tracks", len(tracks), "in order", len(order), "pictures", len(keys), "bytes", len(tex), end=" ")
if len(order) < len(tracks): order += sorted(set(need) - set(order), key=lambda k: tracks[k]["t"])
total = max(by) + 1; body = b""
small = keys[next(k for k in keys if k[0] == 9149)]; order.sort(key=lambda k: tracks[k]["key"][0] == small)     # (C) SEGA last: it lies over the sign
print("last", [tracks[k]["key"] for k in order[-3:]])
for k in order:
    q = tracks[k]; n, w, h = q["key"]; body += struct.pack(">HHhhhhHHB3x", q["t"], len(q["at"]), *q["at"][0], *q["d"], w, h, n)
# last three pictures: TURN THE IGNITION KEY and the sign with the key straight and turned (ref/menu/ignition.npz, with a coin in)
z = np.load(f"{REF}/menu/ignition.npz"); lut = z["lut"].astype(int); PAL = (rgb(z["pal"].astype(int) & 0x7FFF) * 255 // 31).astype(np.uint8)
for i, word, cmd, w, h in ((9784, 0x1C0, 0x34, 240, 18), (9341, 0x60, 0x134, 56, 80), (9342, 0x60, 0x134, 56, 80)): keys.pop((i, word, cmd & 0x340, None), 0); picture(i, word, cmd, w, h)
tex.extend(b"\0" * (-len(tex) % 32)); a = 28; b = a + len(infos); c = b + len(body)
two = struct.pack(">7I", a, b, c, len(tex), len(order), total, len(keys)) + infos + body + bytes(tex)
assert len(keys) < 256 and len(tex) <= 0x2D000 and len(two) <= 0x40000, (len(tex), len(two))
open(f"{OUT}/TITLE2.BIN", "wb").write(two); print("file", len(two), "ticks", total)
if VIEW:
    big = []
    for t in (30, 48, 60, 74, 100, 184, 240, 330, 400):
        f = 3632 + 2 * t; sx, rx = 640 - 0 + (f - 3740) * 4 - 0, 0
        im = np.zeros((224, 320, 3), int); x = np.arange(320); im[:144] = rgb(sky[:, (x + 0x510 + (f - 3740) * 4) % 1024]) * 8; im[144:] = rgb(road[:, (x + 0x438 + (f - 3740) * 10) % 512]) * 8
        for k in order:
            q = tracks[k]; m = t - q["t"]
            if not 0 <= m < len(q["at"]): continue
            n, w, h = q["key"]; p, tab, native = arts[n]; tab = np.array(tab); X, Y = q["at"][0][0] + m * q["d"][0], q["at"][0][1] + m * q["d"][1]
            for yy in range(max(0, -Y), min(h, 224 - Y)):
                for xx in range(max(0, -X), min(w, 320 - X)):
                    v = p[yy * p.shape[0] // h, min(xx * native // w, p.shape[1] - 1)]
                    if v: im[Y + yy, X + xx] = im[Y + yy, X + xx] // 2 if tab[v] == 0x7FE else rgb(np.array(tab[v])) * 8
        big.append(im)
    Image.fromarray(np.vstack([np.hstack(big[k:k + 3]) for k in range(0, 9, 3)]).astype(np.uint8)).save(VIEW)
