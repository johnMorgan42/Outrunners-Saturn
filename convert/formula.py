#!/usr/bin/env python3
"""Virtua Formula: the 3D car of Virtua Racing Deluxe (32X) drawn in the poses of an arcade car.

The cartridge holds 645 models one after another. Each is: number of points, the same or less again, the points (x, y, z as
16-bit words, millimetres, y up, nose at -z), then faces until a word 0x0Cxx:
    word   bits 9-10: how it joins on: 0 new, 1 = on corners 3, 1 of the last one, 2 = on 3, 2, 3 = on 2, 1; bit 5: a normal follows;
           bit 2: seen from both sides; bit 0: three corners, not four
    word   colour in the high byte; low bit: mixed with the next colour
    words  new corners, times 16;  3 words: the normal, 0x4000 = 1, for faces that are lit (the tyres)
pose(n) gives picture n in the arcade's order (0 to 7 straight to turned, 8 steps further for each step the view is higher, 48 to 51 a
spin, 52 to 63 a somersault), in the form convert_car.py works with: colours 0 to 0x7FFF, -1 clear; and where its foot is."""
import os, struct
import numpy as np

CAR, CAR_POINTS = 0x2BDAE6, 281                             # the one of the car selection, with its wheels
FOCUS, FAR, TILT = 813, 21480, 8.7                          # the arcade's view, worked out from its pictures of the yellow car
HERE = os.path.dirname(os.path.abspath(__file__))
PLACES = [(122478, 58), (120636, 38), (119164, 160)]           # its 256 colours as in a race: where in the cartridge, in words, and how many
COLOURS = np.concatenate([np.fromfile(os.environ["VIRTUA_RACING"], ">u2", n, offset=2 * at) for at, n in PLACES]).tolist() + [11 | 1 << 5 | 1 << 10, 31 | 7 << 5 | 5 << 10]       # then the red light off and on
RGB = np.array([(c & 31, c >> 5 & 31, c >> 10 & 31) for c in COLOURS], float)
YAW = [0, 2.4, 4.8, 7.3, 9.7, 12.1, 14.5, 17] + [54, 91, 130, 166]
FLIP = [(22, 15), (50, 30), (76, 33), (100, 33), (130, 33), (160, 34), (195, 35), (232, 37), (256, 35), (281, 28), (312, 12), (343, 14)]   # over its nose, and to the side
MIDDLE = 480                                                # the height it turns over about


def read(rom, at):
    n, _ = struct.unpack_from(">HH", rom, at)
    points = np.frombuffer(rom, ">i2", 3 * n, at + 4).reshape(-1, 3).astype(float); p = at + 4 + 6 * n; s, faces = [0] * 4, []
    word = lambda: struct.unpack_from(">H", rom, p)[0]
    while word() >> 8 != 12:
        flags, colour = struct.unpack_from(">HH", rom, p); p += 4; join = flags >> 9 & 3
        if join == 1: s[1] = s[3]
        elif join == 2: s[0], s[1] = s[3], s[2]
        elif join == 3: s[0] = s[2]
        for k in ([0, 1] if not join else []) + ([2] if flags & 1 else [2, 3]): s[k] = word() >> 4; p += 2
        if flags & 1: s[3] = s[2]
        normal = None
        if flags & 32: normal = np.array(struct.unpack_from(">3h", rom, p)) / 16384; p += 6
        faces.append((flags, colour, tuple(s), normal))
    return points, faces


def about(axis, degrees):
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees)); m = np.eye(3); a, b = [(1, 2), (2, 0), (0, 1)][axis]
    m[a, a] = m[b, b] = c; m[a, b] = -s; m[b, a] = s
    return m


def wheels(points, faces):
    """Points of each wheel: joined faces that have a normal"""
    group = {}
    for _, _, c, normal in faces:
        if normal is None: continue
        g = set(c)
        for k in c: g |= group.get(k, set())
        for k in g: group[k] = g
    out = {id(g): sorted(g) for g in group.values()}
    return [w for w in out.values() if len(w) >= 8]


class Car:
    def __init__(self, rom, at=CAR):
        self.points, self.faces = read(rom, at)
        self.wheels = wheels(self.points, self.faces); self.arms(); self.light()

    def add(self, corners, colour, flags=4):
        n = len(self.points); self.points = np.vstack([self.points, corners]); self.faces.append((flags, colour << 8, (n, n + 1, n + 2, n + 3), None))

    def arms(self):
        """Arms that hold the wheels. The 32X game has them as lines so thin that they vanish at this size, and only from above."""
        for w in self.wheels:
            x, y, z = (self.points[w].min(0) + self.points[w].max(0)) / 2; side = np.sign(x)
            for dz in (-260, 260):
                a, b = np.array((side * 210, y + 20, z + dz)), np.array((x - side * 60, y, z))
                for t in ((0, 0, 34), (0, 26, 0)): self.add([a - t, b - t, b + t, a + t], 6)

    def light(self):
        """The red light at the back, which the 32X game has not: it stands in for brake lights"""
        z = self.points[:, 2].max() + 5; self.lamp = len(self.faces); self.add([(-75, 250, z), (75, 250, z), (75, 370, z), (-75, 370, z)], len(COLOURS) - 2)

    def turned(self, look):
        """Points and faces with the wheels a little further round (1), or the red light at the back on (2)"""
        points = self.points.copy(); faces = list(self.faces)
        if look & 1:
            for w in self.wheels:
                mid = (points[w].min(0) + points[w].max(0)) / 2; points[w] = (points[w] - mid) @ about(0, 22.5).T + mid
        if look & 2: f = faces[self.lamp]; faces[self.lamp] = f[0], len(COLOURS) - 1 << 8, *f[2:]
        return points, faces


