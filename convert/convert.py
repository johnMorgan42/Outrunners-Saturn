#!/usr/bin/env python3
"""Convert one OutRunners stage to a Saturn stage file.

usage: convert.py orunners.zip TOOLSDIR REFDIR OUTDIR STAGE
Needs OUTDIR/CAR0.BIN to CAR7.BIN from convert_car.py.
Writes OUTDIR/STAGEnn.BIN and STAGEnn.TEX, plus common.bin files (sine table, font) for the program.
TOOLSDIR holds extract_orunners.py and render_world.py.
REFDIR holds the background layouts captured from the arcade game running in
MAME (vramN.bin, palN.bin per stage); NOTES.md says how.
"""
import math, os, struct, sys
sys.path.insert(0, sys.argv[2])
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import render_world as W
from extract_orunners import load, tile_pixels
from convert_car import reduce15

if "VIEWS" not in os.environ:                       # as many slopes of the traffic as fit without coarser pictures elsewhere
    import subprocess
    def attempt(v):
        r = subprocess.run([sys.executable] + sys.argv, env=os.environ | {"VIEWS": v}, capture_output=True, text=True)
        return (int(r.stdout.split("cost ")[1].split()[0]) if r.returncode == 0 else 1 << 30), r
    least, r = attempt("1"); v = "1"
    for more in ("012", "01"):
        cost, q = attempt(more)
        if cost <= least * 1.15: least, r, v = cost, q, more; break
    else: r = attempt("1")[1]
    print(r.stdout + r.stderr, end=""); print("traffic views stored:", v, "cost", least); sys.exit(r.returncode)

ZIP, REF, OUT, STAGE = sys.argv[1], sys.argv[3], sys.argv[4], int(sys.argv[5])
# Where each background's four pages are in the captured tile memory. The sea at the bottom of 6 and the light at the
# top of 8 and 28 are one page, used twice (the arcade steps through three of them).
BGPAGES = (1, 2, 3, 4) if STAGE == 0 else (5, 6, 7, 8) if 3 <= STAGE <= 5 else (5, 6, 79, 79) if STAGE == 6 else \
    (49, 49, 27, 28) if STAGE in (8, 28) else (25, 26, 27, 28)
BGBANK = [0, 0, 1, 0, 0, 1, 1, 0, 0, 0, 1, 1, 1, 2, 2, 3, 3, 3, 3, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 2, 2][STAGE]    # its tile bank
out = {}                                           # sections of the stage file
rom = W.Rom(ZIP)
px = tile_pixels(load(ZIP)[1])


def palette(stage):
    """The colours of a stage. The capture has some that rom.palette does not know about (the green palms, for example)"""
    p, seen = rom.palette(stage), np.fromfile(f"{REF}/pal{stage}.bin", "<u2")[:0x1000].astype(int)
    seen = (np.stack([seen & 31, seen >> 5 & 31, seen >> 10 & 31], -1) * 255 // 31).astype(np.uint8)
    p[:0x1000] = np.where(p[:0x1000].any(1, keepdims=True), p[:0x1000], seen)
    return p


PAL = palette(STAGE)
TUNNEL = rom.palette(28)
be16 = lambda a: np.asarray(a).astype(">u2").tobytes()

# ---------------------------------------------------------------- road path
SIN = np.frombuffer(rom.b, "<i2", 4096, 0x100C00).astype(int)
COS = np.frombuffer(rom.b, "<i2", 4096, 0x101400).astype(int)
runs, _ = rom.road(STAGE)
END = next(seg for seg, fn, d in rom.scenery(STAGE)[0] if fn == 0x13104)     # checkpoint banner over the fork, or the goal
runs = list(runs) + [(320, 0, 0, 5, 0)]            # straight run-out after the fork
yaw = pitch = x = y = z = 0
w = 5 * 0xB0                                       # as wide as the linking road before it
road, segset, sets, edge, nseg, lanes, last = [], [], [], 0, 0, 5, 0
for n, dp, dy, wc, fl in runs:
    target = wc * 0xB0; step = (target - w) >> 6
    if fl != last and fl < 4: edge ^= fl           # 5 starts a change of scenery (stages 10, 21, 24): not done yet
    last = fl
                                                   # 1: left edge drops away, 2: right edge; 3 toggles both
    for _ in range(n):
        if w != target:
            w += step
            if step == 0 or (step > 0 and w >= target) or (step < 0 and w <= target): w = target
        if w == target: lanes = wc                 # width code is also the lane count; it waits for the new width
        kind = (edge, lanes)
        if kind not in sets: sets.append(kind)
        yaw = (yaw + dy) & 0xFFF; pitch = (pitch + dp) & 0xFFF
        x += (SIN[yaw] * COS[pitch]) >> 13
        y -= SIN[pitch] * 2
        z += (COS[yaw] * COS[pitch]) >> 13
        road.append((x >> 8, y >> 8, z >> 8, yaw, w >> 1)); segset.append(sets.index(kind)); nseg += 1
FORK, RUNOUT = END + 88, END + 288
PORTAL = {3: 256, 4: 256, 8: 192, 18: 256, 19: 256}.get(STAGE)     # these end in a tunnel through the rock, this far past the fork
PAST = FORK + (PORTAL or 0) + 44
KEEP = END + ((max(288, PAST - END) if PORTAL else 288) if STAGE < 21 else 560)          # the last stages carry on for ever; their party is 400 segments past the goal
road, segset = road[:KEEP], segset[:KEEP]; nseg = len(road)
print("stage", STAGE, "segments", nseg, "road kinds (edges, lanes)", sets)
assert len(sets) <= 7
dirs = []                                          # view direction: 12 segments ahead, 1/16 angle units
for i, r in enumerate(road):
    q = road[min(i + 12, nseg - 1)] if i < nseg - 13 else None
    if q is None: dirs.append(dirs[-1]); continue
    dx, dy, dz = q[0] - r[0], q[1] - r[1], q[2] - r[2]
    dirs.append((round(math.atan2(dx, dz) * 32768 / math.pi) & 0xFFFF,
                 round(math.atan2(-dy, math.hypot(dx, dz)) * 32768 / math.pi)))
out["road"] = b"".join(struct.pack(">iiiHHHh", *r, *d) for r, d in zip(road, dirs))
out["segset"] = bytes(segset)
open(f"{OUT}/sin.bin", "wb").write(np.r_[SIN, SIN[:1024]].astype(">i2").tobytes())

# ---------------------------------------------------------------- sprites
tex, texinfo, sprindex, models, blocks = bytearray(), [], {}, {}, []
SHADOW, behind = 0x07FE, {}


def sprite(idx, cmd, word, back=False, below=0):
    """One mip level as 4bpp pixels plus a 16-entry colour table; returns texture number.
    back: goes behind the road whatever its own priority says. below: so many empty rows under it."""
    key = (idx, cmd & 0x2300, word, back, below)
    if key in sprindex: return sprindex[key]
    im = np.array(rom.part(cmd & ~0xC0, idx, word, PAL))
    if below: im = np.pad(im, ((0, below), (0, 0), (0, 0)))
    h, wd = im.shape[:2]
    c5 = (im[..., :3].astype(int) * 31 + 127) // 255
    v = 0x8000 | c5[..., 0] | c5[..., 1] << 5 | c5[..., 2] << 10
    v = np.where(im[..., 3] == 0, 0, np.where(im[..., 3] == 110, SHADOW, v))
    cols = [int(c) for c in np.unique(v) if c]
    assert wd % 8 == 0
    assert not back or len(cols) <= 15
    if len(cols) > 15:                             # a few have a palette of 256: pick the best 15
        p, lut = reduce15(np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, -2, v & 0x7FFF)))
        tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(be16(lut))
        a = len(tex); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).astype(np.uint8).tobytes())
        sprindex[key] = len(texinfo); texinfo.append((a, la, wd, h)); blocks.append((la, len(tex) - la))
        return sprindex[key]
    lut = [0] + cols + [0] * (15 - len(cols))
    if back or word >> 12 & 7 == 2:
        # The arcade mixer puts this sprite group behind the road but over the
        # background. Palette-coded pixels can carry that priority; direct colour cannot.
        base = behind.setdefault(tuple(lut), 0x6E0 - 16 * len(behind))
        lut = [0] + [SHADOW if c == SHADOW else 0x4000 | base + i for i, c in enumerate(lut[1:], 1)]
    p = np.searchsorted(np.array([0] + cols), v) if cols else v * 0
    p = p.astype(np.uint8)
    tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(be16(lut))
    a = len(tex); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
    sprindex[key] = len(texinfo); texinfo.append((a, la, wd, h)); blocks.append((la, len(tex) - la))
    return sprindex[key]


