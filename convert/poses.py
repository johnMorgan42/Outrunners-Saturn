"""The two people who stand beside Virtua Formula once the gears are chosen: its driver, with the helmet under the arm, and a mechanic with the flag.
The arcade has no such pair for this car, and the 32X game's own figures are a few flat boxes, so these are modelled here from round shapes, in the
colours the same two have on the name entry's certificate (crew.py): white and blue for the driver, red, blue and green for the mechanic.

figure(DRIVER) gives rows x columns of 15-bit colours, -1 where nothing is. One unit is one dot; x to the right, y up from the ground, z towards the viewer."""
import numpy as np

SKIN, HAIR, WHITE, BLUE, NAVY, BLACK, RED, GREEN, VISOR, GOLD, DARK = range(11)
INK = (20, 18, 26)
TONE = {SKIN: ((104, 56, 44), (176, 104, 72), (228, 156, 108), (255, 206, 160)), HAIR: (INK, (104, 56, 44)), WHITE: ((92, 92, 128), (156, 160, 192), (212, 214, 232), (255, 255, 255)),
        BLUE: ((14, 20, 74), (28, 48, 150), (52, 88, 226)), BLACK: (INK, (70, 70, 84)), RED: ((120, 8, 16), (228, 24, 24))}      # each part's colours, dark to light: 15 in all, as in the arcade's drawings
OTHER = TONE | {WHITE: ((156, 160, 192), (255, 255, 255)), BLUE: TONE[BLUE][1:], GREEN: ((18, 98, 40), (46, 156, 66)), DARK: (INK, TONE[BLACK][1], (98, 98, 116))}      # the mechanic's, 15 as well
SAME = {VISOR: BLACK, GOLD: SKIN, NAVY: BLUE}
LAMP = np.array((-.5, .62, .6)) / np.linalg.norm((-.5, .62, .6))
FINE = 4                                                # rays for each dot, both ways


def limb(a, b, r, s=None):                              # a stick that gets thinner, from A to B
    a, b = np.array(a, float), np.array(b, float); d = b - a; s = r if s is None else s
    def f(p):
        t = np.clip((p - a) @ d / (d @ d), 0, 1); return np.linalg.norm(p - a - t[:, None] * d, axis=1) - (r + (s - r) * t)
    return f


def ball(c, r, tilt=0):                                 # an egg, turned in the picture
    c, r = np.array(c, float), np.array(r, float); k, n = np.cos(np.radians(tilt)), np.sin(np.radians(tilt))
    def f(p):
        q = p - c; q = np.stack([q[:, 0] * k + q[:, 1] * n, q[:, 1] * k - q[:, 0] * n, q[:, 2]], 1); l = np.linalg.norm(q / r, axis=1); m = np.linalg.norm(q / r ** 2, axis=1)
        return l * (l - 1) / np.maximum(m, 1e-6)
    return f


def box(c, r, edge=1, tilt=0):
    c, r = np.array(c, float), np.array(r, float) - edge; k, n = np.cos(np.radians(tilt)), np.sin(np.radians(tilt))
    def f(p):
        q = p - c; q = np.abs(np.stack([q[:, 0] * k + q[:, 1] * n, q[:, 1] * k - q[:, 0] * n, q[:, 2]], 1)) - r
        return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - edge
    return f


def melt(*parts, soft=3):                               # several that run into each other, like cloth
    def f(p):
        d = parts[0](p)
        for g in parts[1:]: e = g(p); h = np.clip(.5 + .5 * (e - d) / soft, 0, 1); d = e + (d - e) * h - soft * h * (1 - h)
        return d
    return f


