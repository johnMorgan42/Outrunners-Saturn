#!/usr/bin/env python3
"""The scenes at the finish for split screen: those of convert_party.py at half size.

usage: convert_show.py orunners.zip TOOLSDIR GENDIR        (after convert_two.py)
Writes GENDIR/SHOW0.BIN to SHOW7.BIN, in the format of PARTYn.BIN. Their pictures take the place of all but the first five
in DUOn.BIN. The car is a picture like the others here, with both, one or none of the crew in it.
"""
import struct
import convert_car as C
import convert_party as P
from convert_two import shrink15

LIMIT, WIDE, everybody = 0x18000, 160, C.crew             # of a file; a half shows more to the left and right than a whole screen


def car_picture(kind, seated):
    """The car as it is parked. seated: 1 the driver, 2 the other one"""
    i, (x, y) = P.parked_picture(kind), P.PARKED[kind]; x -= 160; y -= 222
    C.crew = lambda *a: [p for n, p in enumerate(everybody(*a)) if seated >> (1 - n) & 1]
    v = shrink15(C.with_crew(kind, i, C.pixels(i, C.palette_word(kind)))); C.crew = everybody
    return v, x, y


def show(kind):
    duo = open(f"{C.OUT}/DUO{kind}.BIN", "rb").read(); h = struct.unpack(">12I", duo[:48])
    first = struct.unpack_from(">II", duo, h[1] + 12 * 5)[1]; made = {}

    def half(it):
        key, flags, x, y, w, hh = it
        if key != P.CAR: return P.halved(it, made)
        else:
            key = ("car", flags); made.setdefault(key, car_picture(kind, flags)); v, cx, cy = made[key]
            return key, 0, 160 + (x + cx) // 2 - v.shape[1] // 2, 112 + (y + cy - 1) // 2 - v.shape[0], v.shape[1], v.shape[0]

    scenes = [[(sound, [half(i) for i in l]) for sound, l in P.scene(kind, lost, WIDE)] for lost in (0, 1)]
    scenes.append([(P.QUIET, [half((P.CAR, 3, 0, 0, 0, 0))])])
    keys = P.used(scenes[::-1])                         # the car with both of them first
    P.pack(f"SHOW{kind}", first, h[0] - first, LIMIT, keys, scenes, first=1, data=[C.reduce15(made[k][0]) for k in keys], whole=1)


if __name__ == "__main__":
    for k in range(8): show(k)