def cycling_sprite(idx, cmd, words):
    """Like sprite, but with one colour table for each step of a cycle. Returns nothing if 15 colours are not enough."""
    key = (idx, cmd & 0x2300, words)
    if key in sprindex: return sprindex[key]
    v = []
    for word in words:
        im = np.array(rom.part(cmd & ~0xC0, idx, word, PAL)); c5 = (im[..., :3].astype(int) * 31 + 127) // 255
        u = 0x8000 | c5[..., 0] | c5[..., 1] << 5 | c5[..., 2] << 10
        v.append(np.where(im[..., 3] == 0, 0, np.where(im[..., 3] == 110, SHADOW, u)))
    h, wd = v[0].shape
    kinds, p = np.unique(np.stack(v, -1).reshape(h * wd, -1), axis=0, return_inverse=True)
    p = p.reshape(h, wd)
    if kinds[0].any(): kinds = np.vstack([kinds[0] * 0, kinds]); p = p + 1    # number 0 has to be the empty one
    if len(kinds) > 16: return None
    luts = []
    for j, word in enumerate(words):
        lut = [int(c) for c in kinds[:, j]] + [0] * (16 - len(kinds))
        if word >> 12 & 7 == 2:
            base = behind.setdefault(tuple(lut), 0x6E0 - 16 * len(behind))
            lut = [0] + [c if c in (0, SHADOW) else 0x4000 | base + i for i, c in enumerate(lut[1:], 1)]
        luts.append(lut)
    tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(be16(luts[0]))
    a = len(tex); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).astype(np.uint8).tobytes())
    sprindex[key] = len(texinfo); texinfo.append((a, la, wd, h)); blocks.append((la, len(tex) - la))
    cycles.append((sprindex[key], luts, words[0] == 0x1A30))
    return sprindex[key]


cycles = []


def cycling_model(m, sets, flat=False):
    key = (m, tuple(sets))
    if key not in models:
        p = rom.u32(rom.u32(0x34138 + 4 * m) + 4)
        cmd, idx = rom.u16(p + 2), rom.u16(p + 4) // 3
        t = [cycling_sprite(idx + (0 if flat else k), cmd, tuple(rom.u16(rom.u32(0x32BA4 + 4 * ps)) for ps in sets)) for k in range(5)]
        if None in t: print("too many colours to cycle", m); return model(m, sets[0])
        models[key] = (len(models), cmd, t)
    return models[key]


def model(m, ps, flat=False):
    """First part of the model, mip levels 0-4 (that is all the arcade draws for scenery).
    Flat models have one size only."""
    if (m, ps, flat) not in models:
        p = rom.u32(rom.u32(0x34138 + 4 * m) + 4)
        cmd, idx = rom.u16(p + 2), rom.u16(p + 4) // 3
        word = rom.u16(rom.u32(0x32BA4 + 4 * ps))
        models[m, ps, flat] = (len(models), cmd, [sprite(idx + (0 if flat else k), cmd, word) for k in range(5)])
    return models[m, ps, flat]


WAVING = {0x12AF4, 0x12B84, 0x129AB, 0x1351E}      # handlers that step through the frames of a model: crowds, windmills, spray


def waving_model(m, ps):
    """One model after the other for each frame. Also the bits for the object: 3-5 frames less one, 6-7 how long each stays, in 1/30 s, less one.
    The arcade counts them down once in a step of the game (0xF30D). For more than four, each frame is there twice."""
    p = rom.u32(0x34138 + 4 * m); ticks = rom.b[p]; heads = []
    while 0 < rom.u32(p + 4 + 4 * len(heads)) < 0x80000000: heads.append(rom.u32(p + 4 + 4 * len(heads)))
    if len(heads) < 2 or not ticks: return model(m, ps), 0
    twice = 1 + (ticks > 4); assert ticks % twice == 0 and ticks <= 4 * twice and len(heads) * twice <= 8
    word = rom.u16(rom.u32(0x32BA4 + 4 * ps))
    for n, q in enumerate(heads):
        for r in range(twice):
            if (m, ps, n * twice + r + 2) in models: continue
            cmd, idx = rom.u16(q + 2), rom.u16(q + 4) // 3
            models[m, ps, n * twice + r + 2] = (len(models), cmd, [sprite(idx + k, cmd, word) if n == 0 or STAGE or k > (n == len(heads) - 1) else models[m, ps, 2][2][k] for k in range(5)])      # no room in stage 0 for all of the larger ones
    waves[models[m, ps, 2][0]] = len(heads) * twice
    return models[m, ps, 2], len(heads) * twice - 1 << 3 | ticks // twice - 1 << 6


def moving_model(m, ps):
    """All frames of a model in one size, one model after the other. Returns the first, how many, and the ticks (1/30 s) for each."""
    p = rom.u32(0x34138 + 4 * m); ticks = rom.b[p]; heads = []
    while 0 < rom.u32(p + 4 + 4 * len(heads)) < 0x80000000: heads.append(rom.u32(p + 4 + 4 * len(heads)))
    if len(heads) < 2 or not ticks: return model(m, ps, True), 1, 1
    assert len(heads) <= 8 and ticks < 8
    word = rom.u16(rom.u32(0x32BA4 + 4 * ps))
    for n, q in enumerate(heads):
        if (m, ps, "moving", n) not in models:
            cmd, idx = rom.u16(q + 2), rom.u16(q + 4) // 3
            models[m, ps, "moving", n] = (len(models), cmd, [sprite(idx, cmd, word)] * 5)
    return models[m, ps, "moving", 0], len(heads), ticks


