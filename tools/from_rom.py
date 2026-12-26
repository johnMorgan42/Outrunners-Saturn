"""Rebuilds the arcade's colours and background layouts from the ROMs.

data/arcade.npz says where in the ROMs each piece is and where it goes. It holds places and lengths, not the pieces themselves:
rows of (from, length), one after the other for one long list of 16-bit words, which is then cut into named arrays.
from >= 0: a place in dictionary(), or, behind its end, in the list itself as far as it is built. from < 0: a run of numbers that
begins with -1 - from and goes up by the row's third number (0 or 1)."""
import numpy as np
from extract_orunners import unpack, PAGES, PAGE_COUNT


def recolour(v):
    """The arcade keeps colours as xBGRBBBBGGGGRRRR, its palette memory shows them as xBBBBBGGGGGRRRRR."""
    v = v.astype(np.uint32)
    return ((v & 0x8000) | v >> 12 & 1 | (v & 15) << 1 | (v >> 13 & 1) << 5 | (v >> 4 & 15) << 6 | (v >> 14 & 1) << 10 | (v >> 8 & 15) << 11).astype(np.uint16)


def dictionary(prog):
    """The program ROM as words, from even and from odd places, as they are and as colours; and the unpacked background pages."""
    even, odd = np.frombuffer(prog, "<u2"), np.frombuffer(prog[1:-1], "<u2"); pages, p = [], PAGES
    for _ in range(PAGE_COUNT):
        d, n = unpack(prog, p); pages.append(np.frombuffer(d[:len(d) & ~1], "<u2")); p += n
    return np.concatenate([even, recolour(even), odd, recolour(odd), *pages])


def rebuild(prog, recipe):
    """{name: array}"""
    d = dictionary(prog); size = len(d); total = int(recipe["rows"][:, 1].sum()); buf = np.concatenate([d, np.zeros(total, np.uint16)]); at = size
    for src, n, step in recipe["rows"].tolist():
        if src < 0: buf[at:at + n] = (-1 - src + step * np.arange(n)) & 0xFFFF
        elif src + n <= at: buf[at:at + n] = buf[src:src + n]
        else:                                               # it overlaps itself: a pattern that goes on
            buf[at:at + n] = np.resize(buf[src:at], n)
        at += n
    out, at = {}, size
    for name, shape in zip(recipe["names"].tolist(), recipe["shapes"].tolist()):
        shape = [k for k in shape if k]; n = int(np.prod(shape)); out[name] = buf[at:at + n].reshape(shape).copy(); at += n
    return out
