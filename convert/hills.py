"""The player's car from six heights, as in the arcade (0x78D3): the more steeply the camera looks down on the road under the car, the more is seen of
the car's top. Used by convert_car.py, convert_two.py and convert_formula.py, which write

HILLn.BIN  the player's car, and HALFn.BIN the same at half size for split screen: all pictures packed, see pack(). They lie in work memory, and
           main.c unpacks only the one it shows into picture memory (hill()).
MATEn.BIN  the other player's car in link play: straight, turning and turning hard from each height, with 14 colours. In picture memory all the time.

HILLn.BIN and HALFn.BIN: {u32 bytes of the file, u32 bytes of a place in picture memory}, then 33 poses: hard turn ... straight for each height, then the
three still harder turns of a car that swings at the start, from the height on a level road. Each pose: {u32 where the car is packed, u32 where
its crew is for each side it turns to; u16 width, height; s8 x, y of its foot; s8 the wheels, x and y of each, for each side; s8 where the crew sit, for
each side; u8 how many bytes / 32 the crew are, for each side; for each side and four moments the two in the car, farther one first {u16 place / 8, u8 width, height, s8 x, y}}."""
import struct
import numpy as np

TILT = (232, 240, 272, 272, 272, 256, 400, 320)             # how far the view looks down behind each car (car_tilt in main.c)
HEIGHTS, POSES = 6, 33
MATE_ROOM = 38400, 20288
CAR_END, DUO_ROOM = 0x2E000, 0x10000                        # of memory for a car file in main.c: up to LINK_MEM, and between two DUO_MEM


def flat(kind): return ((TILT[kind] if kind < 8 else 232) - 176) // 48                 # which height, on a level road


def squeeze(b):
    """Packed: a byte of flags, lowest first, for eight items: 0 a byte as it is, 1 two bytes: 4 bits length - 3 (15: another byte, to be added), 12 bits
    how far back - 1. Not the shortest there is, but near it: only the last 40 likely places are tried."""
    n = len(b); last = {}; found = [[] for _ in range(n)]
    for i in range(n - 2):
        best = 2; most = min(273, n - i); near = last.setdefault(b[i:i + 3], [])
        for p in reversed(near[-40:]):
            if i - p > 4096: break
            if best < most and b[p + best] != b[i + best]: continue
            m = 3
            while m + 16 <= most and b[p + m:p + m + 16] == b[i + m:i + m + 16]: m += 16
            while m < most and b[p + m] == b[i + m]: m += 1
            if m > best:
                best = m; found[i].append((m, i - p))
                if m > 40: break
        near.append(i)
    cost, step = [0] * (n + 1), [None] * n
    for i in range(n - 1, -1, -1):
        cost[i], step[i] = cost[i + 1] + 9, (1, 0); low = 3
        for m, d in found[i]:
            for l in range(low, m + 1):
                c = cost[i + l] + (17 if l < 18 else 25)
                if c < cost[i]: cost[i], step[i] = c, (l, d)
            low = m + 1
    out, i, at, bit = bytearray(), 0, 0, 8
    while i < n:
        if bit == 8: at, bit = len(out), 0; out.append(0)
        l, d = step[i]
        if d:
            out[at] |= 1 << bit; k = min(l - 3, 15); out += bytes([k << 4 | d - 1 >> 8, d - 1 & 255])
            if k == 15: out.append(l - 18)
        else: out.append(b[i])
        bit += 1; i += l
    assert loosen(bytes(out), n) == b
    return bytes(out)


def loosen(s, n):
    out, i, bit = bytearray(), 0, 8
    while len(out) < n:
        if bit == 8: flags, bit = s[i], 0; i += 1
        if flags >> bit & 1:
            l, d = (s[i] >> 4) + 3, ((s[i] & 15) << 8 | s[i + 1]) + 1; i += 2
            if l == 18: l += s[i]; i += 1
            for _ in range(l): out.append(out[-d])
        else: out.append(s[i]); i += 1
        bit += 1
    return bytes(out)


def poses(C, kind):
    """[(sprite, frame as in frames())] of the 33"""
    m, h = C.rom.u16(0x926C + 2 * kind), flat(kind); out = [f for k in range(HEIGHTS) for f in C.frames(m + k)[:5]]
    straight = out[5 * h + 4]; swing = {i: (x, y) for i, flip, x, y in C.frames(m + 6 + h) if not flip}
    return out + [(straight[0] + k, 0, *swing.get(straight[0] + k, out[5 * h][2:])) for k in (5, 6, 7)]


MADE = {}
def pack(C, kind, name, *more):
    """The bytes of a place in picture memory. A second call for the same file has nothing to do"""
    if name not in MADE: MADE[name] = write(C, kind, name, *more)
    return MADE[name]


