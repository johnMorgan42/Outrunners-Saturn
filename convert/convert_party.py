#!/usr/bin/env python3
"""Convert what the crew do at the party after the goal: every car has a scene for winning and one for any other place.

usage: convert_party.py orunners.zip TOOLSDIR OUTDIR
Writes OUTDIR/PARTY0.BIN to PARTY7.BIN. Needs OUTDIR/CARn.BIN: the pictures replace those of tumbling and of the rivals.
Also writes THROW0.BIN to THROW7.BIN in the same format: the crew running beside the car in a big crash, with the CRASH sign, and
their gesture when they gain a place. Those take the room of the spins and of the rivals turning hard, and give it back.

The arcade runs small scripts (table 0x14A20, routine 0x14846), one for each figure. They are played here, and what is
to be drawn is written down for every 30th of a second.
"""
import struct, sys
import numpy as np
import hills
from convert_car import rom, pixels, reduce15, OUT, FULL, crew, palette_word, frames as car_frames

FILE_LIMIT, THROW_LIMIT, AFTER, QUIET = 151552, 45056, 15, 255            # bytes; how long a scene stays when it is over; no sound
SOUND = {36: 6, 38: 12, 39: 14, 51: 11, 54: 17, 83: 7, 68: 29, 60: 30, 69: 31, 46: 32, 89: 33, 90: 34, 72: 35}      # arcade code: ours
DRIVE = 0x100                                           # with the sound: the road moves on
CAR = 255                                               # in place of a picture: the car as it stands there


