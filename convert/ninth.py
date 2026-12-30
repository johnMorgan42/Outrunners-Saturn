"""Makes Virtua Formula the ninth car for the converters, as kind KIND, a number so large that its places in the arcade's tables lie behind the program (their
files are renamed to 8 afterwards): it is added to the arcade's tables as they are read.

    import ninth, convert_car as C;  ninth.install(C, "Virtua Racing Deluxe.bin")
After this convert_car.py, convert_party.py and convert_two.py treat kind KIND like the others. How it crashes is the yellow car's way (table
0x804A), with pictures of its own. How it drives is from the Mega Drive OutRunners, see gears(). One person sits in it, painted into the pictures, so the
two places of the crew hold a single dark pixel each."""
import struct
import numpy as np
from PIL import Image
import formula

KIND, LIKE = 0x100000, 0                                       # the yellow car's crashes, six gears and view (car_tilt 232)
SPRITES, DOT, LOOKS, ROOM = 0x5000, 0x5000 + 64, 0xFFF0, 0x1000000       # numbers that the arcade does not use
MODELS, SEATS = 0xF000, 0xE000


def install(C, cartridge):
    rom = C.rom; car = formula.Car(open(cartridge, "rb").read()); data, over = bytearray(), {}; drawn = {}
    u16, s16, u32, part = rom.u16, rom.s16, rom.u32, rom.part; base = u16(0x9DCC + 2 * LIKE) // 3

    def pose(n, look=0):
        if (n, look) not in drawn:
            v, x, y = formula.pose(car, n, look)
            if look:                                    # the colours change, never the outline
                w, x0, y0 = pose(n); a, b = np.full((400, 480), -1), np.full((400, 480), -1); put = lambda t, p, x, y: t.__setitem__(np.s_[300 + y - p.shape[0]:300 + y, 240 + x - (p.shape[1] - 1) // 2:240 + x - (p.shape[1] - 1) // 2 + p.shape[1]], p)
                put(a, v, x, y); put(b, w, x0, y0); a = np.where((b >= 0) & (a >= 0), a, b); left = 240 + x0 - (w.shape[1] - 1) // 2
                v, x, y = a[300 + y0 - w.shape[0]:300 + y0, left:left + w.shape[1]], x0, y0
            drawn[n, look] = v, x, y
        return drawn[n, look]

    extra = {}
    def few(limit):
        """All upright pictures share 175 sets of four colours (convert_car.shared()): mixed colours at the edges go to the nearest of the common ones"""
        split = lambda c: np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], -1)
        for n in range(48):
            for k in range(4): pose(n, k)
        c, n = np.unique(np.concatenate([drawn[p, k][0].ravel() for p in range(48) for k in range(4)]), return_counts=True); c, n = c[c >= 0], n[c >= 0]
        for many in range(120, 10, -6):
            keep = [int(n.argmax())]; far = lambda: ((split(c)[:, None] - split(c[keep])[None]) ** 2).sum(-1)
            while len(keep) < min(many, len(c)): keep.append(int((far().min(1) * np.sqrt(n)).argmax()))
            to = np.arange(32770); to[c] = c[keep][far().argmin(1)]; to[-1], to[-2] = -1, -2; new = {}
            for p in range(48):
                for k in range(4): v, x, y = drawn[p, k]; new[p, k] = to[v], x, y
            sets = {t for p in range(48) for t in map(tuple, np.stack([new[p, k][0] for k in range(4)], -1).reshape(-1, 4).tolist())}
            if len(sets) < limit: drawn.update(new); print("colours", many, "sets", len(sets)); return
        raise ValueError("too many colours")

    def put(b):
        data.extend(b"\0" * (-len(data) % 4)); a = ROOM + len(data); data.extend(b); return a

    def model(m, frames, like=None):                    # [(sprite, flags, x, y)] with one part each
        parts = [put(struct.pack("<HHHhh", 1, 0x2234 | flip << 6, 3 * i, y, x)) for i, flip, x, y in frames]
        over[0x34138 + 4 * m] = put((rom.b[u32(0x34138 + 4 * like):][:4] if like is not None else b"\2\0\0\0") + struct.pack(f"<{len(parts) + 2}I", *parts, 0xFFFFFFFF, 0))
        return m

    def sunk(n):                                        # how much lower on the screen than the arcade's cars it would stand, seen from higher up
        foot = lambda n: next(y for i, _, _, y in C.frames(u16(0x926C + 2 * LIKE) + (n >> 3)) if i == base + (min(n & 7, 4) | n & 56))
        return pose(n)[2] - pose(n & 7)[2] - foot(n) + foot(n & 7) if n < 48 else 0

    def mine(m, new):                                   # a model of the yellow car with these pictures
        out = []
        for i, flip, x, y in C.frames(m):
            _, x, y = pose(i - base); out.append((SPRITES + i - base, flip, -x if flip else x, y - sunk(i - base)))
        return model(new, out, m)

    def table(at, size, value): over[at + size * KIND] = value
    few(700)
    normal = u16(0x926C + 2 * LIKE); table(0x926C, 2, MODELS)
    for h in range(12): mine(normal + h, MODELS + h)    # from six heights: driving, and swinging at the start (hills.py)
    table(0x9DCC, 2, 3 * SPRITES)
    table(0x9510, 2, LOOKS)
    for k in range(4): over[0x32BA4 + 4 * (LOOKS + k)] = put(struct.pack("<H", k))
    # crashes
    old = u32(0x804A + 4 * LIKE); rows = bytearray(rom.b[old:old + 8 + 16 * 32]); new = {}
    for i in range(32):
        m, = struct.unpack_from("<H", rows, 8 + 16 * i); new.setdefault(m, MODELS + 12 + len(new)); struct.pack_into("<H", rows, 8 + 16 * i, new[m])
    for m, k in new.items(): mine(m, k)
    table(0x804A, 4, put(rows))
    # places in the car: two for people, then the left and right rear wheel on the road
    seats = b""
    for flip in (0, 1):
        for n in range(52):
            turn = formula.turn_of(n); tilt = formula.tilt_of(n); _, px, py = pose(n); at = []; py -= sunk(n)
            for x in (-820, 820):
                q = np.array((-x if not flip else x, 60, 1330.)) @ turn.T @ formula.about(0, -tilt).T; q[2] += formula.FAR
                at.append((formula.FOCUS * q[0] / q[2] * (-1 if flip else 1), -formula.FOCUS * q[1] / q[2] - formula.FOOT - sunk(n)))
            at.sort(); px = -px if flip else px
            seats += struct.pack("<8h", 1, -24 + py, 0, -24 + py, *(int(round(c)) for p in at for c in (p[0] - 0 * px, p[1])))
    table(C.CREW_AT, 4, put(seats))
    for t, w, k in ((0x9DFC, 0x9E2C, 0), (0x9DEC, 0x9E1C, 200)):
        table(t, 2, SEATS + k); table(w, 2, LOOKS)
        for n in range(104): model(SEATS + k + n, [(DOT, 0, 0, 0)] * 4)
    gears(rom, put, table, u16, s16, u32)

    first = len(rom.b); rom.b = bytes(rom.b) + b"\0" * (ROOM - first) + bytes(data)
    rom.u16 = lambda a: over[a] if a in over else u16(a); rom.u32 = lambda a: over[a] if a in over else u32(a)
    rom.s16 = lambda a: (over[a] ^ 0x8000) - 0x8000 if a in over else s16(a)

    def picture(cmd, i, word, pal):
        if not SPRITES <= i <= DOT + len(extra): return part(cmd, i, word, pal)
        v = np.array([[0]]) if i == DOT else extra[i] if i > DOT else pose(i - SPRITES, word & 3)[0]
        rgb = np.stack([v & 31, v >> 5 & 31, v >> 10 & 31], -1) * 255 // 31; rgb[v < 0] = 0
        im = Image.fromarray(np.dstack([rgb, np.where(v == -1, 0, np.where(v == -2, 110, 255))]).astype(np.uint8), "RGBA")
        return im.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if cmd & 0x40 else im
    rom.part = picture
    C.SWAY[str(KIND)] = C.SWAY[str(LIKE)]
    def picture_of(v):                                  # a picture of its own, as a sprite number
        extra[DOT + 1 + len(extra)] = v; return DOT + len(extra)
    return car, pose, picture_of