def draw(points, faces, turn, focus=FOCUS, far=FAR, tilt=TILT, size=(320, 240), ground=None, light=False, fine=4, pivot=0.0, sun=(-.3, .8, -.5)):
    """Picture around the middle (size / 2): (15-bit colours with -1 and -2, columns and rows left of and above the middle). turn: 3 x 3."""
    w, h = size; W, H = w * fine, h * fine; view = about(0, -tilt)
    put = lambda p: ((q := p @ view.T + (0, 0, far)), (w / 2 + focus * q[:, 0] / q[:, 2]) * fine, (h / 2 - focus * q[:, 1] / q[:, 2]) * fine)
    p = (points - (0, pivot, 0)) @ turn.T + (0, pivot, 0); q, sx, sy = put(p); near = 1 / q[:, 2]
    depth = np.zeros((H, W)); ink = np.zeros((H, W, 3), np.float32); solid = np.zeros((H, W), bool); dark = np.zeros((H, W), bool)
    lamp = np.array(sun) / np.linalg.norm(sun); xs, ys = np.arange(W) + .5, np.arange(H) + .5

    def fill(X, Y, K, then):
        d = (X[1] - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (Y[1] - Y[0])
        if abs(d) < 1e-9: return
        x0, x1 = max(0, int(X.min())), min(W, int(X.max()) + 2); y0, y1 = max(0, int(Y.min())), min(H, int(Y.max()) + 2)
        if x0 >= x1 or y0 >= y1: return
        gx, gy = xs[None, x0:x1], ys[y0:y1, None]
        b = ((gx - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (gy - Y[0])) / d; c = ((X[1] - X[0]) * (gy - Y[0]) - (gx - X[0]) * (Y[1] - Y[0])) / d
        then(np.s_[y0:y1, x0:x1], (b >= 0) & (c >= 0) & (b + c <= 1), K[0] + b * (K[1] - K[0]) + c * (K[2] - K[0]))

    if ground is not None:                                  # the shadow on the road, a little to the right as in the arcade
        flat = p.copy(); flat[:, 0] += flat[:, 1] * .25; flat[:, 1] = 0; _, fx, fy = put(flat)
        def shade(s, m, _): dark[s] |= m
        for _, _, c, _ in faces:
            for t in ([c[0], c[1], c[2]], [c[0], c[2], c[3]]): fill(fx[t], fy[t], near[t], shade)
    for flags, colour, c, normal in faces:
        c = list(dict.fromkeys(c)); X, Y = sx[c], sy[c]
        away = not flags & 4 and np.sum(X * np.roll(Y, -1) - np.roll(X, -1) * Y) >= 0       # the wings are thin and have one side only
        k = colour >> 8; tone = (RGB[k] + RGB[min(k + 1, len(RGB) - 1)]) / 2 if colour & 1 else RGB[k]
        if normal is not None and k > 12: k += 3
        if normal is not None: tone = np.full(3, min(31, k - 2 + (13 if k > 12 else 7) * max(0, normal @ turn.T @ lamp)))
        if away: tone = tone * .55
        def paint(s, m, z):
            if away: z = z * .997
            m = m & (z > depth[s] * 1.0004); depth[s][m] = z[m]; ink[s][m] = tone; solid[s][m] = True
        for a in range(1, len(c) - 1): fill(X[[0, a, a + 1]], Y[[0, a, a + 1]], near[[c[0], c[a], c[a + 1]]], paint)
    less = lambda a: a.reshape(h, fine, w, fine, -1).sum((1, 3))
    n = less(solid)[..., 0]; mean = less(ink * solid[..., None]) / np.maximum(n, 1)[..., None]
    v = np.where(less(dark | solid)[..., 0] * 2 >= fine * fine, 0, -1); c = (mean + .5).astype(int)          # solid black, as below the other cars
    return np.where(n * 5 >= fine * fine * 2, c[..., 0] | c[..., 1] << 5 | c[..., 2] << 10, v)


def cut(v, mid):
    """What is drawn of v, and where its foot is seen from mid, as frames() gives it: x of the middle column, y of the last row"""
    rows, cols = np.nonzero((v != -1).any(1))[0], np.nonzero((v != -1).any(0))[0]
    y0, y1, x0, x1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1; p = v[y0:y1, x0:x1]
    p = np.pad(p, ((0, 0), (0, -p.shape[1] % 8)), constant_values=-1)
    return p, int(x0 + (p.shape[1] - 1) // 2 - mid[0]), int(y1 - 1 - mid[1])


HOME = about(1, 180)                                        # seen from behind
STEP = 3                                                    # degrees from one height to the next, so that the car grows as the arcade's do (45 rows to 71)
FOOT = 8                                                    # rows from the middle of the view down to the arcade's zero, see cut()


def turn_of(n):
    if n >= 52: return about(2, -FLIP[n - 52][1]) @ about(0, FLIP[n - 52][0]) @ HOME
    return about(1, -(YAW[n & 7] if n < 48 else YAW[n - 40])) @ HOME


def tilt_of(n): return TILT + (STEP * (n >> 3) if n < 48 else 0)


def pose(car, n, look=0, tilt=None, **more):
    """tilt: another height to look from than the arcade's for this picture"""
    points, faces = car.turned(look)
    if tilt is None: tilt = tilt_of(n)
    v = draw(points, faces, turn_of(n), tilt=tilt, ground=None if n >= 52 else 0, pivot=MIDDLE if n >= 52 else 0, **more)
    h, w = v.shape
    return cut(v, (w // 2, h // 2 + FOOT))
