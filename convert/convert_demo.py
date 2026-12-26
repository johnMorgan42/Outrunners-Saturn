#!/usr/bin/env python3
"""The three hints of the demo race as character graphics for the text layer.

usage: convert_demo.py ROM.zip TOOLSDIR OUTDIR REFDIR [PREVIEW.png]
Writes OUTDIR/DEMO.BIN, big endian: u32 where things start: 0-2 the pages, 3 six patches, 4 letters, 5 the radio's text (u8 letter, 255 at its end).
A page is {u32 bytes of tiles, u16 first tile of the radio's display, u16 its ink}, BANKS x 16 colours (the first is the bank's number),
40 x 28 cells {bank << 12 | tile} and the tiles, which go behind the 64 letters. A patch is 12 rows of 14 cells, from column 3 and
row 9: the hand's three places, up and pressing. A letter is 11 lines of 16 bits.
"""
import struct, sys
import numpy as np
from PIL import Image
VIEW = sys.argv.pop() if len(sys.argv) > 5 else None
REF = sys.argv.pop()
from convert_car import rom, OUT
z = np.load(f"{REF}/menu/demo.npz"); raw = z["pal"].astype(int) & 0x7FFF; rom.lut = z["lut"].astype(int)
PAL = (np.stack([raw & 31, raw >> 5 & 31, raw >> 10 & 31], -1) * 255 // 31).astype(np.uint8)
BANK = [0x7B, 0x7C, 0x7D, 0x7E, 0x5E, 0x5F]
BLANK = 0


def part(i, word):
    im = np.array(rom.part(0, i, word, PAL)).astype(int); c = (im[..., :3] * 31 + 127) // 255
    return np.where(im[..., 3] == 0, -1, np.where(im[..., 3] == 110, 0, c[..., 0] | c[..., 1] << 5 | c[..., 2] << 10))


class Page:
    def __init__(s): s.colour = np.full((224, 320), -1); s.word = np.zeros((224, 320), int)
    def put(s, i, word, x, y, middle=False):
        v = part(i, word); h, w = v.shape; x0, y0 = x - (w - 1) // 2, y - h // 2 if middle else y - h + 1
        a, b = s.colour[y0:y0 + h, x0:x0 + w], s.word[y0:y0 + h, x0:x0 + w]; b[v >= 0] = word; a[v >= 0] = v[v >= 0]
    def copy(s): p = Page(); p.colour, p.word = s.colour.copy(), s.word.copy(); return p


def pack(pages, display=False):
    """One set of tiles for some pages. A tile whose colours come from two pictures gets the bank that suits it best."""
    banks, words = {}, sorted({int(w) for p in pages for w in np.unique(p.word) if w})
    for w in words: banks[w] = sorted({int(c) for p in pages for c in np.unique(p.colour[(p.word == w) & (p.colour >= 0)])}); assert len(banks[w]) <= 15, (hex(w), len(banks[w]))
    rgb = lambda c: np.array([c & 31, c >> 5 & 31, c >> 10 & 31]); tiles, index, maps = [], {}, []; first = 0
    def tile(cols, ws, own):
        solid = cols >= 0
        if not solid.any(): return BLANK
        best = None
        for w in {int(x) for x in ws[solid]}:
            q = np.zeros((8, 8), np.uint8); err = 0
            for c in np.unique(cols[solid]):
                d = [int(((rgb(int(c)) - rgb(k)) ** 2).sum()) for k in banks[w]]; q[cols == c] = 1 + int(np.argmin(d)); err += min(d) * int((cols == c).sum())
            if best is None or err < best[0]: best = (err, w, q)
        _, w, q = best; k = (q[:, ::2] << 4 | q[:, 1::2]).tobytes()
        if own or k not in index: index[k] = len(tiles); tiles.append(k)
        return words.index(w) + 1 << 12 | index[k] + 64
    if display:                                     # 8 x 2 tiles of its own in the radio's display
        for y in (48, 56):
            for x in range(48, 112, 8): tile(pages[0].colour[y:y + 8, x:x + 8], pages[0].word[y:y + 8, x:x + 8], True)
        index.clear()
    for p in pages:
        m = np.array([[tile(p.colour[y:y + 8, x:x + 8], p.word[y:y + 8, x:x + 8], False) for x in range(0, 320, 8)] for y in range(0, 224, 8)])
        if display:
            for j in range(16): m[6 + j // 8, 6 + j % 8] = words.index(0x11D0) + 1 << 12 | 64 + j
        maps.append(m)
    assert len(tiles) <= 448, len(tiles)
    ink = banks[0x11D0].index(min(banks[0x11D0], key=lambda c: sum(rgb(c)))) + 1 if display else 0
    pal = b"".join(np.array([BANK[k]] + banks[words[k]] + [0] * (15 - len(banks[words[k]])) if k < len(words) else [BANK[k]] + [0] * 15).astype(">u2").tobytes() for k in range(6))
    print("tiles", len(tiles), end=" ")
    return struct.pack(">IHH", 32 * len(tiles), 64, ink) + pal + maps[0].astype(">u2").tobytes() + b"".join(tiles), maps


one, two, three = Page(), Page(), Page()
for i, w, x, y in ((5669, 0x11F0, 160, 80), (5670, 0x10D0, 168, 128), (9725, 0x10D0, 52, 128)): one.put(i, w, x, y)
for i, y in ((5666, 80), (5667, 128)): two.put(i, 0x10D0, 160, y)
three.put(4039, 0x11D0, 80, 96)
for i, x, y in zip((9197, 9205, 9203, 9193, 9187, 9203, 9189, 9196, 9189, 9187, 9204), (149, 168, 184, 200, 215, 184, 200, 215, 231, 247, 263), [57] * 5 + [80] * 6): three.put(i, 0x10B0, x, y, True)
hands = []
for x, near in ((51, 51), (90, 91), (109, 107)):
    for down in (0, 1):
        p = three.copy()
        if down: p.put(4038, 0x11D0, x, 87)
        p.put(4040, 0x11E0, near, 160 - 8 * down); hands.append(p)
a, ma = pack([one]); b, mb = pack([two]); c, maps = pack([three] + hands, True)
patches = b"".join(m[9:21, 3:17].astype(">u2").tobytes() for m in maps[1:])
outside = [np.argwhere(m != maps[0]) for m in maps[1:]]; assert all((q[:, 0] >= 9).all() and (q[:, 0] < 21).all() and (q[:, 1] >= 3).all() and (q[:, 1] < 17).all() for q in outside)
text = "YOU CAN SELECT YOUR FAVORITE MUSIC !!"; letters = sorted(set(text) - {" "}); font = bytes(22)
for l in letters:
    v = part(5500 if l == "!" else 5453 + ord(l) - 65, 0x11D0); assert v.shape[0] <= 11 and v.shape[1] in (8, 16), (l, v.shape); v = np.pad(v, ((0, 0), (8 - v.shape[1] // 2,) * 2), constant_values=-1)
    v = np.pad(v, (((11 - v.shape[0]) // 2, (12 - v.shape[0]) // 2), (0, 0)), constant_values=-1); font += np.packbits(v >= 0, 1).tobytes()
said = bytes(letters.index(l) + 1 if l != " " else 0 for l in text) + b"\xff"
out = bytearray(24); at = []
for q in (a, b, c, patches, font, said): out.extend(b"\0" * (-len(out) % 4)); at.append(len(out)); out.extend(q)
out[:24] = struct.pack(">6I", *at); assert len(out) <= 0x8000, len(out)
open(f"{OUT}/DEMO.BIN", "wb").write(out); print("demo", len(out), at)
if VIEW:
    im = np.hstack([p.colour for p in (one, two, hands[1], hands[4])]); full = np.stack([im & 31, im >> 5 & 31, im >> 10 & 31], -1) * 8; full[im < 0] = (90, 90, 160)
    Image.fromarray(full.astype(np.uint8)).save(VIEW)