def frames(m):
    """Ticks for each frame, [[(sprite, command, x, y)]] and what follows: (0,) stop, (1,) again, (2, model)"""
    p = rom.u32(0x34138 + 4 * m); ticks = rom.b[p]; p += 4; out = []
    while 0 < rom.u32(p) < 0x80000000:
        q = rom.u32(p); p += 4
        out.append([(rom.u16(q + 4 + 8 * j) // 3, rom.u16(q + 2 + 8 * j), rom.s16(q + 8 + 8 * j), rom.s16(q + 6 + 8 * j)) for j in range(rom.u16(q))])
    return ticks, out, (-rom.u32(p) & 0xFFFFFFFF, rom.u32(p + 4) & 0xFFFF)


class Figure:
    def __init__(self, script, words):
        self.at = self.mark = script; self.wait = 0; self.words = words
        self.x, self.y, self.z, self.scale, self.flip = 160, 222, 394, 256, 0
        self.model, self.frame, self.left, self.ticks = None, 0, 0, 0
        self.over = self.gone = self.hidden = self.drive = False; self.sound = None

    def show(self, model): self.model = model; self.frame = 0; self.left = self.ticks = frames(model)[0]

    def animate(self):
        if not self.ticks: return
        self.left -= 1
        if self.left > 0: return
        self.left = self.ticks; self.frame += 1
        _, f, (then, model) = frames(self.model)
        if self.frame < len(f): return
        if then == 0: self.frame -= 1; self.ticks = 0
        elif then == 1: self.frame = 0
        else: self.show(model); self.scale = 256

    def step(self):
        """One 30th of a second"""
        self.sound = None; self.drive = False
        if self.gone: return
        self.hidden = False
        while True:
            start = p = self.at; word = rom.u16(p); p += 2
            if word & 0x8000:                           # wait
                self.wait += 1
                if self.wait <= rom.u16(p): return
                self.wait = 0; self.at = p + 2; continue
            if word & 0x4000:                           # repeat the last step
                self.wait += 1
                if self.wait > rom.u16(p): self.wait = 0; self.at = p + 2
                else: self.at = self.mark
                continue
            self.mark = start
            if word & 0x2000: self.animate()
            for bit in range(12, -1, -1):
                if not word >> bit & 1: continue
                v = rom.s16(p); p += 2
                if bit == 12: self.frame = v
                elif bit == 11: self.x += v
                elif bit == 10: self.x = v
                elif bit == 9: self.y += v
                elif bit == 8: self.y = v
                elif bit == 7: self.scale += v
                elif bit == 6: self.scale = v
                elif bit == 5: self.z += v
                elif bit == 4: self.z = v
                elif bit == 3: self.show(v & 0xFFFF)
                elif bit == 2: self.words = v & 0xFFFF
                elif bit == 1: self.sound = v
                elif v == 0: self.over = True           # the scene has been played
                elif v == 1: self.gone = True
                elif v == 2: self.hidden = True     # and again when the step is repeated
                elif v == 3: self.flip ^= 1
                elif v == 4: self.drive = True          # the car drives on (0x4000 on 34 of the player)
                else: raise ValueError((hex(start), v))
            self.at = p; return


def scene(kind, lost, wide=0):
    """[(sound, [(picture key or CAR, flags, x, y, width, height)] back to front)], 30 a second"""
    table = rom.u32(0x14A20 + 4 * (2 * kind + lost)); own = [rom.u16(a + 2 * kind) for a in (0x9E1C, 0x9E2C, 0x9510)]
    figures = [Figure(rom.u32(table + 8 + 8 * i), own[i] if i < 3 else None) for i in range(rom.u32(table))]
    out, end, t, sound = [], None, 0, QUIET
    while end is None or t < end:
        for f in figures:
            f.step()
            if f.sound in SOUND: sound = SOUND[f.sound]
        drive = DRIVE * any(f.drive for f in figures)
        if end is None and any(f.over for f in figures): end = t + AFTER
        t += 1
        items = []
        # The arcade draws from the lowest depth to the highest, and at one depth the newest first. Beyond 415 nothing is shown.
        for n, f in sorted(enumerate(figures), key=lambda e: (e[1].z, -e[0])):
            if f.gone or f.hidden or not 0 <= f.z < 416: continue
            if f.model is None:
                if n == 2: items.append((CAR, sum(1 << k for k in (0, 1) if figures[k].model is None and not figures[k].gone), f.x - 160, f.y - 222, 0, 0))
                continue
            _, parts, _ = frames(f.model)
            for k, (i, cmd, x, y) in enumerate(parts[f.frame] if f.frame < len(parts) else ()):      # each part has colours of its own
                w, h = size(i); s = f.scale
                if s <= 0: continue
                dw, dh = max(1, w * s >> 8), max(1, h * s >> 8)
                if f.flip: x = -x
                left, top = f.x + (x * s >> 8) - (dw - 1) // 2, f.y + (y * s >> 8) - dh + 1
                pad = -w % 8 * s >> 8; turned = (cmd >> 6 & 1) ^ f.flip
                if left > 319 + wide or top > 223 or left + dw < -wide or top + dh < 0: continue
                items.append(((i, rom.u16(rom.u32(0x32BA4 + 4 * f.words) + 2 * k), cmd & 0x2334), 0x10 * turned, left - (pad if turned else 0), top, dw + pad, dh))
        out.append((sound | drive, items)); sound = QUIET
    return out


def size(i, seen={}):
    if i not in seen: seen[i] = rom.part(0x2234, i, 0x334, rom.palette(0)).size
    return seen[i]


def room_of(kind):
    """The car file, and where its section "crew" says that the room for the thrown crew begins and ends"""
    car = open(f"{OUT}/CAR{kind}.BIN", "rb").read(); h = struct.unpack(">12I", car[:48])
    return car, h, struct.unpack_from(">II", car, h[10] + 5 * 4)


def shrink15(v):
    """Half size: the mean of the solid ones of every four pixels."""
    v = np.pad(v, ((v.shape[0] & 1, 0), (0, v.shape[1] & 1)), constant_values=-1)
    q = np.stack([v[::2, ::2], v[::2, 1::2], v[1::2, ::2], v[1::2, 1::2]])
    solid, shadow = q >= 0, (q == -2).sum(0)
    n = solid.sum(0)
    c = sum(np.round(np.where(solid, q >> s & 31, 0).sum(0) / np.maximum(n, 1)).astype(int) << s for s in (0, 5, 10))
    out = np.where(n >= 2, c, np.where(shadow >= 2, -2, np.where(n + shadow >= 2, np.where(n > 0, c, -2), -1)))
    return np.pad(out, ((0, 0), (0, -out.shape[1] % 8)), constant_values=-1)


def halved(it, made):
    """A picture for split screen: half the size, and half the way from the middle and the top. made: {key: (pixels, 0, 0)}"""
    key, flags, x, y, w, h = it
    if key not in made: made[key] = shrink15(pixels(*key)), 0, 0
    full = size(key[0])[0]; full += -full % 8                       # its width before
    wide = max(1, round(w * made[key][0].shape[1] / full)); left = 160 + (x - 160) // 2
    if flags & 0x10: left += round(w / 2) - wide
    return key, flags, left, y // 2, wide, max(1, (h + 1) // 2)


def pictures(keys): return [reduce15(pixels(i, w, c)) for i, w, c in keys]


def pack(name, to, room, limit, keys, scenes, extra=lambda: b"", first=0, data=None, whole=0):
    """scenes: two lists of (sound, items). The first pictures are those of the second scene alone, or those of the
    car, which are never halved (whole). A picture without a colour table has a byte for each pixel. extra goes to the end."""
    data = data or pictures(keys); cost = [p.size // (2 if pal else 1) + 64 for p, pal in data]; small = set(); lists, index = {}, []
    for s in scenes:
        for sound, l in s:
            l = tuple((keys.index(k) if k != CAR else CAR, *rest) for k, *rest in l); index.append((lists.setdefault(l, len(lists)), sound))
    body, starts = b"", []
    for l in lists: starts.append(len(body)); body += struct.pack(">H", len(l)) + b"".join(struct.pack(">BBhhHH", *i) for i in l)
    base = 32 + 12 * len(keys); steps = base + len(body); tex_at = steps + 4 * len(index) + 31 & ~31; end = extra()
    room = min(room, limit - len(end) - tex_at)
    for i in sorted(range(len(keys)), key=lambda i: -cost[i]):                  # too much: the largest at half their size
        if sum(cost) > room and i >= whole: small.add(i); cost[i] = cost[i] // 4 + 48
    tex, info = bytearray(), b""; part = 0
    for n, (p, pal) in enumerate(data):
        if not pal:
            tex.extend(b"\0" * (-len(tex) % 32)); info += struct.pack(">IIHH", len(tex), 0, p.shape[1] | 0x2000, p.shape[0]); tex.extend(p.tobytes()); continue
        if n in small: p = p[::-2, ::2][::-1]; p = np.pad(p, ((0, 0), (0, -p.shape[1] % 8)))
        tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(np.array(pal).astype(">u2").tobytes())
        info += struct.pack(">IIHH", len(tex), la, p.shape[1], p.shape[0]); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
        if n == first - 1: part = len(tex) + 31 & ~31
    tex.extend(b"\0" * (-len(tex) % 32)); assert len(tex) <= room and len(keys) < CAR and max(map(len, lists)) < 60, (name, len(tex), room, len(keys), max(map(len, lists)))
    head = struct.pack(">8I", len(tex), to, tex_at, steps, len(scenes[0]), len(scenes[1]), tex_at + len(tex), part or len(end))
    out = head + info + body + b"".join(struct.pack(">HBB", (base + starts[l]) >> 1, s & 255, s >> 8) for l, s in index)
    out = (out.ljust(tex_at, b"\0") + bytes(tex) + end).ljust(2048, b"\0"); assert len(out) + 2047 & ~2047 <= limit, len(out)
    open(f"{OUT}/{name}.BIN", "wb").write(out)
    print(name, "pictures", len(keys), "halved", len(small), "bytes", len(tex), "of", room, "file", len(out), "steps", len(scenes[0]), len(scenes[1]), "at once", max(map(len, lists)))


def used(scenes): return list(dict.fromkeys(i[0] for s in scenes for _, l in s for i in l if i[0] != CAR))


# The arcade's car slides round and stops turned to the right: the 16th picture of each car, with its foot here (read from recordings)
PARKED = [(178, 229), (177, 228), (174, 228), (173, 229), (173, 226), (162, 237), (173, 224), (160, 230)]
def parked_picture(kind): return rom.u16(0x9DCC + 2 * kind) // 3 + 15


def parked(kind, car, colours_at):
    """The car as it is parked, empty, with a byte for each pixel and the colours of the car file, and the two in it, farther one first:
    [(pixels, colour table or None, left, top, width, height)]"""
    x, y = PARKED[kind]; i = parked_picture(kind)
    v = np.stack([pixels(i, palette_word(kind, k)) for k in range(4)], -1)
    cram = np.frombuffer(car, ">u2", 4 * 176, colours_at).reshape(4, 176).astype(int)
    rgb = lambda c: np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], -1)
    p = np.zeros(v.shape[:2], np.uint8); p[v[..., 0] == -2] = 0xFE; have = rgb(cram[:, 1:]).transpose(1, 0, 2)
    for c in np.unique(v[v[..., 0] >= 0], axis=0): p[(v == c).all(-1)] = 1 + ((have - rgb(c)[None]) ** 2).sum((1, 2)).argmin()
    w, h = size(i); out = [(p, None, x - (w - 1) // 2, y - h + 1, p.shape[1], h)]
    for v, left, top in crew(kind, (i, 0, x - 160, y - 222)):
        v = np.pad(v, ((0, 0), (0, -v.shape[1] % 8)), constant_values=-1)
        out.append((*reduce15(v), 160 + left, 222 + top, v.shape[1], v.shape[0]))
    assert len(out) == 3
    return out


def party(kind):
    car, h, _ = room_of(kind)
    first = struct.unpack_from(">II", car, h[1] + 12 * 6)[1]; room = FULL - first       # all the rest: the two in the car are among the pictures here
    p, pal = reduce15(pixels(4035, 0x16D0, 0x34)); assert p.shape == (46, 288)          # "Congratulations!", shown until the scene is copied
    title = np.array(pal).astype(">u2").tobytes() + (p[:, ::2] << 4 | p[:, 1::2]).tobytes()
    own = parked(kind, car, h[6])

    def stand(items):
        """With the pictures of the parked car in place of the car"""
        out = []
        for i in items:
            if i[0] != CAR: out.append(i); continue
            for n, (_, _, x, y, w, hh) in enumerate(own):
                if n == 0 or i[1] >> 2 - n & 1: out.append((("car", n), 0, x + i[2], y + i[3], w, hh))
        return out

    scenes = [[(sound, stand(l)) for sound, l in scene(kind, lost)] for lost in (0, 1)] + [[(QUIET, stand([(CAR, 3, 0, 0, 0, 0)]))]]
    others = sorted(k for k in used(scenes) if k[0] != "car")
    pack(f"PARTY{kind}", first, room, FILE_LIMIT, [("car", n) for n in range(3)] + others, scenes, lambda: title, 3, [o[:2] for o in own] + pictures(others), 3)


def item(i, cmd, words, x, y, more=0):
    """A picture whose foot is at x, y"""
    w, h = size(i); pad = -w % 8; turned = cmd >> 6 & 1
    return (i, words if words > 4095 else rom.u16(rom.u32(0x32BA4 + 4 * words)), cmd & 0x2334), 0x10 * turned | more, x - (w - 1) // 2 - (pad if turned else 0), y - h + 1, w + pad, h


def crash_scene(kind):
    people = [(rom.u16(a + 2 * kind), rom.u16(b + 2 * kind)) for a, b in ((0x1441E, 0x1443E), (0x1440E, 0x1442E))]     # model, colours
    run = [frames(m)[1] for m, _ in people]; sign = frames(47)[1]; crash = []
    for t in range(len(run[0])):                        # models with one frame for each 30th of a second, from 34 above the foot of the car
        l = [item(i, c, w, 160 + x, 188 + y) for f, (_, w) in zip(run, people) for i, c, x, y in f[t]] + [(CAR, 0, 0, 0, 0, 0)]
        if t < 30:                                      # the sign: one picture, larger and smaller
            (i, c, _, _), (w, h) = sign[t % 4][0], size(sign[t % 4][0][0]); w += -w % 8
            l.append((item(sign[0][0][0], c, 0x16C0, 0, 0)[0], 0, 158 - w // 2, 225 - h, w, h))
        crash.append((QUIET, l))
    return crash


def gesture_scene(kind):
    """When they gain a place; from where they sit, which the program adds. Flag 1: the driver. Also where that is, per side and frame."""
    gesture = []
    who = [(rom.u16(a + 2 * kind), rom.u16(w + 2 * kind), rom.s16(0x14360 + 2 * n), rom.s16(0x14380 + 2 * n), f)
           for a, w, n, f in ((0x1445E, 0x1443E, 8 + kind, 2), (0x1444E, 0x1442E, kind, 1)) if rom.u16(a + 2 * kind)]
    seated = 3 - sum(p[4] for p in who)
    for t in range(max((len(frames(m)[1]) for m, *_ in who), default=0)):
        l = [(CAR, seated, 0, 0, 0, 0)]
        for m, w, x0, y0, f in who:
            i, c, x, y = frames(m)[1][min(t, len(frames(m)[1]) - 1)][0]; l.append(item(i, c, w, x0 + x, y0 + y, f))
        gesture += [(QUIET, l)] * 2
    at = rom.u32(0x18D25C + 4 * kind); own = [f[0] - rom.u16(0x9DCC + 2 * kind) // 3 for f in car_frames(rom.u16(0x926C + 2 * kind))[:5]]
    return gesture, [[rom.s16(at + 16 * (n + 52 * flip) + 2 * k) for k in range(4)] for flip in (0, 1) for n in own]


def throw(kind):
    crash = crash_scene(kind); gesture, seats = gesture_scene(kind); seats = b"".join(struct.pack(">4b", *s) for s in seats)
    _, h, (place, end) = room_of(kind); a = used([gesture]); keys = a + [k for k in used([crash]) if k not in a]
    # HILLn.BIN lies where the pictures of the car were in work memory, with one place to unpack in, and behind it are those that THROWn.BIN covers (KEPT in main.c)
    size, slot = struct.unpack(">2I", open(f"{OUT}/HILL{kind}.BIN", "rb").read(8)); left = hills.CAR_END - h[11] - max(size + 2047 & ~2047, size + slot) & ~31
    pack(f"THROW{kind}", place, min(end - place, left), THROW_LIMIT, keys, [crash, gesture], lambda: seats, len(a))


if __name__ == "__main__":
    for k in range(8): party(k); throw(k)
