#!/usr/bin/env python3
"""Pictures for split screen, where everything is drawn at half scale and both players may be anywhere on the road.

usage: convert_two.py orunners.zip TOOLSDIR GENDIR [cars | STAGE ...]        (after convert_car.py and convert.py)
Writes GENDIR/DUO0.BIN to DUO7.BIN: a car file without rivals, all pictures at half size with 15 colours.
Writes GENDIR/PAIRnn.BIN: {u32 count, u32 where the pictures start, u32 their bytes}, the picture list of the stage
(as in STAGEnn.BIN), then all its pictures, small enough to stay in VDP1 memory for the whole stage.
"""
import struct, sys
import numpy as np
from PIL import Image

GEN, STAGES = sys.argv[3], [int(a) for a in sys.argv[4:] if a != "cars"] or range(31)
sys.argv[3] = GEN
import convert_car as C
import convert_party as P
from convert_party import shrink15

VRAM, CAR, SIGNS = 0x80000 - 0x4000, 50688, 1600


def reduce_looks(v):
    """v: one picture in four sets of colours (last axis). 4bpp pixels and four colour tables, 14 colours and shadow each."""
    solid = v[..., 0] >= 0; c, n = np.unique(v[solid], axis=0, return_counts=True)
    f = np.stack([c >> s & 31 for s in (0, 5, 10)], -1).reshape(len(c), -1).astype(float); mid = [f[n.argmax()]]
    while len(mid) < min(14, len(c)): mid.append(f[(np.min([((f - m) ** 2).sum(1) for m in mid], 0) * np.sqrt(n)).argmax()])
    mid = np.array(mid)
    for _ in range(30):
        near = ((f[:, None] - mid) ** 2).sum(-1).argmin(1)
        mid = np.array([np.average(f[near == k], axis=0, weights=n[near == k]) if (near == k).any() else mid[k] for k in range(len(mid))])
    p = np.zeros(solid.shape, np.uint8); index = {tuple(t): k + 1 for t, k in zip(c.tolist(), near)}
    p[solid] = [index[tuple(t)] for t in v[solid].tolist()]; p[v[..., 0] == -2] = 15
    rgb = np.round(mid).astype(int).reshape(-1, 4, 3); tables = []
    for k in range(4): tables += [0] + [0x8000 | int(r | g << 5 | b << 10) for r, g, b in rgb[:, k]] + [0] * (14 - len(mid)) + [C.SHADOW]
    return p, tables