def write(C, kind, name, car, rider, moments, half, room):
    """car(frame): (bytes in picture memory, width, height); rider(pixels, flip, frame, x, y): (colours and pixels, width, height, x, y)"""
    data, place, table, have, most = bytearray(), {}, [], {}, 0

    def put(b):
        if b not in place: place[b] = 8 + POSES * 132 + len(data); data.extend(squeeze(b))
        return place[b]

    for f in poses(C, kind):
        body, w, h = car(f); body += b"\0" * (-len(body) % 32); crews, riders = [], b""; wheels = b""; seats = b""; sizes = b""
        for flip in (0, 1):
            x0 = -f[2] if flip else f[2]; tex, seen, cells = bytearray(), {}, []
            for anim in moments:
                two = C.crew(kind, (f[0], flip, x0, f[3]), anim); assert len(two) == 2, (kind, f)
                for v, x, y in two:
                    b, rw, rh, x, y = rider(v, flip, f, x, y)
                    if b not in seen: seen[b] = len(body) + len(tex) + 32; tex.extend(b); tex.extend(b"\0" * (-len(tex) % 32))
                    cells.append(struct.pack(">HBBbb", seen[b] >> 3, rw, rh, x, y))
            crews.append(put(bytes(tex))); sizes += bytes([len(tex) >> 5]); most = max(most, len(body) + len(tex)); riders += b"".join(cells).ljust(48, b"\0")
            at = C.rom.u32(C.CREW_AT + 4 * kind) + 16 * (f[0] - C.rom.u16(0x9DCC + 2 * kind) // 3 + 52 * flip); s = [C.rom.s16(at + 2 * k) for k in range(8)]
            seats += struct.pack(">4b", *(k // 2 if half else k for k in s[:4])); wheels += struct.pack(">4b", *(k // 2 if half else k for k in s[4:]))
        table.append(struct.pack(">3I2H2b", put(body), *crews, w, h, f[2], f[3]) + wheels + seats + sizes + riders)
    most = most + 31 & ~31; size = 8 + POSES * 132 + len(data) + 3 & ~3
    out = (struct.pack(">2I", size, most) + b"".join(table) + bytes(data)).ljust(2048, b"\0"); assert all(len(t) == 132 for t in table)
    assert (len(out) + 2047 & ~2047) <= room and size + most <= room, (name, len(out), most, room)       # and one place more, to unpack it there
    open(f"{C.OUT}/{name}.BIN", "wb").write(out); print(name, "bytes", len(out), "of", room, "a place", most)
    return most


def mate(C, kind, name=None):
    """MATEn.BIN: {u32 bytes of the straight and turning ones, u32 bytes of those that turn hard}, for each height the three as in the list of pictures of a car file
    (places from the beginning of their part), the three as rivals {u8 -, u8 0, s8 x, y}, then the pictures. main.c puts them in place of the rivals, and there
    is no more room than theirs (MATE_ROOM, measured from the car files): of the largest cars the highest views are left out, and the next one below stands for them."""
    for heights in range(HEIGHTS, 0, -1):
        parts, info, views = (bytearray(), bytearray()), [], []
        for h in range(heights):
            for turn, view in enumerate((4, 2, 0)):
                f = C.frames(C.rom.u16(0x926C + 2 * kind) + h)[view]; assert not f[1]; tex = parts[turn == 2]
                p, pal, lit = C.reduce_lit(*(C.with_crew(kind, f[0], C.pixels(f[0], C.palette_word(kind, look))) for look in (0, 2)))
                tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(C.be16(pal + lit)); info.append(struct.pack(">IIHH", len(tex), la, p.shape[1], p.shape[0]))
                views.append(struct.pack(">BBbb", 0, 0, f[2], f[3])); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
        for t in parts: t.extend(b"\0" * (-len(t) % 32))
        if len(parts[0]) <= MATE_ROOM[0] and len(parts[1]) <= MATE_ROOM[1]: break
    info += info[-3:] * (HEIGHTS - heights); views += views[-3:] * (HEIGHTS - heights)
    out = struct.pack(">2I", *map(len, parts)) + b"".join(info) + b"".join(views) + bytes(parts[0] + parts[1])
    open(f"{C.OUT}/{name or f'MATE{kind}'}.BIN", "wb").write(out.ljust(2048, b"\0")); print(f"MATE{kind}", "heights", heights, "bytes", len(parts[0]), len(parts[1]))


def check_mate(car):
    """That a car file has the room for it"""
    h = struct.unpack(">12I", car[:48]); info = lambda n: struct.unpack_from(">IIHH", car, h[1] + 12 * car[h[8] + 4 * n]); a, b, c = info(0)[1], info(2)[1], info(20)
    assert b - a >= MATE_ROOM[0] and c[0] + c[2] * c[3] // 2 - b >= MATE_ROOM[1], (b - a, c[0] + c[2] * c[3] // 2 - b)
