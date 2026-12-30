"""The people of Virtua Formula: the two mechanics of Virtua Racing Deluxe, who come from both sides, change the rear wheels and wave the car off.
The cartridge has them as models one after the other, 28 moments each, seen from where each man starts, and a table that says
which wheels and tools lie on the ground at each moment.

install(P, ...) gives convert_party.py the scenes of the ninth car. At the finish they do the whole change and cheer when it has won; otherwise they are
still at the wheels when the scene ends. In a big crash the driver, one of the same figures in blue and white, runs along as the arcade's crews do."""
import struct
import numpy as np
import formula, ninth

LEFT, RIGHT = (0x2A8ACC, 0x2AF66C), (0x2AF72E, 0x2B5FF6)
STEP = 4                                                # 30ths of a second for each moment
SUIT = {0x6D: 0x1F, 0x6E: 0x1C, 0x6F: 0x19, 0x70: 0x15, 0x69: 0x1E, 0x6A: 0x1B, 0x6B: 0x18, 0x6C: 0x14, 0x66: 0x34, 0x67: 0x31, 0x68: 0x2F}        # shirt and arms white, trousers blue


def people(rom, car):
    out = []
    for at, end in (LEFT, RIGHT):
        l = []
        while at < end:
            points, faces = formula.read(rom, at); l += [(points, faces)] if len(points) > 60 else []        # not the loose wheels; at += 4 + 6 * len(points)
            while struct.unpack_from(">H", rom, at)[0] >> 8 != 12:
                f = struct.unpack_from(">H", rom, at)[0]; at += 4 + 2 * ((2 if f >> 9 & 3 == 0 else 0) + (1 if f & 1 else 2)) + (6 if f & 32 else 0)
            at += 2
        out.append(l[1:])                               # the first one just stands at the origin
    return out


# Where the cartridge puts the man on the left and on the right of the car, seen from behind it (0x3c4e: x and -z, times 64). Its car stands 1215 further back.
PLACES, BACK = ((-41, 43), (48, 43)), 1215
LISTS = 0x15F2E, 0x160FE                                # {man, tool, new wheel, old wheel}, a row for each moment, the first one before he moves
OFF = (6, 18), (9, 17)                                  # from this moment until that one his wheel is not on the car


def around(rom, both):
    """The men, with what lies beside them, as they are around the car. Its front points the other way, as the models of the car look at us."""
    out = []
    for l, (x, z), rows in zip(both, PLACES, LISTS):
        out.append([])
        for m, (p, f) in enumerate(l):
            for at in struct.unpack_from(">3I", rom, rows + 16 * (m + 1) + 4):
                if at: q, g = formula.read(rom, at & 0xFFFFFF); f = f + [(a, b, tuple(k + len(p) for k in c), d) for a, b, c, d in g]; p = np.vstack([p, q])
            out[-1].append(((p + (64 * x, 0, BACK - 64 * z)) * (-1, 1, -1), f))
    return out


def install(C, P, cartridge, car, pose, picture_of):
    rom = open(cartridge, "rb").read(); both = people(rom, car); print("people", [len(l) for l in both]); K = ninth.KIND
    x, y = pose(15)[1:]; P.PARKED = dict(enumerate(P.PARKED)); P.PARKED[K] = 160 + x, 222 + y
    turn, tilt = formula.turn_of(15), formula.tilt_of(15); points, faces = car.turned(0); there = around(rom, both)
    look = dict(tilt=tilt, ground=0); rear = lambda c, side: points[c][:, 2].min() > 1000 and (points[c][:, 0] * (1 - 2 * side)).min() > 650
    def without(off):                                   # the car without the rear wheels of these sides
        f = [g for g in faces if g[3] is None or not any(rear(list(g[2]), s) for s in off)]
        return f, formula.draw(points, f, turn, size=(480, 240), **look)
    bare = {off: without(off) for off in ((), (0,), (0, 1))}

    def cut(v, dx=0, dy=0):
        """(key, left, top, w, h) on the screen, for what is drawn of v, seen from the middle of the view"""
        p, px, py = formula.cut(v, (v.shape[1] // 2, v.shape[0] // 2 + formula.FOOT)); h, w = p.shape
        return (picture_of(p), 0, 0x2234), 160 + px - (w - 1) // 2 + dx, 222 + py - h + 1 + dy, w, h

    def beside(person, off):
        """Only what the car does not hide"""
        p, f = person; n = len(points); left, alone = bare[off]
        v = formula.draw(np.vstack([points, p]), left + [(a, b, tuple(k + n for k in c), d) for a, b, c, d in f], turn, size=(480, 240), **look)
        return cut(np.where(v != alone, v, -1))
    off_at = lambda now: tuple(s for s in (0, 1) if OFF[s][0] <= now[s] < OFF[s][1])
    cars = {off: cut(v) for off, (_, v) in bare.items() if off}; shots = {}; item = lambda s: (s[0], 0, *s[1:])

    def moment(now):
        """Car and men: now is the moment of each"""
        off = off_at(now)
        for s in (0, 1):
            if (s, now[s], off) not in shots: shots[s, now[s], off] = beside(there[s][now[s]], off)
        return [item(cars[off]) if off else (P.CAR, 3, 0, 0, 0, 0)] + [item(shots[s, now[s], off]) for s in (0, 1)]

    def scene(kind, lost, wide=0, arcade=P.scene):
        if kind != K: return arcade(kind, lost, wide)
        n = len(both[0]); order = [list(range(n)), list(range(n))]
        if lost: order = [[*range(18), *[18, 19, 20, 21] * 5], [*range(19), *[19, 20, 21, 22] * 5]]
        else: order = [order[0] + [n - 3, n - 2, n - 1, n - 2] * 4, order[1] + [n - 3, n - 2] * 8]
        out = []
        for t in range(min(map(len, order)) * STEP): out.append((P.QUIET, moment([order[k][t // STEP] for k in (0, 1)])))
        return out
    P.scene = scene

    blue = lambda f: [(a, (SUIT.get(b >> 8, b >> 8)) << 8, c, d) for a, b, c, d in f]
    run = []
    for m in (0, 1, 2, 1):                              # the second man, who comes running
        p, f = both[1][m]; q = p - (p[:, 0].mean(), p[:, 1].min(), p[:, 2].mean())
        run.append(cut(formula.draw(q, blue(f), formula.about(1, 200), size=(160, 200), tilt=formula.TILT)))

    def crash_scene(kind, arcade=P.crash_scene):
        if kind != K: return arcade(kind)
        out = []
        for t, (sound, l) in enumerate(arcade(ninth.LIKE)):     # where the driver of the yellow car runs
            car_at = next(k for k, i in enumerate(l) if i[0] == P.CAR); left, top, w, h = l[0][2:]; mine = run[t // 3 % len(run)]
            # the arcade's two people are what comes before the car: there is only one seat here, so only one runs
            out.append((sound, [(mine[0], 0, left + w // 2 - mine[3] // 2, top + h - mine[4], mine[3], mine[4])] + l[car_at:]))
        return out

    def gesture_scene(kind, arcade=P.gesture_scene):
        if kind != K: return arcade(kind)
        return [(P.QUIET, [(P.CAR, 3, 0, 0, 0, 0)])] * 2, [[0, 0, 0, 0]] * 10
    P.crash_scene, P.gesture_scene = crash_scene, gesture_scene
    return shots, run
