#!/usr/bin/env python3
"""Convert the player's car: normal frames, spins and tumbles, and the arcade's crash table.

usage: convert_car.py orunners.zip TOOLSDIR OUTDIR
Writes OUTDIR/CAR0.BIN to CAR7.BIN, one for each car to drive, with the seven others as rivals. Run it before
convert.py, which needs to know how much VDP1 memory the largest takes.
"""
import struct, sys
sys.path.insert(0, sys.argv[2])
import numpy as np
from PIL import Image
import render_world as W

rom, OUT = W.Rom(sys.argv[1]), sys.argv[3]
RIVAL_BYTES, CREW_BYTES, LIMIT, FULL = 52000, 21000, 169000, 168992         # memory for the seven others, for the two in the car, and for everything
PAL, SHADOW = rom.palette(0), 0x07FE
be16 = lambda a: np.asarray(a).astype(">u2").tobytes()
palette_word = lambda kind, look=0: rom.u16(rom.u32(0x32BA4 + 4 * (rom.u16(0x9510 + 2 * kind) + look)))      # look: 1 = wheels turned, 2 = brake lights

import json, os
SWAY = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../data/sway.json")))

def gears(kind, kinds=(0, 1)):
    """Ratios, then the pull at every 256th speed step: automatic first, then the manual gears, padded to 8."""
    ratios, pull = [], []
    for manual in kinds:
        p, q = rom.u32(0xB0C0 + 8 * kind + 4 * manual), rom.u32(0xB04C + 8 * kind + 4 * manual)
        for g in range(rom.b[q] + 1):
            pts = []
            while rom.s16(p) >= 0: pts.append((rom.u16(p), rom.u16(p + 2))); p += 4
            p += 4; ratios.append(rom.b[q + 1 + g]); pull.append(np.interp(np.arange(256), *zip(*pts)))
    grip = [rom.u32(rom.u32(0xADCC + 4 * kind) + k) // 2 for k in (12, 16, 20)]     # spin above, grip below, pull while spinning
    n = 8 if len(kinds) == 2 else 1
    return be16([len(ratios)] + grip) + be16(ratios + [0] * (n - len(ratios))) + be16(np.concatenate(pull + [np.zeros(256)] * (n - len(ratios))).astype(int))


def frames(m):
    """[(sprite, flipped, x, y)] of a model; every car model has one part per frame"""
    p, out = rom.u32(0x34138 + 4 * m) + 4, []
    while 0 < rom.u32(p) < 0x80000000:
        q = rom.u32(p); p += 4
        assert rom.u16(q) == 1
        out.append((rom.u16(q + 4) // 3, rom.u16(q + 2) >> 6 & 1, rom.s16(q + 8), rom.s16(q + 6)))
    return out


def pixels(i, word, cmd=0x2234, pad=8):
    """15-bit colours, -1 clear, -2 shadow"""
    im = np.array(rom.part(cmd & ~0x40, i, word, PAL))
    im = np.pad(im, ((0, 0), (0, -im.shape[1] % pad), (0, 0)))
    c = (im[..., :3].astype(int) * 31 + 127) // 255
    return np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, -2, c[..., 0] | c[..., 1] << 5 | c[..., 2] << 10))


CREW_AT = 0x18D25C                                      # per car: where they sit in each frame of the car


def crew(kind, f, anim=0):
    """The two in the car, farther one first: [(pixels, left, top)] from the middle of the foot of the car (0x99A5, 0x9C71).
    f is the car's frame as in frames(). Empty if nobody can be seen from there."""
    n = f[0] - rom.u16(0x9DCC + 2 * kind) // 3
    if not 0 <= n < 52: return []
    n += 52 * f[1]; at = rom.u32(CREW_AT + 4 * kind) + 16 * n; out = []
    for base, words, k in ((0x9DFC, 0x9E2C, 4), (0x9DEC, 0x9E1C, 0)):
        x, y = rom.s16(at + k), rom.s16(at + k + 2)
        if not (x or y): continue
        m = rom.u16(base + 2 * kind) + n
        i, flip, px, py = frames(m)[anim]; cmd = rom.u16(rom.u32(rom.u32(0x34138 + 4 * m) + 4 + 4 * anim) + 2)
        v = pixels(i, rom.u16(rom.u32(0x32BA4 + 4 * rom.u16(words + 2 * kind))), cmd, 1)
        if flip: v = v[:, ::-1]
        out.append((v, x + px + f[2] - (v.shape[1] - 1) // 2, y + py + f[3] - v.shape[0] + 1))
    return out


def with_crew(kind, i, v, anim=0):
    """The car's picture v (sprite i) with the crew painted in; taller if they stick out, as wide as before."""
    h, left = v.shape[0], -(rom_width(i) - 1) // 2
    v = np.pad(v, ((24, 0), (0, 0)), constant_values=-1)
    for p, x, y in crew(kind, (i, 0, 0, 0), anim):
        for r in range(p.shape[0]):
            for c in range(p.shape[1]):
                a, b = v.shape[0] - 1 + y + r, x - left + c
                if p[r, c] != -1 and 0 <= a < v.shape[0] and 0 <= b < v.shape[1]: v[a, b] = p[r, c]
    while (v[0] == -1).all(): v = v[1:]
    return v


def puffs():
    """The left half of the cloud from under the car, when it speeds up hard (model 68, 0x9A19): four pictures, (pixels, left, top) from the
    middle of the foot of the car. The car stands at line 222 and is lifted by up to 20 lines, so what is lower than that is left out."""
    out, p, word = [], rom.u32(0x34138 + 4 * 68) + 4, rom.u16(rom.u32(0x32BA4 + 4 * 0x58))
    for n in range(4):
        q = rom.u32(p + 4 * n); i = rom.u16(q + 4) // 3; v = pixels(i, word, 0x34)
        top = rom.s16(q + 6) - v.shape[0] + 1; v = v[:22 - top]
        out.append((v, rom.s16(q + 8) - (rom_width(i) - 1) // 2, top))
    return out


def rom_width(i): return rom.part(0x2234, i, 0x334, PAL).width


def reduce15(v):
    """4bpp pixels and a colour table: 14 colours of the sprite's own, plus shadow"""
    solid = v >= 0
    c = v[solid]
    rgb = np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], -1).astype(np.uint8) * 8
    q = Image.fromarray(rgb[None]).quantize(14, Image.Quantize.MEDIANCUT, kmeans=4, dither=Image.Dither.NONE)
    pal = np.array(q.getpalette()[:42] + [0] * 42)[:42].reshape(14, 3) // 8
    p = np.zeros(v.shape, np.uint8); p[solid] = np.array(q)[0] + 1; p[v == -2] = 15
    return p, [0] + [0x8000 | int(r | g << 5 | b << 10) for r, g, b in pal] + [SHADOW]


def seen_first(info, n): return info[n][1]             # where the pictures of the two in the car begin


def reduce_lit(v, lit):
    """The same with a second colour table for lit, the picture with its brake lights on: 12 colours for the car, 2 for the lights"""
    lamp = (v != lit) & (v >= 0); rest = np.where(lamp, -1, v)
    if not lamp.any(): p, pal = reduce15(v); return p, pal, pal
    rgb = lambda c: np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], -1).astype(np.uint8) * 8
    word = lambda m: 0x8000 | int(m[0] + .5) | int(m[1] + .5) << 5 | int(m[2] + .5) << 10
    q = Image.fromarray(rgb(rest[rest >= 0])[None]).quantize(12, Image.Quantize.MEDIANCUT, kmeans=4, dither=Image.Dither.NONE)
    base = [0x8000 | int(r | g << 5 | b << 10) for r, g, b in np.array(q.getpalette()[:36] + [0] * 36)[:36].reshape(12, 3) // 8]
    p = np.zeros(v.shape, np.uint8); p[rest >= 0] = np.array(q)[0] + 1; p[v == -2] = 15
    bright = rgb(lit[lamp]).sum(1); bright = bright > np.median(bright); p[lamp] = 13 + bright; tables = []
    for c in (v, lit):
        a = rgb(c[lamp]) / 8; mean = [a[m].mean(0) if m.any() else a.mean(0) for m in (~bright, bright)]
        tables.append([0] + base + [word(m) for m in mean] + [SHADOW])
    return p, *tables


def sway(kind, order, normal):
    """How the car swings from side to side when it is off with spinning wheels, as recorded in the arcade for each car (data/sway.json):
    60 times {picture, turned over (bit 7), where its foot is}, each for two thirtieths of a second; 255 ends it."""
    out = b""
    for step, over, x in SWAY[str(kind)]: out += struct.pack(">Bb", order.index(normal[4][0] + step) | over << 7, x)
    return out.ljust(120, b"\xff")


def swung(kind, normal):
    """The pictures of a harder turn than the five that driving needs, for that"""
    return [normal[4][0] + k for k in range(6, 1 + max([s[0] for s in SWAY[str(kind)]], default=0))]


def convert(kind, margin=0, rivals=None):
    """One car file; kind is the player's car, of the arcade's eight, or 8 after ninth.install()."""
    word, rivals = palette_word(kind), [k for k in range(8) if k != kind] if rivals is None else rivals
    normal = frames(rom.u16(0x926C + 2 * kind))[:5]                # hard turn ... straight
    table = rom.u32(0x804A + 4 * kind)
    rows = [table + 8 + 16 * i for i in range(32)]
    anims = sorted({rom.u16(r) for r in rows})
    seqs = [frames(m) for m in anims]
    calm = {f[0] for r in rows if rom.s16(r + 10) == 0 for f in seqs[anims.index(rom.u16(r))]} - {f[0] for f in normal}    # spins: they stay in
    look = lambda i: with_crew(kind, i, pixels(i, word)) if i in calm else pixels(i, word)
    more = swung(kind, normal); calm |= set(more)
    order = [f[0] for f in normal] + sorted({f[0] for s in seqs for f in s} - {f[0] for f in normal} - set(more))
    assert not more or order[5] == normal[4][0] + 5
    tumbling = {f[0] for r in rows if rom.s16(r + 10) for f in seqs[anims.index(rom.u16(r))]}
    order[6:] = more + sorted(order[6:], key=lambda i: i not in tumbling)              # pictures only for spins come last
    full = [look(i) for i in order[:6]]               # upright frames keep all their colours
    # The wheels turn and the brake lights go on by changing colours: one number for each set of four colours
    quads = [np.stack([with_crew(kind, i, pixels(i, palette_word(kind, k))) if i in calm else pixels(i, palette_word(kind, k)) for k in range(4)], -1) for i in order[:6]]
    cols = np.unique(np.concatenate([q[v >= 0] for q, v in zip(quads, full)]), axis=0)
    assert len(cols) < 176
    lut = {tuple(c): i + 1 for i, c in enumerate(cols.tolist())}; lut.update({(-1,) * 4: 0, (-2,) * 4: 0xFE})
    # Big cars would take too much memory: their largest tumbling pictures are kept at half size and drawn twice as large
    # (bit 12 of the width).
    small, cost = set(), {i: look(i).size // 2 for i in order[6:]}
    extra = sum(v.size + 32 for v in full) + sum(z + 48 for z in cost.values()) + RIVAL_BYTES + CREW_BYTES - LIMIT + margin
    for i in sorted(cost, key=lambda i: -cost[i]):
        if extra > 0 and i not in more: small.add(i); extra -= cost[i] * 3 // 4
    tex, info = bytearray(), [None] * (len(order) + 3 * len(rivals))
    spins = [n for n, i in enumerate(order) if n > 5 and i not in tumbling and i not in more]

    def car_picture(n):
        i = order[n]
        tex.extend(b"\0" * (-len(tex) % 32))
        if n < 6:
            v = full[n]
            info[n] = (len(tex), 0xFFFFFFFF, v.shape[1], v.shape[0]); tex.extend(bytes(lut[tuple(c)] for c in quads[n].reshape(-1, 4).tolist()))
        else:
            p, pal = reduce15(look(i)); la = len(tex); tex.extend(be16(pal))
            if i in small: p = p[::-2, ::2][::-1]; p = np.pad(p, ((0, 0), (0, -p.shape[1] % 8)))
            info[n] = (len(tex), la, p.shape[1] | (0x1000 if i in small else 0), p.shape[0]); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
    # Then the seven others: straight, turning, turning hard. The last of these and the spins are put together, because the crew
    # thrown out of the car take their place for a moment (convert_party.py).
    for n in range(len(order)):
        if n not in spins: car_picture(n)
    views = [None] * (3 * len(rivals)); place = 0
    for turn, view in enumerate((4, 2, 0)):
        if turn == 2: tex.extend(b"\0" * (-len(tex) % 32)); place = len(tex)
        for k, other in enumerate(rivals):
            f = frames(rom.u16(0x926C + 2 * other))[view]; n = len(order) + 3 * k + turn
            assert not f[1]
            tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); p, pal, lit = reduce_lit(*(with_crew(other, f[0], pixels(f[0], palette_word(other, look))) for look in (0, 2))); tex.extend(be16(pal + lit))
            views[3 * k + turn] = struct.pack(">BBbb", n, 0, f[2], f[3])
            info[n] = (len(tex), la, p.shape[1], p.shape[0]); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
    for n in spins: car_picture(n)
    pad = len(tex)                                      # what is left over goes in here, see below
    crews, seen = b"", {}                               # the two in the car: per side it turns to, frame and moment: {picture, 0, left, top}
    for flip in (0, 1):
        for f in normal:
            for anim in range(4):
                two = [t for t in crew(kind, (f[0], flip, -f[2] if flip else f[2], f[3]), anim)]
                assert len(two) == 2
                for v, x, y in two:
                    v = np.pad(v, ((0, 0), (0, -v.shape[1] % 8)), constant_values=-1); key = v.tobytes()
                    if key not in seen:
                        tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); p, pal = reduce15(v); tex.extend(be16(pal))
                        seen[key] = len(info); info.append((len(tex), la, p.shape[1], p.shape[0])); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
                    crews += struct.pack(">BBbb", seen[key], 0, x, y)
    for n in range(5):                                  # smoke behind the left wheel (model 58), then where each wheel is
        i, _, x, y = frames(58)[n]; v = pixels(i, 0x1860, 0x34); tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); p, pal = reduce15(v); tex.extend(be16(pal))
        crews += struct.pack(">BBbb", len(info), 0, x - (rom_width(i) - 1) // 2, y - v.shape[0] + 1)
        info.append((len(tex), la, p.shape[1], p.shape[0])); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
    for flip in (0, 1):
        for f in normal:
            at = rom.u32(CREW_AT + 4 * kind) + 16 * (f[0] - rom.u16(0x9DCC + 2 * kind) // 3 + 52 * flip) + 8
            crews += struct.pack(">4b", *(rom.s16(at + 2 * k) for k in range(4)))
    clouds = b""
    for v, x, y in puffs():                             # the cloud from under the car
        tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); p, pal = reduce15(v); tex.extend(be16(pal))
        clouds += struct.pack(">BBbb", len(info), 0, x, y)
        info.append((len(tex), la, p.shape[1], p.shape[0])); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
    tex.extend(b"\0" * (-len(tex) % 32)); free = FULL - len(tex)
    if free < 0: return convert(kind, margin + 2000, rivals)     # the memory for the rivals and the crew was guessed too small
    first = seen_first(info, len(order) + 3 * len(rivals)); assert pad <= first
    tex[first:first] = bytes(free); info = [(a + free, la + free, w, h) if la != 0xFFFFFFFF and a > first else (a, la, w, h) for a, la, w, h in info]
    cram = np.zeros((4, 176), int); cram[:, 1:1 + len(cols)] = cols.T
    step = lambda f: struct.pack(">BBbb", order.index(f[0]), f[1], f[2], f[3])
    sections = [b"".join(struct.pack(">IIHH", *t) for t in info),
                b"".join(step(f) for f in normal),
                be16([len(s) for s in seqs]) + b"\0" * (32 - 2 * len(seqs)),
                b"".join(b"".join(step(f) for f in s).ljust(160, b"\0") for s in seqs),
                b"".join(struct.pack(">6h", anims.index(rom.u16(r)), *(rom.s16(r + k) for k in (4, 6, 10, 14)), 0) for r in rows) + sway(kind, order, normal),
                be16(cram.ravel()), gears(kind), b"".join(views), b"".join(gears(k, (0,)) for k in rivals), crews + struct.pack(">II", place, first + free) + clouds, bytes(tex)]
    pos, head, body = 4 * 12, [len(tex)], b""
    for s in sections:
        body += b"\0" * (-(pos + len(body)) % 32); head.append(pos + len(body)); body += s
    assert pos + len(body) <= 188416
    open(f"{OUT}/CAR{kind}.BIN", "wb").write((struct.pack(">12I", *head) + body).ljust(2048, b"\0"))
    print("car", kind, "sprites", len(info), "bytes", len(tex), "colours", len(cols), "animations", [len(s) for s in seqs], "halved", len(small), "for the thrown crew", first + free - place)


if __name__ == "__main__":
    for k in range(8): convert(k)