def gears(rom, put, table, u16, s16, u32):
    """Timed in the Mega Drive game on the opening straight: it gains speed evenly up to three quarters of the top speed of the yellow car, in 5 s
    where that one takes 8, and ends 4 % faster. The pull that does this here, against the drag in net_force() of main.c:"""
    speed = [0, 40, 64, 128, 192, 208, 232, 252, 256]; pull = [21000, 19700, 20450, 26550, 34500, 34900, 34800, 35200, 35300]
    auto = lambda v: float(np.interp(v, speed, pull))
    exact = lambda v, f: max(0, round((f - 692 + v * v / 256) / 0.992))         # they were found with an older net_force(), a little off the arcade's
    def curve(p):
        out = []
        while s16(p) >= 0: out.append((u16(p), u16(p + 2))); p += 4
        return out, p + 4
    own, _ = curve(u32(0xB0C0 + 8 * LIKE)); more = lambda v: auto(v) / np.interp(v, *zip(*own))
    for manual in (0, 1):
        q = u32(0xB04C + 8 * LIKE + 4 * manual); n = rom.b[q] + 1; ratios = list(rom.b[q + 1:q + 1 + n]); ratios[-1] = 255; p = u32(0xB0C0 + 8 * LIKE + 4 * manual); body = b""
        for g in range(n):
            pts, p = curve(p)
            if not manual: pts = list(zip(speed, pull))
            else: pts = [(v, int(np.interp(v, *zip(*pts)) * more(v))) for v in sorted({v for v, _ in pts} | set(speed))]
            body += b"".join(struct.pack("<HH", v, min(exact(v, f), 65535)) for v, f in pts) + b"\xff\xff\0\0"
        if manual and n > 1: ratios[-2] = 245
        for t, d in ((0xB04C, bytes([n - 1, *ratios])), (0xB0C0, body)): table(t + 4 * manual, 8, put(d))
    grip = bytearray(rom.b[u32(0xADCC + 4 * LIKE):][:32]); struct.pack_into("<3I", grip, 12, 512, 480, 420); table(0xADCC, 4, put(grip))