def flag(p0, along, down, squares, wave):
    """A checked flag: a thin sheet from P0, with waves"""
    p0, along, down = (np.array(v, float) for v in (p0, along, down)); u, v = along / np.linalg.norm(along), down / np.linalg.norm(down)
    def place(p): q = p - p0; return q @ u, q @ v
    def f(p):
        a, b = place(p); z = p[:, 2] - p0[2] - wave * np.sin(a * .42 + b * .1)
        return np.maximum.reduce([np.abs(z) * .75 - .5, -a, a - np.linalg.norm(along), -b, b - np.linalg.norm(down)])
    def ink(p):
        a, b = place(p); n = squares; return np.where((np.floor(a * n / np.linalg.norm(along)) + np.floor(b * (n - 1) / np.linalg.norm(down))) % 2 == 0, WHITE, BLACK)
    return f, ink


def head(x, y, z=1, cap=None):
    """A face that looks a little to the left"""
    out = [(melt(ball((x, y, z), (5.4, 6.6, 5.8)), ball((x - .8, y - 4, z + 1.2), (3.6, 3.2, 3.8)), limb((x - 1.2, y - .4, z + 6), (x - 1.4, y - 2, z + 6.8), .8), soft=2), SKIN),
           (limb((x, y - 4, z - 1), (x, y - 12, z - 2), 3), SKIN), (ball((x + 5, y - .6, z - .5), (1.3, 2, 1.6)), SKIN),
           (limb((x - 4, y + .9, z + 5), (x + 2.2, y + .9, z + 5.4), .75), HAIR), (limb((x - 2.4, y - 4.1, z + 5.2), (x + .5, y - 4.1, z + 5.4), .5), HAIR)]
    if cap is None: out += [(melt(ball((x + .6, y + 3.8, z - 1.4), (6, 4.6, 6)), ball((x + 2.4, y + .5, z - 3), (4.6, 6, 4.6)), ball((x - 2.5, y + 5.8, z + 2), (4, 2, 3.4), -15)), HAIR)]
    else: out += [(ball((x + .3, y + 3.6, z - .6), (6.2, 5, 6.4)), cap), (ball((x - 2.4, y + 2.6, z + 6), (5, 1.1, 5)), cap), (ball((x + 2.6, y - 1, z - 3), (4, 4.5, 4.2)), HAIR)]
    return out


DRIVER = [*head(-1, 92),
          # overalls: white above, blue below, a belt; a red stripe across the chest
          (melt(ball((0, 74, 0), (12, 10, 7.4)), ball((0, 60, 0), (8.8, 11, 6.4)), limb((-11, 79.5, 0), (11, 79.5, 0), 4.6)), lambda p: np.where(np.abs(p[:, 1] - 72.5) < 1.9, RED, WHITE)),
          (limb((-4, 85, 0), (4, 85, 0), 3), BLUE),
          (melt(ball((0, 49, 0), (9.4, 7, 6.6)), limb((-5, 48, 0), (-9.5, 27, 2), 6, 4.6), limb((-9.5, 27, 2), (-11.5, 8, -1), 4.6, 3.8), limb((5, 48, 0), (8.5, 27, 3), 6, 4.6), limb((8.5, 27, 3), (11, 8, 0), 4.6, 3.8), soft=2), BLUE),
          (box((0, 54.6, 0), (9.2, 1.7, 6.8)), BLACK), (box((-.4, 54.6, 7), (1.8, 1.5, .8), .4), GOLD),
          (melt(limb((-11.5, 7, -1), (-12, 3.5, 0), 3.6), limb((-12, 2.6, 0), (-14.5, 2, 6), 3, 2.2), soft=1), BLACK), (melt(limb((11, 7, 0), (11.4, 3.5, 0), 3.6), limb((11.5, 2.6, 0), (14.5, 2, 6), 3, 2.2), soft=1), BLACK),
          # one hand on the hip
          (melt(limb((-13, 78.5, 0), (-23, 65, -2), 4.6, 3.8), limb((-23, 65, -2), (-13.5, 56.5, 4), 3.8, 3)), WHITE), (melt(ball((-11, 55.6, 5), (3.6, 2.4, 2.6)), limb((-12, 55, 6), (-8.6, 52.6, 6.6), 1.3)), BLACK),
          # the other arm round the helmet
          (melt(limb((13, 78.5, 0), (21.5, 65, -3), 4.6, 3.8), limb((21.5, 65, -3), (24.5, 55, 6), 3.8, 3)), WHITE), (melt(limb((24, 54.5, 8), (18.5, 51.5, 13.5), 2.2, 1.6), limb((25, 52, 8), (20.5, 49, 13), 1.8, 1.4), soft=1), BLACK),
          (melt(ball((16, 56.5, 6), (8, 8.2, 8)), ball((13.6, 51.8, 8.4), (6, 3.8, 6)), soft=2), lambda p: np.where((np.abs(p[:, 1] - 55.6 + (p[:, 0] - 14) * .12) < 2.5) & (p[:, 2] > 8) & (p[:, 0] < 21), VISOR, np.where(np.abs(p[:, 1] - 61.2) < 1.1, BLUE, RED)))]