def moving_parts(m, ps):
    """The same for a figure of several pictures, such as Santa's sleigh and the reindeer: for each part the first model, how many, the
    ticks, its flags, how far its foot is below the figure's own place and how far it is to the side, for a figure that is not turned round.
    Small steps up from picture to picture are made with empty rows."""
    p = rom.u32(0x34138 + 4 * m); ticks = rom.b[p]; heads = []
    while 0 < rom.u32(p + 4 + 4 * len(heads)) < 0x80000000: heads.append(rom.u32(p + 4 + 4 * len(heads)))
    assert 1 < len(heads) <= 8 and 0 < ticks < 8
    parts = []
    for j in range(rom.u16(heads[0])):                 # for each: flags, picture, y, x
        word = rom.u16(rom.u32(0x32BA4 + 4 * ps) + 2 * j); foot = max(rom.s16(q + 6 + 8 * j) for q in heads); xs = [rom.s16(q + 8 + 8 * j) for q in heads]
        cmd = rom.u16(heads[0] + 2 + 8 * j); assert cmd & 15 == 4
        for n, q in enumerate(heads):
            models[m, ps, "part", j, n] = (len(models), cmd, [sprite(rom.u16(q + 4 + 8 * j) // 3, cmd, word, below=foot - rom.s16(q + 6 + 8 * j))] * 5)
        parts.append((models[m, ps, "part", j, 0][0], len(heads), ticks, cmd, foot, round(sum(xs) / len(xs))))
    return parts


waves = {}                                         # first model -> how many belong together
MIRROR = {0x129AB, 0x12B84}                        # handlers that draw both road sides, the second one flipped
boxes = [(0, 0, 0, 0), (-5, 5, -10, 10)]           # solid parts: z from, z to, x from, x to; 0 = nothing to hit, 1 = only a bump
BUMPS = 0x12ACF                                    # road dividers and red arrows: its hit test (0x122E3) says 3, which is no crash


def box(z1, z0, x0, x1):
    b = (z0, z1, x0, x1)
    if b not in boxes[2:]: boxes.append(b)
    return boxes.index(b, 2)


GANTRY, ANIMATED = {0x1307E, 0x13104}, {0x12906, 0x12FBC, 0x1351E}         # 0x12FBC: the start lights
CYCLING = 0x12906                                  # colours change to make water and lights move
ONESIZE, FLAT = {0x12FBC}, 4            # drawn by 0xEE75 without mip levels
objs, skipped, movers = [], [], []
WAITS, RISES, KEEPS_UP, PACES = 1, 2, 4, 8         # stands there until its time comes; balloon; as fast as the player; to and fro


def mover(seg, fn, d):
    """Things that move by themselves: segment, player's segment that sets them off, models before and after, how
    they move in each 1/30 s, and how many ticks they rise or fall first."""
    s16, m2, lead, leady = rom.s16, rom.u16(d), 0, 0
    if fn in (0x12DB7, 0x12EA2):
        ps, fl, dbl, side, x, y = rom.u16(d + 2), rom.b[d + 4], rom.b[d + 6], rom.s8(d + 7), s16(d + 8), s16(d + 10)
        start, dx, dy, dz, kind = seg - s16(d + 12) - 16, s16(d + 14), s16(d + 16), s16(d + 18) * 128, 0
        if fn == 0x12EA2: lead, leady = rom.b[d + 20], s16(d + 21)
    elif fn in (0x12BAE, 0x12CAA):
        m2, ps, fl, y, dy, dz, kind = rom.u16(d + 2), rom.u16(d + 4), rom.b[d + 6], 0, 0, 128, WAITS
        if fn == 0x12CAA: dz, kind = 0, WAITS | KEEPS_UP
        elif rom.u16(d) == 0x165: y = -256; d += 1
        side, x, start, dx, dbl = rom.s8(d + 7), s16(d + 8), seg - s16(d + 10), s16(d + 12), rom.b[d + 15]
        if y: side = 0
        dbl &= 3
    elif fn in PACING:                             # at the party after the goal
        ps, fl, side, x, dx = rom.u16(d + 2), 0, rom.s8(d + 5), s16(d + 6), s16(d + 8)
        y = {0x3A2: -384, 0x3A0: -256}.get(m2, 0) if fn != 0x1369A else 0
        start, dy, dz, kind, dbl = seg - 100, 0, 0, WAITS | PACES, rom.b[d + (13 if fn == 0x1333C else 11)]
    else:
        ps, fl, side, x, y = rom.u16(d + 2), 0, rom.s8(d + 4), s16(d + 5), s16(d + 7)
        start, dx, dy, dz, dbl, kind = 0, 8, 0, 0, 1, WAITS | RISES
    if fn in PACING and rom.u16(rom.u32(rom.u32(0x34138 + 4 * m2) + 4)) > 1:
        for first, frames, ticks, cmd, foot, aside in moving_parts(m2, ps):
            movers.append((seg, start, first, first, cmd & 0xFF, dbl | frames - 1 << 2 | ticks << 5, side, kind, x, y + (foot << (dbl & 3)), dx, dy, dz, 0, aside))
            for mo in range(first, first + frames): movers_need.append((mo, min(seg - 98, start), seg + 130))
        return
    a, b = model(rom.u16(d - (1 if y == -256 and fn == 0x12BAE else 0)), ps, True), None
    b, frames, ticks = moving_model(m2, ps)
    if fn in PACING: leady = rom.s16(rom.u32(rom.u32(0x34138 + 4 * m2) + 4) + 8)      # how far it is to the side: the bull behind the bullfighter
    movers.append((seg, start, a[0], b[0], (a[1] ^ fl & 0xC0) & 0xFF, dbl | frames - 1 << 2 | ticks << 5, side, kind, x, y, dx, dy, dz, lead, leady))
    # the shoal overhead in the glass tunnel swims as fast as a car, and so may be seen for the rest of the stage
    for mo in {a[0], *range(b[0], b[0] + frames)}: movers_need.append((mo, min(seg - 98, start), seg + (800 if y == -256 and not dx else 130)))


movers_need = []
PACING = {0x1333C, 0x1344F, 0x135CC, 0x1369A}
MOVERS = {0x12DB7, 0x12EA2, 0x12BAE, 0x12CAA, 0x131A5} | PACING
placed = [(*o, 0) for o in rom.scenery(STAGE)[0]]
fork = rom.u32(0x20800 + 4 * STAGE) + 12 * len(placed)
if rom.u16(fork + 2) == 3:                         # after the fork: arrows and a gate, to be shown when it is left or right
    for p, mark in ((rom.u32(fork + 8), 0x10), (rom.u32(fork + 4), 0x20)):
        while rom.u16(p + 2) == 0: placed.append((rom.u16(p), rom.u32(p + 4), rom.u32(p + 8), mark)); p += 12
for seg, fn, d, side_of in placed:
    if fn in GANTRY:                               # packed differently: model, spare model, palette set, side, x, y; its x counts from the middle of the road
        mi, cmd, _ = model(rom.u16(d), rom.u16(d + 4), True)
        objs.append((seg, mi, cmd & 0xCF, 0, 1, rom.s16(d + 7), rom.s16(d + 9), FLAT, 0)); continue
    if fn in MOVERS: mover(seg, fn, d); continue
    if fn not in W.SIMPLE | ANIMATED:
        skipped.append((seg, hex(fn))); continue
    m, ps = rom.u16(d), rom.u16(d + 2)
    steps = []
    if fn == CYCLING:                              # a list of palette sets, one for each tick, and a jump back at the end
        p = rom.u32(d + 2); d += 2                 # takes 2 bytes more
        while rom.s16(p + 2 * len(steps)) >= 0: steps.append(rom.u16(p + 2 * len(steps)))
        n = len(steps); back = n + 1 + rom.s16(p + 2 * n) // 2
        steps = steps[back:]
    if fn in ONESIZE: steps = [ps, ps + 3, ps + 2, ps + 1]       # start lights: dark, red, yellow, blue; the race picks one
    fl, sh, side = rom.b[d + 4], rom.b[d + 6], rom.s8(d + 7)
    off, ht, space, rep = (rom.s16(d + 8 + 2 * k) for k in range(4))
    wave = 0
    if m in (0x151, 0x152) and STAGE >= 18: PAL, own = TUNNEL, PAL                 # by then the arcade has the colours of the next stage
    else: own = PAL
    if fn in WAVING: (mi, cmd, _), wave = waving_model(m, ps)
    else: mi, cmd, _ = cycling_model(m, steps, fn in ONESIZE) if steps else model(m, ps, fn in ONESIZE)
    PAL = own
    f = (cmd ^ (fl & 0xC0)) & 0xFF
    z1, z0, x0, x1 = (rom.s16(d + 16 + 2 * k) for k in range(4))
    solid = fn not in ANIMATED and rom.u32(d + 16) != 0
    f = f & 0xCF | side_of
    hit = 0 if not solid else 1 if fn == BUMPS else box(z1, z0, x0, x1)
    assert fn != BUMPS or (z0, z1, x0, x1) == boxes[1]
    if fn in ONESIZE: side = 0                     # 0xEE75 takes x from the middle of the road, not from its edge
    for k in range(rep):
        s = seg + k * space
        objs.append((s, mi, f, side, sh, off, ht, FLAT if fn in ONESIZE else rom.b[d + 5] | wave, hit))
        if fn in MIRROR:
            objs.append((s, mi, f ^ 0x43, -side, sh, -off, ht, FLAT if fn in ONESIZE else rom.b[d + 5] | wave,
                         box(z1, z0, -x1, -x0) if solid else 0))
objs = [o for _, o in sorted(enumerate(objs), key=lambda t: (t[1][0], t[0]))]
objs = [o for o in objs if o[0] < nseg]
if PORTAL:                                         # behind the rock is the open: what goes on for ever stops there
    rock = {k for m, k in ((m, model(m, ps)[0]) for m, ps in ((0x151, 0x165), (0x152, 0x167)))}
    objs = [o for o in objs if o[0] < FORK + PORTAL or o[1] in rock]
print("past the gate", sum(o[0] > FORK + 64 for o in objs), "to", max(o[0] for o in objs) - FORK)
movers.sort()
print("movers", len(movers), "cycling pictures", len(cycles), [len(l) for t, l, _ in cycles])
assert len(movers) <= 48
out["movers"] = b"".join(struct.pack(">hh4BbB7h", *m) for m in movers) + b"\x7f\xff" + bytes(22)
out["cycles"] = b"".join(struct.pack(">HH", t, len(l) | 0x8000 * lights) + b"".join(be16(x) for x in l) for t, l, lights in cycles) + b"\xff\xff\0\0"
print("objects", len(objs), "models", len(models), "textures", len(texinfo), "bytes", len(tex), "skipped", skipped)

# Saturn Mode (all 31 courses in one drive): the billboards before the end of a stage show the course that comes next there, on both sides.
# They take the place of the arcade's two. The arcade's last stages have none, so theirs are extra objects with both side bits set (0x30).
AFTER = [1, 3, 5, 4, 7, 6, 10, 8, 9, 13, 11, 12, 17, 14, 15, 16, 21, 18, 19, 20, 26, 22, 23, 24, 25, 2, 27, 28, 29, 30, 0][STAGE]     # course[].after in main.c


def billboards(stage):
    """The two billboards of a stage, right and left: how far before its end, and its data"""
    s = rom.scenery(stage)[0]; end = next(seg for seg, fn, d in s if fn == 0x13104)
    return [(seg - end, d) for seg, fn, d in s if fn == 0x1287C and 0x7B <= rom.u16(d) <= 0xA2]


def billboard_model(d):
    p = rom.u32(rom.u32(0x34138 + 4 * rom.u16(d)) + 4)
    return rom.u16(p + 2), rom.u16(p + 4) // 3, rom.u16(rom.u32(0x32BA4 + 4 * rom.u16(d + 2)))        # flags, picture, colours


extra = []
if STAGE < 21: BOARDS = [model(rom.u16(d), rom.u16(d + 2))[2] for _, d in billboards(STAGE)]; assert len(BOARDS) == 2
elif AFTER:
    for n, (at, d) in enumerate(billboards(8 if STAGE == 28 else 20)):          # those under the sea stand closer to the glass
        z1, z0, x0, x1, off, ht, space, rep = (rom.s16(d + k) for k in (16, 18, 20, 22, 8, 10, 12, 14))
        extra += [(END + at + k * space, len(models) + n, billboard_model(d)[0] & 0xCF | 0x30, rom.s8(d + 7), rom.b[d + 6], off, ht, rom.b[d + 5], box(z1, z0, x0, x1)) for k in range(rep)]
    assert len(extra) in (4, 8)
standing = sorted(objs + extra, key=lambda o: o[0])
out["objs"] = b"".join(struct.pack(">HBBbBhhBB", *o) for o in standing)
first = np.searchsorted([o[0] for o in standing], np.arange(nseg + 1))
out["objidx"] = be16(first)
out["boxes"] = b"".join(struct.pack(">4h", *b) for b in boxes)
out["models"] = b"".join(be16(v[2]) for v in models.values())
# distance -> mip level and its size shift; four versions, plus one for models without levels, picked per object
mips = b""
for k in range(4):
    ap, lv = rom.u32(0x159AFC + 4 * k), rom.u32(0x1598CC + 4 * k)
    mips += bytes((-rom.s8(ap + i)) << 4 | rom.b[lv + i] for i in range(128))
mips += bytes([4 << 4]) * 128
out["mips"] = mips

# ---------------------------------------------------------------- traffic
# List at 0x2E1F0: segment, level of difficulty, handler, braking distance, vehicle. All of them are
# used here, whatever the difficulty. Some vehicles bring others along (a rider with two wagons).
# What the tyres throw up beside the road (0xB52F): a list for the right edge and one for the left, {up to this segment, from here on (distance
# past the edge), the second kind from here on, two kinds}. Kinds have a model at 0x9F2C, colours at 0x9F0C and a number of pictures at 0x9F6C.
extra_need, sides, spray = [], b"", {}
for q in (rom.u32(0xB78C + 8 * STAGE), rom.u32(0xB790 + 8 * STAGE)):
    if sides: LEFT_LIST = len(sides) // 8
    at, last = q, -200
    while True:
        end, *edge = rom.s16(at), *((rom.u16(at + k) ^ 0x8000) for k in (2, 4)); edge = [e - 65536 if e > 32767 else e for e in edge]
        if q == rom.u32(0xB790 + 8 * STAGE): edge = [min(-e, 32767) for e in edge]
        kinds = [rom.b[at + 6], rom.b[at + 7]]
        if STAGE == 27: kinds = [7 if k in (12, 14) else k for k in kinds]                   # memory is short
        sides += struct.pack(">3h2B", 32767 if end < 0 else end, *edge, *kinds)
        for k in {kinds[0]} if edge[1] == 32767 else set(kinds):
            if edge[0] < 32767 and (end < 0 or end > last): spray.setdefault(k, []).append((last - 2, 10 ** 6 if end < 0 else end + 2))
        if end < 0: break
        last = max(last, end); at += 8
sprays = b""
for k in range(16):
    n = min(rom.b[0x9F6C + k], 5) if k != 9 else 4
    if STAGE == 0: n = 3                                           # no room for more; of the water only the first four of its 18, which are seven different ones
    if k not in spray: sprays += bytes(24); continue
    p, places, first = rom.u32(0x34138 + 4 * rom.u16(0x9F2C + 2 * k)) + 4, b"", len(texinfo)
    for j in range(5):
        q = rom.u32(p + 4 * min(j, n - 1)); i = rom.u16(q + 4) // 3; w, h = rom.part(0x34, i, 0x1860, PAL).size
        if j < n:
            assert sprite(i, 0x34, rom.u16(rom.u32(0x32BA4 + 4 * rom.u16(0x9F0C + 2 * k)))) == first + j
            extra_need += [(first + j, a, b) for a, b in spray[k]]
        turned = rom.u16(q + 2) >> 6 & 1                                     # water, sand, leaves and mud are drawn turned over for this wheel, and as they are for the other
        places += struct.pack(">2h", rom.s16(q + 8) - (w - 1) // 2 - (-w % 8 if turned else 0), rom.s16(q + 6) - h + 1)
    sprays += struct.pack(">HBB", first, n, turned) + places
sign = 0
if STAGE == 0:                                      # 0x13296: the way west or east, model 57, four sets of colours for four ticks each
    sign = cycling_sprite(9326, 0x34, tuple(rom.u16(rom.u32(0x32BA4 + 4 * (0x67 + k // 4))) for k in range(16)))
    assert sign; extra_need.append((sign, 440, 10 ** 6))
# The northern lights (0x12A20): 24 pictures stay in work RAM, and those on show change places in three slots.
LIGHTS, SLOT = next((seg for seg, fn, d in rom.scenery(STAGE)[0] if fn == 0x12A20), 0), 32 + 152 * 72 // 2
if LIGHTS:
    tex.extend(b"\0" * (-len(tex) % 32)); la, slots = len(tex), len(texinfo); tex.extend(bytes(3 * SLOT))
    texinfo.append((la, la, 0x4000, 0)); blocks.append((la, 3 * SLOT)); extra_need.append((slots, LIGHTS - 100, 10 ** 6))
out["sprays"] = struct.pack(">HH", LEFT_LIST, sign) + sprays + sides
SCENERY_TEX = len(texinfo)
# Landmarks on the horizon, table at 0x181B8: each hangs at a compass heading. Kind 0 stands still against the
# background (0x180CB is drawn every other frame to look see-through, a mesh here); 1 moves a quarter faster and
# keeps its foot above the road; 2 grows as well, from its base value on.
KINDS = {0x17D70: 0, 0x180CB: 0x10, 0x17E1B: 1, 0x17EF2: 2}
# Pictures with more than 15 colours share a table of 127 at 0x600.
def landmark(idx, cmd, word):
    im = np.array(rom.part(cmd & ~0xC0, idx, word, PAL)); wd, h = im.shape[1], im.shape[0]
    v = (im[..., :3].astype(int) * 31 + 127) // 255; v = v[..., 0] | v[..., 1] << 5 | v[..., 2] << 10
    solid = im[..., 3] > 0
    if len(np.unique(v[solid])) <= 15: return sprite(idx, cmd, word, True)
    p = np.zeros((h, wd + 7 & ~7), np.uint8)         # filled up on the right
    for c in np.unique(v[solid]):
        if c not in rich: rich.append(int(c))
        p[:, :wd][solid & (v == c)] = rich.index(c) + 1
    tex.extend(b"\0" * (-len(tex) % 32)); a = len(tex); tex.extend(p.tobytes())
    texinfo.append((a, a, p.shape[1] | 0x2000, h)); blocks.append((a, len(tex) - a))
    return len(texinfo) - 1


rich = []
marks, p = b"", rom.u32(0x181B8 + 4 * STAGE)
for k in range(rom.u32(p) // 8):
    fn, d = rom.u32(p + 4 + 8 * k), rom.u32(p + 8 + 8 * k)
    if fn not in KINDS: continue                   # the others change colours
    q, words = rom.u32(rom.u32(0x34138 + 4 * rom.u32(d)) + 4), rom.u32(0x32BA4 + 4 * rom.u16(d + 4))
    for n in range(rom.u16(q)):
        cmd, idx = rom.u16(q + 2 + 8 * n), rom.u16(q + 4 + 8 * n) // 3
        ti = landmark(idx, cmd, rom.u16(words + 2 * n))
        shift = lambda size, how: {1: size - 1, 2: 0}.get(how, (size - 1) // 2)
        marks += struct.pack(">HBB6h", ti, KINDS[fn], cmd >> 6 & 3, rom.s16(q + 8 + 8 * n) - shift(rom.part(cmd & ~0xC0, idx, rom.u16(words + 2 * n), PAL).width, cmd & 3),
                             rom.s16(q + 6 + 8 * n) - shift(texinfo[ti][3], cmd >> 2 & 3), *(rom.s16(d + 6 + 2 * j) for j in range(3)),
                             rom.u32(d + 12) if KINDS[fn] == 2 else 0)
print("landmark parts", len(marks) // 16, "colours", len(rich))
assert len(rich) <= 127
out["marks"] = marks + b"\xff" * 16
HERDS, SMALL = {0x13B56, 0x13BA3}, {0x185, 0x258}                              # cyclists and elephants are drawn at half the size of the others (0x13BC2)
CHAINED, BRAKING = {0x1389E, 0x13B56}, {0x13AF9, 0x13BA3, 0x13B56}
vtypes, vtab, spawns = {}, [], []


def reduce_together(vs):
    """One picture in several sets of colours: one set of 4-bit pixels, and a colour table for each. Up to 14 colours and the shadow."""
    v = np.stack(vs, -1); solid = (v >= 0).all(-1); u, at, n = np.unique(v[solid], axis=0, return_inverse=True, return_counts=True); at = at.reshape(-1)
    part = lambda c: np.stack([c & 31, c >> 5 & 31, c >> 10 & 31], -1).astype(float)
    mean, n, group = part(u).reshape(len(u), -1), n.astype(float), np.arange(len(u)); alive = np.ones(len(u), bool)
    while alive.sum() > 14:                         # the two that cost least to join
        k = np.flatnonzero(alive); d = ((mean[k][:, None] - mean[k][None]) ** 2).sum(-1) * (n[k][:, None] * n[k][None] / (n[k][:, None] + n[k][None]))
        d[np.tril_indices(len(k))] = 1e18; a, b = (k[x] for x in np.unravel_index(d.argmin(), d.shape))
        mean[a] = (mean[a] * n[a] + mean[b] * n[b]) / (n[a] + n[b]); n[a] += n[b]; alive[b] = False; group[group == b] = a
    k = np.flatnonzero(alive); p = np.zeros(v.shape[:2], np.uint8); p[solid] = np.searchsorted(k, group[at]) + 1; p[(v == -2).all(-1)] = 15
    m = np.floor(mean[k] + .5).astype(int).reshape(len(k), -1, 3)
    return p, [([0] + [0x8000 | int(r | g << 5 | b << 10) for r, g, b in m[:, t]] + [0x8000] * 15)[:15] + [SHADOW] for t in range(len(vs))]


VIEWS = [int(c) for c in os.environ["VIEWS"]]       # which of the three views, on a slope, are stored: 0 from below, 1 level, 2 from above
colours, all_views, at_view = {}, [], {}            # model -> its sets of colours; views; model and slope -> its first view


def vehicle_model(m):
    """All pictures of a model: 32 views (left to right) for each slope, or a running cycle, whose last byte is how long each stays, in 1/30 s"""
    p = rom.u32(0x34138 + 4 * m); count, made, ticks = 0, {}, rom.b[p]
    while count < 128 and 0 < rom.u32(p + 4 + 4 * count) < 0x80000000: count += 1
    for r in VIEWS if count == 128 else [0]:
        at_view[m, r] = len(all_views)
        for k in range(32):
            q = rom.u32(p + 4 + 4 * (32 * r + k if count == 128 else k % count)); idx = rom.u16(q + 4) // 3
            if idx not in made:
                vs = []
                for w in colours[m]:
                    im = np.array(rom.part(rom.u16(q + 2) & ~0xC0, idx, w, PAL)); im = np.pad(im, ((0, 0), (0, -im.shape[1] % 8), (0, 0)))
                    c = (im[..., :3].astype(int) * 31 + 127) // 255
                    vs.append(np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, -2, c[..., 0] | c[..., 1] << 5 | c[..., 2] << 10)))
                px15, pals = reduce_together(vs)
                tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex)
                for pal in pals: tex.extend(be16(pal))
                made[idx] = len(texinfo); texinfo.append((len(tex), la, im.shape[1], im.shape[0]))
                tex.extend((px15[:, ::2] << 4 | px15[:, 1::2]).tobytes()); blocks.append((la, len(tex) - la))
            all_views.append(struct.pack(">HBbbB", made[idx], rom.u16(q + 2) & 0x40, rom.s16(q + 8), rom.s16(q + 6), 0 if count == 128 else ticks))
    assert count == 128 or ticks
    return count


def vehicle(t):
    """Number of a vehicle type; its colours join those of its model"""
    m, w = rom.u16(t), rom.u16(rom.u32(0x32BA4 + 4 * rom.u16(t + 2)))
    if w not in colours.setdefault(m, []): colours[m].append(w)
    return vtypes.setdefault(t, len(vtypes))


def spawn(trigger, seg, d, brake):
    spawns.append((trigger, seg, vehicle(rom.u32(d)), rom.s8(d + 4), rom.s16(d + 6), rom.s16(d + 8), brake))


p, herd, last = rom.u32(0x2E1F0 + 4 * STAGE), 0, -100
while rom.s16(p) >= 0:
    seg, fn, brake, d = rom.s16(p), rom.u32(p + 4), rom.u32(p + 8), rom.u32(p + 12); p += 16
    if fn not in BRAKING: brake = 0
    # Animals and cyclists close to each other all set off with the first. One after another, as a slow car comes near, a reindeer ends up inside a sleigh.
    if fn in HERDS:
        if seg - last > 8: herd = seg
        last = seg
    first = herd if fn in HERDS else seg
    if fn in CHAINED:
        gap, q, k = rom.u32(d), d + 4, 0
        while rom.u32(q): k += 1; spawn(first, seg - gap * k, rom.u32(q), brake); q += 4
        spawn(first, seg, q + 4, brake)
    else: spawn(first, seg, d, brake)
spawns = [v for v in spawns if v[1] < (RUNOUT if STAGE < 21 else nseg) - 130]
spawns.sort(key=lambda v: (v[0], -v[1]))
counts = {m: vehicle_model(m) for m in colours}
for t in vtypes:                                    # weight, solid part, colours, and the views for each of the four slopes
    m, w = rom.u16(t), rom.u16(rom.u32(0x32BA4 + 4 * rom.u16(t + 2))); z1, z0, x0, x1 = (rom.s16(t + 8 + 2 * k) for k in range(4))
    have = VIEWS if counts[m] == 128 else [0]
    vtab.append(struct.pack(">bB5hBB4H", min(counts[m], 32), rom.b[t + 4], rom.s16(t + 6), z0, z1, x0, x1, colours[m].index(w), m in SMALL,
                            *(at_view[m, min(have, key=lambda h: abs(h - min(r, 2)))] for r in range(4))))
print("traffic", len(spawns), "types", len(vtypes), [hex(t) for t in vtypes], "bytes", sum(b[1] for b in blocks[SCENERY_TEX:]))
out["vtypes"] = struct.pack(">H", 2 + 22 * len(vtab)) + b"".join(vtab) + b"".join(all_views)
out["spawns"] = b"".join(struct.pack(">hhBbhhh", *v) for v in spawns)

# VDP1 memory cannot hold every texture at once. Work out at which car positions each
# mip level of each object can be on screen, give every texture a place for that
# stretch of road, and list what to load when.
VLO, VHI, LEAD = 0x4000, 0x80000 - max(struct.unpack(">I", open(f"{OUT}/CAR{k}.BIN", "rb").read(4))[0] for k in range(8)), 34   # the car sits at the top


def level_range(mip, dbl):
    """mip level -> nearest and farthest distance, in segments, at which it is drawn"""
    r = {}
    for z in range(100, 94 * 128, 16):
        s = min((786432 // z) << dbl, 0xFFF) >> 5
        r.setdefault(mips[mip * 128 + s] & 15, []).append((z - 192) / 128)
    return {k: (min(v), max(v)) for k, v in r.items()}


ranges = {(m, d): level_range(m, d) for m in range(5) for d in range(4)}
mlist = list(models.values())
need = [[] for _ in range(SCENERY_TEX)] + [[(-10 ** 6, 10 ** 6)] for _ in texinfo[SCENERY_TEX:]]   # traffic stays loaded
for o in objs:
    for lv, (near, far) in ranges[o[7] & 7, o[4]].items():
        # bends bring things closer than the road distance, so allow for that
        for k in range((o[7] >> 3 & 7) + 1): need[mlist[o[1] + k][2][lv]].append((o[0] - min(96, int(far * 1.2) + 3), o[0] - int(near) + 3))


for mo, a, b in movers_need:
    for i in set(mlist[mo][2]): need[i].append((a, b))
for i, a, b in extra_need: need[i].append((a, b))


def halve(i):
    """Store a picture at half the resolution; bit 12 of its width tells the program to draw it twice as large."""
    a, la, wd, h = texinfo[i]
    p = np.frombuffer(bytes(tex[a:a + wd * h // 2]), np.uint8).reshape(h, -1)
    p = np.stack([p >> 4, p & 15], -1).reshape(h, wd)[::-2, ::2][::-1]      # keep the foot of the picture
    p = np.pad(p, ((0, 0), (0, -p.shape[1] % 8)))
    lut = bytes(tex[la:a]); tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(lut)
    a = len(tex); tex.extend((p[:, ::2] << 4 | p[:, 1::2]).tobytes())
    texinfo[i] = (a, la, p.shape[1] | 0x1000, p.shape[0]); blocks[i] = (la, len(tex) - la)


jobs, halved, halved_bytes = [], [], 0
rocks = {i for m in (rock if PORTAL else ()) for i in mlist[m][2]}
for i, n in enumerate(need):
    runs = []
    for a, b in sorted(n):                         # join uses that are close together, reload for the rest
        if runs and a - LEAD <= runs[-1][1] + 60: runs[-1][1] = max(runs[-1][1], b)
        else: runs.append([a, b])
    jobs += [(min(max(a - LEAD, 0), FORK + 40 if STAGE < 21 else a) if a - LEAD > 14 else 0, b, i) for a, b in runs if b > 0]      # past the gate the next stage is being read
while True:
    load_list, placed, full = [], [], None
    for a, b, i in sorted(jobs, key=lambda j: (j[0], -blocks[j[2]][1])):
        size, at = blocks[i][1], VLO
        for p0, p1 in sorted((p, p + z) for p, z, c, d, k in placed if c <= b and a <= d):
            if at + size <= p0: break
            at = max(at, (p1 + 31) & ~31)
        if at + size > VHI: full = (a, b); break
        placed.append((at, size, a, b, i)); load_list.append((a, at, blocks[i][0], size, i))
    if not full:                                    # the same if all of them are too much for work RAM
        if sum(blocks[i][1] + 16 for i in {i for a, b, i in jobs}) <= (0xF4000 if STAGE < 21 else 0xCE000): break
        full = (-10 ** 6, 10 ** 6)
    # no room: halve the largest picture in use there, which is also the nearest one and on screen most briefly
    # (what belongs to the way out through the rock comes first)
    _, size, i = max((i in rocks, blocks[i][1], i) for a, b, i in jobs if a <= full[1] and full[0] <= b and i not in halved and not texinfo[i][2] & 0x6000)
    halved_bytes += blocks[i][1]; halve(i); halved.append(i)
if halved: print("halved", halved)
print("cost", halved_bytes)
used = {i for a, b, i in jobs}
if halved or len(used) < len(blocks):              # drop the full-size originals and pictures that never get near enough
    old, tex, moved = tex, bytearray(), {}
    for i, (la, size) in enumerate(blocks):
        if i not in used: continue
        if la not in moved:
            tex.extend(b"\0" * (-len(tex) % 32)); moved[la] = len(tex); tex.extend(old[la:la + size])
        d = moved[la] - la
        blocks[i] = (la + d, size); texinfo[i] = (texinfo[i][0] + d, texinfo[i][1] + d, *texinfo[i][2:])
    load_list = [(a, at, moved[src], size, i) for a, at, src, size, i in load_list]

if LIGHTS:                                         # listed as loads that never come due, with the slots as their destination
    at = next(l[1] for l in load_list if l[4] == slots)
    PAL[0xC90:0xCA0] = (PAL[0xC90:0xCA0] * .73).round()                         # drawn every other frame by the arcade: half the light
    for m in (0x246, 0x248, 0x24A, 0x24C):
        for k in range(6):
            i = sprite(rom.u16(rom.u32(rom.u32(0x34138 + 4 * m) + 4 + 4 * k) + 4) // 3, 0x34, 0x1C90)
            assert i == len(texinfo) - 1 and blocks[i][1] <= SLOT; load_list.append((0xFFFF, at, *blocks[i], i))
# The next course's billboard (see AFTER). Its picture comes behind the others in the .TEX file; in Saturn Mode the program loads it in place of the
# arcade's two, so nothing else changes. In the last stages it goes where there is room.
ARCADE_TEX, tour, extra_models = len(tex), {}, b""
if AFTER:
    show = next(s for s in range(21) if AFTER in rom.road(s)[1])
    cmd, idx, word = billboard_model(billboards(show)[rom.road(show)[1].index(AFTER)][1])
    PAL, own = palette(show), PAL

    def next_picture(lv, half):
        """Its picture for one distance: colours and pixels, width and height. At half its size it is the one for the next distance"""
        global tex, sprindex
        kept, tex, sprindex = (tex, sprindex), bytearray(), {}
        sprite(idx + lv + half, cmd, word); blocks.pop(); _, _, wd, h = texinfo.pop()
        data = bytes(tex); tex, sprindex = kept
        return data, wd | half << 12, h

    if STAGE < 21:
        have = {bytes(tex[blocks[i][0]:sum(blocks[i])]): blocks[i][0] for side in BOARDS for i in side if i in used}
        for side in BOARDS:
            for lv, i in enumerate(side):
                if i not in used: continue
                data, wd, h = next_picture(lv, 1 if texinfo[i][2] & 0x1000 or lv == 0 and STAGE == 19 else 0)        # no room for the largest in stage 19
                assert len(data) <= blocks[i][1]
                if data not in have: tex.extend(b"\0" * (-len(tex) % 32)); have[data] = len(tex); tex.extend(data)
                tour[i] = have[data], len(data), wd, h
    else:
        first, last = extra[0][0], max(o[0] for o in extra); extra_models = 2 * be16(range(len(texinfo), len(texinfo) + 5))
        for lv in range(5):
            data, wd, h = next_picture(lv, 0); near, far = ranges[0, extra[0][4]][lv]
            a, b, at = first - min(96, int(far * 1.2) + 3) - LEAD, last - int(near) + 3, VLO
            for p0, p1 in sorted((p, p + z) for p, z, c, d, k in placed if c <= b and a <= d):
                if at + len(data) <= p0: break
                at = max(at, (p1 + 31) & ~31)
            assert at + len(data) <= VHI, "no room for the billboards of Saturn Mode"
            tex.extend(b"\0" * (-len(tex) % 32)); la = len(tex); tex.extend(data); i = len(texinfo)
            texinfo.append((la + 32, la, wd, h)); blocks.append((la, len(data))); load_list.append((a, at, la, len(data), i)); placed.append((at, len(data), a, b, i))
    PAL = own
load_list.sort()
out["models"] += extra_models
late, done, frame = 0, 0, 0.0                      # can the copy loop keep up at top speed?
for a, at, src, size, i in load_list:
    if a == 0xFFFF: break
    if a: done = max(done, a) + 1.9 * size / 6144; late = max(late, done - a)
assert late < LEAD - 3, ("texture copies too slow", late)
print("loads", len(load_list), "slowest copy, in segments", round(late, 1), "of", LEAD, "peak", hex(max(p + z for p, z, *_ in placed)))
out["loads"] = b"".join(struct.pack(">HHIII", l[0], l[4], *l[1:4]) for l in load_list)
out["tex"] = tex
# addresses within a texture block; the program adds where the block was put
rel = [(t[0] - blocks[i][0], 0, t[2], t[3]) for i, t in enumerate(texinfo)]
out["texinfo"] = b"".join(struct.pack(">IIHH", *t) for t in rel)

# ---------------------------------------------------------------- tile layers
vram = np.fromfile(f"{REF}/vram{STAGE}.bin", "<u2").astype(int)
apal = np.fromfile(f"{REF}/pal{STAGE}.bin", "<u2").astype(int)
cells, cellidx, pals = [np.zeros((16, 16), int)], {bytes(256): 0}, {}


def entry(word, bank=0):
    """Arcade tilemap word -> Saturn two-word pattern name."""
    t = px[bank * 8192 + (word & 0x1FFF)]
    k = t.astype(np.uint8).tobytes()
    if k not in cellidx: cellidx[k] = len(cells); cells.append(t)
    pal = 0x1000 + ((word >> 4 & 0x1FF) << 4 >> 1 & 0x1FF0)
    if not t.any(): return 0
    p = pals.setdefault(pal, len(pals))
    return (word >> 15 & 1) << 31 | (word >> 14 & 1) << 30 | p << 16 | (cellidx[k] * 4 + CHARBASE)


def deeper(page):
    """The lower half of a background page (16 rows of 32 entries) with nothing below its eighth row: seen from high up on a
    steep road that shows as a black strip, so the picture goes on there, upside down."""
    e = np.frombuffer(page, ">u4").reshape(16, 32)
    return page if e[8:].any() or not e[:8].all() else np.vstack([e[:8], e[7::-1] ^ 0x80000000]).astype(">u4").tobytes()


CHARBASE = 0x0
page = lambda g: vram[g * 512:g * 512 + 512].reshape(16, 32)
pg = lambda a, b: np.vstack([page(a), page(b)])    # 512x512 page: no dashes over dashes
ground = np.hstack([page(44)[:, 16:]] * 2); ground = np.vstack([ground, ground])    # no road in this half
blank = np.zeros((32, 32), int)
pages = []                                         # per kind: road left, road right, beyond right, beyond left
for e, lanes in sets:
    lane = 10 * (lanes - 2)                        # pages 51, 61, 71 have 3, 4, 5 lanes
    pages += [pg(41 + 4 * (e & 1), 41 + lane + 4 * (e & 1)), pg(42 + 2 * (e & 2), 42 + lane + 2 * (e & 2)),
              blank if e & 2 else ground, blank if e & 1 else ground]
pages += [blank] * (28 - len(pages))
pages += [pg(BGPAGES[0], BGPAGES[2]), pg(BGPAGES[1], BGPAGES[3])]
out["maps"] = b"".join(struct.pack(">I", entry(int(e), BGBANK if i >= 28 else 0)) for i, p in enumerate(pages) for e in p.ravel())
for i in (28, 29): at = i * 4096 + 2048; out["maps"] = out["maps"][:at] + deeper(out["maps"][at:at + 2048]) + out["maps"][at + 2048:]
# Stages that change their look on the way: recorded colours and background pages by position (scene.py).
# A swap is a new pair of background maps; the arcade does them a quarter at a time, out of sight.
scene = f"{REF}/scene{STAGE}.npz"
scene, events, kept = np.load(scene) if os.path.exists(scene) else None, [], []
if scene is not None:
    stored = dict(zip(scene["numbers"].tolist(), scene["pages"].astype(int)))
    for seg, quad in zip(scene["segs"].tolist(), scene["quads"].tolist()):
        q = []
        for g in quad:
            m = deeper(b"".join(struct.pack(">I", entry(int(e), BGBANK)) for e in stored[g]))
            if m not in kept: kept.append(m)
            q.append(kept.index(m))
        if not events or quad != shown: events.append((seg, *q))
        shown = quad
out["swaps"] = struct.pack(">HH", len(events), 0) + b"".join(struct.pack(">5H", *e) for e in events)
out["swaps"] += bytes(-len(out["swaps"]) % 4) + b"".join(kept)
# Moving sea and light: one half of the background steps through several pages (0x1789C, 0x1791C).
period, half, steps = {6: (2, 1, (49, 59, 69, 79)), 8: (3, 0, (49, 59, 69)), 28: (3, 0, (49, 59, 69))}.get(STAGE, (0, 0, ()))
out["moving"] = struct.pack(">HHHH", len(steps), period, half, 0) + b"".join(
    deeper(b"".join(struct.pack(">I", entry(int(e), BGBANK)) for e in vram[g * 512:g * 512 + 512])) for g in steps)
chars = b""
for t in cells:
    for cy, cx in ((0, 0), (0, 8), (8, 0), (8, 8)):
        q = t[cy:cy + 8, cx:cx + 8].astype(np.uint8); chars += (q[:, ::2] << 4 | q[:, 1::2]).tobytes()
out["chars"] = chars
cram = np.zeros(2048, int)
for bank, i in pals.items(): cram[i * 16:i * 16 + 16] = apal[bank:bank + 16] & 0x7FFF
print("tiles", len(cells), len(chars), "palettes", len(pals))
assert len(chars) <= 0x40000, "too many tiles"
for colours, base in behind.items(): cram[base:base + 16] = [c & 0x7FFF for c in colours]
for i, c in enumerate(rich): cram[0x601 + i] = c
assert len(pals) + len(behind) < 110 and (not rich or len(pals) <= 96 and len(behind) <= 6)
# Timed colour changes from the arcade's tables, in 1/30 s: fades (0x17CAA, one step per channel every few ticks) and
# cycles (0x17BFB). The same row goes to several palettes. One record for each: kind, start, stop, period, phases, phase, first colour here, colours.
effects, p = b"", rom.u32(0x181B8 + 4 * STAGE)
row_of = {bank // 16: i * 16 for bank, i in pals.items()}
row = lambda a: be16(np.frombuffer(bytes(rom.b[a:a + 32]), "<u2").astype(int) & 0x7FFF)
for k in range(rom.u32(p) // 8):
    fn, d = rom.u32(p + 4 + 8 * k), rom.u32(p + 8 + 8 * k)
    if fn == 0x17CAA:
        q = rom.u32(d + 4)
        for n in range(rom.u32(q) // 12):
            e = q + 4 + 12 * n; first = rom.u16(e + 8) // 32
            for j in range(rom.b[e + 10]):
                if first + j in row_of:
                    effects += struct.pack(">8H", 1, rom.u32(d), 0, rom.b[e + 11], 0, n % rom.b[e + 11], row_of[first + j], 0) + row(rom.u32(e + 4))
    elif fn == 0x17BFB:
        q, n = rom.u32(d + 4), 0
        while rom.u32(q + 4 * n) < 1 << 31: n += 1
        assert (1 << 32) - rom.u32(q + 4 * n) == 4 * n + 4         # always back to the start
        for ph in range(n):
            e = rom.u32(q + 4 * ph)
            for m in range(rom.u32(e) // 8):
                first = rom.u16(e + 8 + 8 * m) // 32
                for j in range(rom.u16(e + 10 + 8 * m)):
                    if first + j in row_of:
                        effects += struct.pack(">8H", 2, rom.u16(d), rom.u16(d + 2), rom.u32(d + 8), n, ph, row_of[first + j], 0) + row(rom.u32(e + 4 + 8 * m))
out["effects"] = effects + bytes(16)
if effects or steps: print("effects", len(effects) // 48, "moving pages", len(steps))
fades = struct.pack(">HH", 0, 0)
if scene is not None:
    where = np.concatenate([np.arange(bank, bank + 16) for bank in pals]); at = np.concatenate([np.arange(i * 16, i * 16 + 16) for i in pals.values()])
    segs, seen_at = scene["segs"].astype(int), scene["pals"][:, where - 0x1000].astype(int) & 0x7FFF
    cram[at] = seen_at[0]
    moves = (seen_at != seen_at[0]).any(0); at, seen_at = at[moves], seen_at[:, moves]
    chan = np.stack([seen_at & 31, seen_at >> 5 & 31, seen_at >> 10 & 31], -1)
    keep, k = [0], 0                               # leave out positions that blending already gets right to one step
    while k < len(segs) - 1:
        n = k + 1
        while n + 1 < len(segs):
            t = ((segs[k + 1:n + 1] - segs[k]) / (segs[n + 1] - segs[k]))[:, None, None]
            if np.abs(chan[k] * (1 - t) + chan[n + 1] * t - chan[k + 1:n + 1]).max() > 1.01: break
            n += 1
        keep.append(n); k = n
    fades = struct.pack(">HH", len(keep), len(at)) + be16(at) + be16(segs[keep]) + be16(seen_at[keep])
    print("scene: swaps", events, "pages", len(kept), "colours", len(at), "keys", len(keep), "bytes", len(fades) + len(out["swaps"]))
out["fades"] = fades
out["cram"] = be16(cram)

# ---------------------------------------------------------------- HUD font, 8x8, outlined
font, fnt = ImageFont.load_default(size=9), b""
for ch in range(32, 96):
    im = Image.new("L", (8, 8)); d = ImageDraw.Draw(im); d.fontmode = "1"
    d.text((1, -2), chr(ch), fill=1, font=font)
    g = np.array(im); cols = np.nonzero(g.any(0))[0]
    if len(cols): g = np.roll(g, (8 - (cols[-1] - cols[0] + 1)) // 2 - cols[0], 1)
    o = np.zeros((10, 10), int)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2): o[dy:dy + 8, dx:dx + 8] |= g
    q = np.where(g, 1, np.where(o[1:9, 1:9] > 0, 2, 0)).astype(np.uint8)
    if ch == 32: q[:] = 0
    fnt += (q[:, ::2] << 4 | q[:, 1::2]).tobytes()
open(f"{OUT}/font.bin", "wb").write(fnt)

# The colour of the background in each band of 8 lines, at the start and at the end of the stage: shown while the next one is brought in.
def sky(maps, colours):
    e = np.frombuffer(maps, ">u4").astype(int).reshape(2, 32, 32); rows = []
    c = np.stack([colours & 31, colours >> 5 & 31, colours >> 10 & 31], -1)
    for r in range(32):
        t = np.concatenate([(cells[(w & 0x7FFF) // 4] if not w >> 31 & 1 else cells[(w & 0x7FFF) // 4][::-1]) + (w >> 16 & 127) * 16 for w in e[:, r].ravel()], 1)
        for h in (t[:8], t[8:]):
            solid = h[h & 15 > 0]
            rows.append(c[solid].mean(0) if len(solid) else rows[-1] if rows else np.zeros(3))
    rows = np.array(rows); rows = np.array([rows[max(0, i - 2):i + 3].mean(0) for i in range(64)]).round().astype(int)
    return be16(rows[:, 0] | rows[:, 1] << 5 | rows[:, 2] << 10)


final, last_maps = cram.copy(), out["maps"][28 * 4096:]
if scene is not None:
    f = np.frombuffer(out["fades"], ">u2").astype(int); keys, n = f[0], f[1]
    final[f[2:2 + n]] = f[2 + n + keys + (keys - 1) * n:][:n]
    q = [kept[g] for g in events[-1][1:]]; last_maps = q[0] + q[2] + q[1] + q[3]
out["sky"] = sky(out["maps"][28 * 4096:], cram) + sky(last_maps, final)

# ---------------------------------------------------------------- stage file: header, then sections
ORDER = ["road", "segset", "objs", "objidx", "models", "mips", "texinfo", "loads", "maps", "chars", "cram", "boxes", "vtypes", "spawns", "marks", "fades", "swaps", "effects", "moving", "movers", "cycles", "sprays", "sky", "tour"]
head = [nseg, len(objs), len(spawns), len(load_list), END, len(chars)]
pos, body = 4 * (len(head) + len(ORDER)), b""
for name in ORDER:
    body += b"\0" * (-(pos + len(body)) % 32)
    if name == "tour":                              # what the program changes in this file for Saturn Mode: {where, the new number}, up to a zero
        loads, info = (head[6 + ORDER.index(k)] for k in ("loads", "texinfo"))
        out[name] = b"".join(struct.pack(">4I", loads + 16 * n + 8, tour[l[4]][0], loads + 16 * n + 12, tour[l[4]][1]) for n, l in enumerate(load_list) if l[4] in tour)
        out[name] += b"".join(struct.pack(">2I", info + 12 * i + 8, wd << 16 | h) for i, (_, _, wd, h) in tour.items() if (wd, h) != texinfo[i][2:]) + bytes(4)
    head.append(pos + len(body)); body += out[name]
body += b"\0" * (-(pos + len(body)) % 2048)
data = struct.pack(f">{len(head)}I", *head) + body
assert len(data) <= 0x7A000 and max(len(tex), ARCADE_TEX + (0 if STAGE < 21 else 0x26800)) <= 0xF5000, ("stage too big for work RAM", len(data), len(tex))
open(f"{OUT}/STAGE{STAGE:02d}.BIN", "wb").write(data)
open(f"{OUT}/STAGE{STAGE:02d}.TEX", "wb").write(tex + b"\0" * (-len(tex) % 2048))
print("stage file", len(data), "textures", len(tex))
