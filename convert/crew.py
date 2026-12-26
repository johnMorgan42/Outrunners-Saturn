#!/usr/bin/env python3
"""The crew of Virtua Formula for the name entry's certificate: its car seen from behind, its driver and a mechanic who waves the flag.
usage: crew.py "Virtua Racing Deluxe.bin" name8.npz      convert_name.py adds them as the ninth crew when REFDIR/menu/name8.npz is there."""
import sys
import numpy as np
import formula, pit

TALL = 100                                                  # rows of a standing man
rom = open(sys.argv[1], "rb").read(); men = [formula.read(rom, pit.LEFT[0])] + pit.people(rom, None)[0]        # the first one just stands


def figure(moment, degrees, suit=False):
    p, f = men[moment]; q = p - ((p[:, 0].min() + p[:, 0].max()) / 2, p[:, 1].min(), (p[:, 2].min() + p[:, 2].max()) / 2)
    if suit: f = [(a, pit.SUIT.get(b >> 8, b >> 8) << 8, c, d) for a, b, c, d in f]
    return q, f, formula.about(1, degrees)


def picture(points, faces, turn, focus, **more):
    v = formula.draw(points, faces, turn, focus=focus, size=(480, 480), **more)
    rows, cols = np.nonzero((v != -1).any(1))[0], np.nonzero((v != -1).any(0))[0]
    return v[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]


def fit(points, faces, turn, size, axis, **more):
    """The same, as large as asked for along one axis"""
    f = formula.FOCUS
    for _ in range(3): f *= size / picture(points, faces, turn, f, **more).shape[axis]
    return picture(points, faces, turn, f, **more), f


points, faces = formula.Car(rom).turned(0)
car, _ = fit(points, faces, formula.about(1, 180 - 22) , 104, 1, tilt=formula.TILT + 6, ground=0)
driver, size = fit(*figure(0, 105, True), TALL, 0, tilt=3)
mechanic = picture(*figure(27, 0), size, tilt=3)             # as large as the driver
print("car", car.shape, "driver", driver.shape, "mechanic", mechanic.shape)
np.savez_compressed(sys.argv[2], car=car.astype(np.int32), first=driver.astype(np.int32), second=mechanic.astype(np.int32),
                    places=np.array([[76, 201], [42, 204], [110, 205]]))      # bottom middle of each on the screen