_sheet, _ink = flag((9.5, 104, -3), (23, -3, 0), (-1, -17, 0), 5, 1.6)
MECHANIC = [*head(0, 89, cap=BLUE),
            (melt(ball((0, 71, 0), (12.4, 10, 7.6)), ball((0, 58, 0), (10, 11, 7)), limb((-11.5, 76.5, 0), (11.5, 76.5, 0), 4.8)), RED), (limb((-4, 82, 0), (4, 82, 0), 2.8), RED),
            (melt(box((0, 53, 1.4), (9.8, 11, 7), 3), box((0, 66, 3.4), (6.4, 7, 5.4), 2), soft=2), GREEN), (limb((-5.4, 71, 6.6), (-7, 81, 2), 1), GREEN), (limb((5.4, 71, 6.6), (7, 81, 2), 1), GREEN),
            (melt(ball((0, 47, -.6), (9.4, 7, 6.4)), limb((-5, 46, 0), (-8.5, 26, 2), 6, 4.8), limb((-8.5, 26, 2), (-10, 8, -1), 4.8, 4), limb((5, 46, 0), (8, 26, 3), 6, 4.8), limb((8, 26, 3), (10, 8, 0), 4.8, 4), soft=2), DARK),
            (melt(limb((-10, 5, -1), (-10.5, 3, 0), 3.6), limb((-10.5, 2.6, 0), (-13, 2, 6), 3, 2.2), soft=1), BLACK), (melt(limb((10, 5, 0), (10.4, 3, 0), 3.6), limb((10.5, 2.6, 0), (13, 2, 6), 3, 2.2), soft=1), BLACK),
            # a hand on the hip, sleeves rolled up
            (limb((-13.5, 75.5, 0), (-20, 67, -1.4), 4.9, 4.4), BLUE), (melt(limb((-20, 67, -1.4), (-24, 62, -2), 3.4, 3), limb((-24, 62, -2), (-14, 53, 4), 3, 2.4), soft=2), SKIN), (ball((-11.6, 52, 5.4), (3.6, 2.5, 2.6)), SKIN),
            # the other one holds the flag up
            (limb((13.5, 76, 0), (18.5, 69, 2), 4.9, 4.4), BLUE), (melt(limb((18.5, 69, 2), (21, 66, 2), 3.4, 3), limb((21, 66, 2), (14.5, 79, 6), 3, 2.4), soft=2), SKIN), (ball((13.8, 81, 6.4), (2.8, 3, 2.8)), SKIN),
            (limb((16, 72, 7), (9, 105, -3), .9), GOLD), (_sheet, _ink)]