def car(kind):
    word = C.palette_word(kind); rom = C.rom
    normal = C.frames(rom.u16(0x926C + 2 * kind))[:5]
    table = rom.u32(0x804A + 4 * kind); rows = [table + 8 + 16 * i for i in range(32)]
    anims = sorted({rom.u16(r) for r in rows}); seqs = [C.frames(m) for m in anims]
    order = [f[0] for f in normal] + sorted({f[0] for s in seqs for f in s} - {f[0] for f in normal})
    order = list(dict.fromkeys(order + C.swung(kind, normal)))
    crewed = {f[0] for f in normal} | set(C.swung(kind, normal)) | {f[0] for r in rows if rom.s16(r + 10) == 0 for f in seqs[anims.index(rom.u16(r))]}
    tex, info = bytearray(), []; sitting, seats = {}, []

    def seated(tex):                        # the two in the car for each side it turns to, frame and moment, right after the first five pictures, which all stay at the finish
        for flip in (0, 1):
            for n, f in enumerate(normal):
                wide, (_, _, w, h) = C.pixels(f[0], word).shape[1], info[n]; w &= 0xFFF; x0 = -f[2] if flip else f[2]
                left = int((x0 - w) / 2) + (w - wide // 2 if flip else 0); foot = int((f[3] - 1 - 2 * h) / 2) + h + 1
                for anim in (1, 3):
                    for v, x, y in C.crew(kind, (f[0], flip, x0, f[3]), anim):
                        gap = 1 + f[3] - y - v.shape[0]; r = x - (x0 - wide // 2)
                        v = np.pad(v, ((0, gap & 1), (r & 1, 0)), constant_values=-1); v = shrink15(v); key = v.tobytes()
                        if key not in sitting:
                            p, pal = C.reduce15(v); tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(C.be16(pal))
                            sitting[key] = len(tex), la, p.shape[1], p.shape[0]; tex.extend((p[:, ::2] << 4 | p[:, 1::2]).astype(np.uint8).tobytes())
                        seats.append((key, left + (r - (r & 1)) // 2, foot - (gap - (gap & 1)) // 2 - v.shape[0]))

    for i in order:
        if len(info) < 5: p, pal = reduce_looks(np.stack([shrink15(C.pixels(i, C.palette_word(kind, k))) for k in range(4)], -1))   # wheels and brake lights
        else: p, pal = C.reduce15(shrink15(C.with_crew(kind, i, C.pixels(i, word)) if i in crewed else C.pixels(i, word)))
        if len(info) == 5: seated(tex)
        tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(C.be16(pal))
        info.append((len(tex), la, p.shape[1] | 0x1000, p.shape[0])); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).astype(np.uint8).tobytes())
    head = {k: len(info) + n for n, k in enumerate(sitting)}; info += sitting.values()
    crews = b""                             # smoke behind the left wheel, then where each wheel is, as in convert_car.py, then the two in the car
    for n in range(5):
        i, _, x, y = C.frames(58)[n]; v = shrink15(C.pixels(i, 0x1860, 0x34)); p, pal = C.reduce15(v)
        tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(C.be16(pal))
        crews += struct.pack(">BBbb", len(info), 0, (x - (C.rom_width(i) - 1) // 2) // 2, (y + 1) // 2 - v.shape[0] + 1)
        info.append((len(tex), la, p.shape[1], p.shape[0])); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).astype(np.uint8).tobytes())
    for flip in (0, 1):
        for f in normal:
            at = rom.u32(C.CREW_AT + 4 * kind) + 16 * (f[0] - rom.u16(0x9DCC + 2 * kind) // 3 + 52 * flip) + 8
            crews += struct.pack(">4b", *(rom.s16(at + 2 * k) // 2 for k in range(4)))
    crews += b"".join(struct.pack(">BBbb", head[k], 0, x, y) for k, x, y in seats)
    # The crew thrown out in a big crash, then their gesture, in the format of THROWn.BIN but with the pictures among those of the car
    tex.extend(b"\0" * (-len(tex) % 32)); to, made = len(tex), {}
    crash = [[i if i[0] == P.CAR else P.halved(i, made) for i in l] for _, l in P.crash_scene(kind)]
    gesture, sit = P.gesture_scene(kind); moves = []
    for _, l in gesture:                    # places in these are from where they sit
        l = [i if i[0] == P.CAR else P.halved((*i[:2], i[2] + 160, *i[3:]), made) for i in l]; moves.append([i if i[0] == P.CAR else (*i[:2], i[2] - 160, *i[3:]) for i in l])
    keys, table = list(made), b""
    for v, _, _ in made.values():
        p, pal = C.reduce15(v); tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex) - to; tex.extend(C.be16(pal))
        table += struct.pack(">IIHH", len(tex) - to, la, p.shape[1], p.shape[0]); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).astype(np.uint8).tobytes())
    lists, steps = b"", b""
    for l in crash + moves:
        steps += struct.pack(">HBB", (32 + len(table) + len(lists)) >> 1, P.QUIET, 0)
        lists += struct.pack(">H", len(l)) + b"".join(struct.pack(">BBhhHH", keys.index(i[0]) if i[0] != P.CAR else P.CAR, *i[1:]) for i in l)
    lists += b"\0" * (len(lists) & 2)
    thrown = struct.pack(">8I", len(tex) - to, to, 0, 32 + len(table) + len(lists), len(crash), len(moves), 32 + len(table) + len(lists) + len(steps), 0) + table + lists + steps
    thrown += b"".join(struct.pack(">4b", *(a // 2 for a in s)) for s in sit)
    print("car", kind, "bytes", len(tex), "of these for the thrown crew", len(tex) - to); assert len(tex) <= CAR; tex.extend(b"\0" * (CAR - len(tex)))        # the same for every car: the finish scenes use what is left
    step = lambda f: struct.pack(">BBbb", order.index(f[0]), f[1], f[2], f[3])
    sections = [b"".join(struct.pack(">IIHH", *t) for t in info), b"".join(step(f) for f in normal),
                C.be16([len(s) for s in seqs]) + b"\0" * (32 - 2 * len(seqs)),
                b"".join(b"".join(step(f) for f in s).ljust(160, b"\0") for s in seqs),
                b"".join(struct.pack(">6h", anims.index(rom.u16(r)), *(rom.s16(r + k) for k in (4, 6, 10, 14)), 0) for r in rows) + C.sway(kind, order, normal),
                C.be16(np.zeros(256, int)), C.gears(kind), b"", thrown, crews, bytes(tex)]
    pos, head, body = 4 * 12, [len(tex)], b""
    for s in sections:
        body += b"\0" * (-(pos + len(body)) % 32); head.append(pos + len(body)); body += s
    data = struct.pack(">12I", *head) + body
    open(f"{GEN}/DUO{kind}.BIN", "wb").write(data.ljust(2048, b"\0"))
    return len(tex), len(data)


NAMES = ["nseg", "nobj", "nspawn", "nload", "end", "char_bytes", "road", "segset", "objs", "objidx", "models", "mips", "texinfo", "loads",
         "maps", "chars", "cram", "boxes", "vtypes", "spawns", "marks", "fades", "swaps", "effects", "moving", "movers", "cycles", "sprays", "sky", "tour"]


def place_signs():
    """1st, 2nd and / 2, which stand at the bottom left in the arcade: for each 16 colours, then its pixels of 4 bits. 40, 40 and 32 wide."""
    out = b""
    for i, word in ((4052, 0x1650), (4053, 0x1660), (4061, 0x1670)):
        a = np.array(C.rom.part(0x34, i, word, C.PAL)).astype(int); assert a.shape[:2] == ((27, 40) if i != 4061 else (26, 32))
        c = np.where(a[..., 3] == 0, 0, np.where(a[..., 3] == 110, 0x8000, 0x8000 | a[..., 0] >> 3 | a[..., 1] >> 3 << 5 | a[..., 2] >> 3 << 10))
        keys = [0] + sorted(set(c.ravel().tolist()) - {0}); assert len(keys) <= 16; q = np.searchsorted(keys, c).astype("u1")
        out += struct.pack(">16H", *keys + [0] * (16 - len(keys))) + (q[:, ::2] << 4 | q[:, 1::2]).tobytes(); out += b"\0" * (-len(out) % 32)
    assert len(out) == SIGNS, len(out)
    return out


def shrink4(p, lut):
    """Half size without new colours: of every four pixels, the one closest to their mean."""
    p = np.pad(p, ((p.shape[0] & 1, 0), (0, p.shape[1] & 1)))
    q = np.stack([p[::2, ::2], p[::2, 1::2], p[1::2, ::2], p[1::2, 1::2]])
    rgb = np.stack([lut >> s & 31 for s in (0, 5, 10)], -1)[q].astype(float); solid = q > 0; n = solid.sum(0)
    mean = (rgb * solid[..., None]).sum(0) / np.maximum(n, 1)[..., None]
    d = ((rgb - mean) ** 2).sum(-1) + np.where(solid, 0, 1e9)
    out = np.where(n >= 2, np.take_along_axis(q, d.argmin(0)[None], 0)[0], 0)
    return np.pad(out, ((0, 0), (0, -out.shape[1] % 8)))


def stage(n, room):
    b, t = open(f"{GEN}/STAGE{n:02d}.BIN", "rb").read(), open(f"{GEN}/STAGE{n:02d}.TEX", "rb").read()
    h = dict(zip(NAMES, struct.unpack(">30I", b[:120])))
    end = min([v for k, v in h.items() if NAMES.index(k) > 5 and v > h["texinfo"]] + [len(b)])
    info = [struct.unpack_from(">IIHH", b, h["texinfo"] + 12 * i) for i in range((end - h["texinfo"]) // 12)]
    src, lights = {}, set()
    for i in range(h["nload"]):
        seg, k, dst, at, size = struct.unpack_from(">HHIII", b, h["loads"] + 16 * i); src[k] = at, size
        if info[k][2] & 0x4000: del src[k]              # the slots of the northern lights: here all their pictures stay
        lights |= {k} if seg == 0xFFFF else set()
    boards = dict(src)
    mips = np.frombuffer(b, np.uint8, 5 * 128, h["mips"]).reshape(5, 128)
    model = lambda m: struct.unpack_from(">5H", b, h["models"] + 10 * m)
    shown = {}                                      # picture -> largest scale it is drawn at, 256 = its own size
    seen = {}
    # Saturn Mode's billboards (see AFTER in convert.py): picture -> what takes its place there; the pictures of each side
    nexts, sides, changed, touched, at = {}, [], bytearray(b), set(), h["tour"]
    while (e := struct.unpack_from(">2I", b, at))[0]: struct.pack_into(">I", changed, *e); touched.add(e[0]); at += 8
    for i in range(h["nload"]):
        k, *place = struct.unpack_from(">2xH4x2I", changed, h["loads"] + 16 * i)
        if h["loads"] + 16 * i + 8 in touched: nexts[k] = *place, *struct.unpack_from(">2H", changed, h["texinfo"] + 12 * k + 8)
    for i in range(h["nobj"]):
        o = struct.unpack_from(">HBBbBhhBB", b, h["objs"] + 12 * i)
        if o[2] & 0x30 == 0x30 or model(o[1])[0] in nexts:
            if model(o[1]) not in sides: sides.append(model(o[1]))
        if o[2] & 0x30 == 0x30: continue            # only there in Saturn Mode
        for k in range((o[7] >> 3 & 7) + 1): seen[o[1] + k, o[4], o[7] & 7] = 1             # crowds that wave: one model after the other
    for m, dbl, mip in seen:
        for z in range(170, 94 * 128, 8):
            s = (393216 // z) << dbl; e = int(mips[mip, min(s, 0xFFF) >> 5]); k = model(m)[e & 15]
            shown[k] = max(shown.get(k, 0), s >> (e >> 4))
    at = h["movers"]
    while struct.unpack_from(">h", b, at)[0] != 0x7FFF:
        for m in (b[at + 4], *range(b[at + 5], b[at + 5] + (b[at + 7] >> 2 & 7) + 1)): shown.setdefault(model(m)[0], 0x900 << (b[at + 7] & 3) >> 4)
        at += 24
    if not nexts: src = {k: v for k, v in src.items() if not sides or k not in sides[0]}
    for k in src: shown.setdefault(k, 0x120 if not info[k][2] & 0x2000 else 256)       # traffic, landmarks
    thrown = set()                                  # what the tyres throw up: every other pixel, so that single ones stay
    for k in range(16):
        first, many = struct.unpack_from(">HB", b, h["sprays"] + 4 + 24 * k); thrown |= set(range(first, first + many))
    keep = sorted(k for k in shown if k in src)
    size = {k: src[k][1] for k in keep}
    def worth(k):
        a, la, w, hh = info[k]
        return 0 if k in thrown or w & 0x3000 or w * hh < 512 else size[k] * min(2, 256 / max(shown[k], 32)) ** 2
    halved = {k for k in keep if worth(k) and shown[k] <= 160} | {k for k in thrown if k in src and not info[k][2] & 0x1000} | lights
    total = lambda: sum(size[k] // (4 if k in halved else 1) + 32 + info[k][0] - info[k][1] for k in keep)
    for k in sorted(keep, key=worth, reverse=True):
        if total() <= room or not worth(k): break
        halved.add(k)
    for k in sorted(keep, key=lambda k: -size[k]):                              # still too much: once more, those that convert.py has halved
        if total() <= room: break
        if info[k][2] & 0x3000 == 0x1000 and k not in thrown: halved.add(k)
    out, table = bytearray(), [(0, 0, 0, 0)] * len(info)

    def add(k, s, z, w, hh, out, table):
        """Picture k, taken from s in the .TEX file"""
        a, la = info[k][:2]; raw = t[s:s + z]; shrunk = k in halved and hh == info[k][3]        # a billboard for Saturn Mode may be at half its size already
        if shrunk: w &= 0xFFF
        out.extend(b"\0" * (-len(out) % 32)); base = len(out)
        if shrunk:
            lut = np.frombuffer(raw[la:la + 32], ">u2").astype(int); p = np.frombuffer(raw[a:a + w * hh // 2], np.uint8).reshape(hh, -1)
            p = np.stack([p >> 4, p & 15], -1).reshape(hh, w)
            if k in thrown: p = p[::-2, ::2][::-1]; p = np.pad(p, ((0, 0), (0, -p.shape[1] % 8)))
            else: p = shrink4(p, lut).astype(np.uint8)
            out.extend(raw[la:a]); table[k] = (base + a - la, base, p.shape[1] | 0x1000, p.shape[0]); out.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
        else: out.extend(raw); table[k] = (base + a, base + la, w, hh)

    for k in keep: add(k, *src[k], *info[k][2:], out, table)
    # In Saturn Mode the next course's billboard takes the place of the one on the first side in memory, and both sides are drawn from there.
    # One of the arcade's two may be it already.
    put, swap, entries = 0, bytearray(), {}
    if nexts:
        assert len(sides) == 2 and all(k in keep for s in sides for k in s)
        there = next((s for s in sides if all(nexts[k][0] == src[k][0] for k in s)), None)
        if there: entries = {k: table[j] for s in sides for k, j in zip(s, there)}
        else:
            new = {}; put = table[sides[0][0]][1]
            for k in sides[0]: add(k, *nexts[k], swap, new)
            assert all((new[k][0] + put, new[k][1] + put, *new[k][2:]) == table[k] for k in sides[0])
            entries = {k: table[j] for s in sides for k, j in zip(s, sides[0])}
    elif sides:                                     # the last stages have room for one; the nearest is needed at half its size only
        assert len(sides) == 1 or sides[0] == sides[1]
        for k in sides[0][1:]:
            out.extend(b"\0" * (-len(out) % 32)); base, (a, la, w, hh) = len(out), info[k]; s, z = boards[k]; out.extend(t[s:s + z]); table[k] = (base + a, base + la, w, hh)
        a, la, w, hh = table[sides[0][1]]; table[sides[0][0]] = (a, la, w | 0x1000, hh)
    out.extend(b"\0" * (-len(out) % 32))
    head = struct.pack(">III", len(table), 0, len(out)) + b"".join(struct.pack(">IIHH", *e) for e in table)
    head = head.ljust((len(head) + 31) & ~31, b"\0"); head = head[:4] + struct.pack(">I", len(head)) + head[8:]
    board = b"".join(struct.pack(">6I", *(v for i, new in enumerate((e[0], e[1], e[2] << 16 | e[3])) for v in (12 + 12 * k + 4 * i, new))) for k, e in entries.items())
    board += struct.pack(">3I", 0, len(head) + put, len(swap)) + swap       # {where in this file, the new number} up to a zero, then where the picture goes, its bytes, the picture
    print("stage", n, "pictures", len(keep), "of", len(info), "halved", len(halved), "bytes", len(out), "of", room)
    assert len(out) <= room
    open(f"{GEN}/PAIR{n:02d}.BIN", "wb").write((head + bytes(out) + place_signs() + board).ljust(2048, b"\0"))


if __name__ == "__main__":
    if sys.argv[4:] in ([], ["cars"]):
        sizes = [car(k) for k in range(8)]; print("cars", sizes)
        print("room for scenery", VRAM - 2 * max(s for s, _ in sizes))
    if sys.argv[4:] == ["cars"]: sys.exit()
    room = VRAM - 2 * max(struct.unpack(">I", open(f"{GEN}/DUO{k}.BIN", "rb").read(4))[0] for k in range(8)) - SIGNS
    for n in STAGES: stage(n, room)