def figure(parts, left=-29, right=35, tall=108):
    """Every ray goes straight on, towards -z"""
    w, h = (right - left) * FINE, tall * FINE; x, y = np.meshgrid(left + (np.arange(w) + .5) / FINE, tall - (np.arange(h) + .5) / FINE)
    p = np.stack([x.ravel(), y.ravel(), np.full(w * h, 22.)], 1); near = np.full(w * h, 1e9); live = np.arange(w * h); hit = np.zeros(w * h, bool)
    def field(q): return np.min([f(q) for f, _ in parts], 0)
    for _ in range(70):
        d = field(p[live]); p[live, 2] -= np.maximum(d, .01) * .8; hit[live[d < .03]] = True; live = live[(d >= .03) & (p[live, 2] > -16)]
        if not len(live): break
    q = p[hit]; all_ = np.array([f(q) for f, _ in parts]); which = all_.argmin(0); ink = np.zeros(len(q), int)
    for k, (_, c) in enumerate(parts):
        m = which == k; ink[m] = c(q[m]) if callable(c) else c
    e = .25; n = np.stack([field(q + e * a) - field(q - e * a) for a in np.eye(3)], 1); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    open_ = np.mean([np.clip(field(q + s * (n * .7 + LAMP * .3)) / s, 0, 1) for s in (2, 4, 7)], 0)       # darker in the folds
    sun = np.ones(len(q))                               # and where something is in the way of the light
    for s in (2.5, 4, 6, 9, 13, 18): sun = np.minimum(sun, np.clip(.5 + field(q + n * .6 + LAMP * s) * 1.2, 0, 1))
    fold = np.sin(q[:, 1] * .55 + q[:, 0] * .8 + 2 * np.sin(q[:, 0] * .23 + q[:, 1] * .16)) * .1 * np.isin(ink, (WHITE, BLUE, DARK, RED))
    sun = np.where(np.isin(ink, (SKIN, HAIR)), .45 + .55 * sun, sun); light = np.clip(n @ LAMP + fold, 0, 1) * sun; gloss = np.clip(n @ ((LAMP + (0, 0, 1)) / np.linalg.norm(LAMP + (0, 0, 1))), 0, 1) ** 28 * np.isin(ink, (VISOR, BLACK, GOLD))
    c = np.clip(.12 + .2 * open_ + .8 * light, 0, 1) * (.75 + .25 * open_) + .5 * gloss
    for a, b in SAME.items(): ink[ink == a] = b
    # to dots: each is of the part that fills most of it, in one of that part's colours; darker at an edge between two parts
    dot = np.arange(h * w).reshape(tall, FINE, right - left, FINE).swapaxes(1, 2).reshape(tall * (right - left), -1); back = np.zeros(h * w, int); back[dot.ravel()] = np.repeat(np.arange(len(dot)), FINE * FINE)
    at = back[hit]; many = np.zeros((len(dot), DARK + 1)); np.add.at(many, (at, ink), 1); most = many.argmax(1); mine = ink == most[at]
    shade = np.bincount(at[mine], c[mine], len(dot)) / np.maximum(np.bincount(at[mine], None, len(dot)), 1); size = tall, right - left
    solid = (many.sum(1) * 2 >= FINE * FINE).reshape(size); z = (np.bincount(at, q[:, 2], len(dot)) / np.maximum(many.sum(1), 1)).reshape(size); z = np.where(solid, z, -40)
    near4 = lambda a, fill: np.stack([np.roll(np.pad(a, 1, constant_values=fill), s, k)[1:-1, 1:-1] for s in (1, -1) for k in (0, 1)])
    shade = shade.reshape(size) * np.where((near4(z, -40).max(0) - z > 3) | ~near4(solid, False).all(0), .72, 1); most = most.reshape(size)
    mix = np.array([[-.5, .5], [.5, -.5]])[np.arange(tall)[:, None] % 2, np.arange(right - left)[None] % 2] * .05       # a little mixing where two colours meet
    out = np.full(size, -1); edges = {2: (.42,), 3: (.34, .62), 4: (.3, .5, .76)}
    for part, tones in (OTHER if parts is MECHANIC else TONE).items():
        m = solid & (most == part); k = np.searchsorted(edges[len(tones)], (shade + mix)[m]); r, g, b = (np.array(tones)[k] * 31 // 255).T; out[m] = r | g << 5 | b << 10
    rows, cols = np.nonzero(solid.any(1))[0], np.nonzero(solid.any(0))[0]; return out[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
