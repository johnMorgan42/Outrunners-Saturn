#!/usr/bin/env python3
"""Decode the OutRunners (World, System Multi 32) ROM set.

usage: extract_orunners.py orunners.zip OUTDIR [--all-sprites]
Needs numpy and Pillow. Images are greyscale: the sprite-to-palette and
layout-to-palette links have not been traced yet.
"""
import csv, os, sys, wave, zipfile
import numpy as np
from PIL import Image

SPRITE_TABLE, SPRITE_COUNT = 0x122B74, 9785      # 12-byte records in the V60 space
PALETTE_LISTS, PALETTE_DATA = 0x13F620, 0x141894
PAGES, PAGE_COUNT = 0x110BCD, 188                # compressed 32x16 tile layouts


def interleave(z, names, width):
    return np.stack([np.frombuffer(z.read(n), np.uint8).reshape(-1, width) for n in names], 1).reshape(-1)


def load(path):
    z = zipfile.ZipFile(path)
    prog = np.zeros(0x200000, np.uint8)
    prog[:0x100000] = np.tile(interleave(z, ["epr-15620.ic37", "epr-15621.ic40"], 2), 4)
    prog[0x100000:] = interleave(z, ["mpr-15538.ic36", "mpr-15539.ic39"], 2)
    tiles = interleave(z, ["mpr-15548.ic3", "mpr-15549.ic11"], 1)
    sprites = np.concatenate([
        interleave(z, ["mpr-15540.ic14", "mpr-15542.ic15", "mpr-15544.ic10", "mpr-15546.ic38"], 2),
        interleave(z, ["mpr-15541.ic22", "mpr-15543.ic23", "mpr-15545.ic18", "mpr-15547.ic41"], 2)])
    pcm = z.read("mpr-15551.ic1") + z.read("mpr-15552.ic2")
    return prog.tobytes(), tiles, sprites, pcm


def unpack(b, p):
    """Kosinski-style LZ, control bits read from the top bit of each byte down."""
    out, start, ctl, left = bytearray(), p, 0, 0

    def bit():
        nonlocal p, ctl, left
        if not left:
            ctl, left, p = b[p], 8, p + 1
        left -= 1
        return ctl >> left & 1
    while True:
        if bit():
            out.append(b[p]); p += 1
            continue
        if bit():
            v = b[p] | b[p + 1] << 8; p += 2
            dist, n = 8192 - (v >> 3), v & 7
            if n:
                n += 2
            else:
                n = b[p]; p += 1
                if n == 0:
                    return bytes(out), p - start
                n += 1
        else:
            n = bit() * 2 + bit() + 2
            dist = 256 - b[p]; p += 1
        for _ in range(n):
            out.append(out[-dist])


def sprite_records(prog):
    w = np.frombuffer(prog, "<u2").astype(int)
    recs = []
    for i in range(SPRITE_COUNT):
        size, off, h, bank, width, hi = w[SPRITE_TABLE // 2 + i * 6:][:6]
        addr = off | bank << 4 | ((hi >> 13 & 1) | (hi >> 15) << 1) << 20
        recs.append([i, int(addr), int(size & 255), int(size >> 8), int(width), int(h)])
    starts = sorted({r[1] for r in recs})
    following = dict(zip(starts, starts[1:]))
    for r in recs:                       # 8bpp art takes twice the space before the next sprite
        r.append(8 if following.get(r[1], 0) - r[1] == r[2] * r[3] else 4)
    return recs


def sprite_image(spr, r):
    _, addr, wb, rows, *_, bpp = r
    if bpp == 8:
        g = spr[addr * 4:(addr + wb * rows) * 4].reshape(rows, wb * 4)
        return np.where(g == 255, 0, g).astype(np.uint8)
    d = spr[addr * 4:(addr + (wb >> 1) * rows) * 4]
    g = np.stack([d >> 4, d & 15], -1).reshape(rows, (wb >> 1) * 8)
    return np.where(g == 15, 0, g * 17).astype(np.uint8)


def tile_pixels(tiles):
    t = tiles.reshape(-1, 16, 8)
    n = np.stack([t >> 4, t & 15], -1).reshape(-1, 16, 16)
    return n[:, :, [0, 1, 4, 5, 2, 3, 6, 7, 8, 9, 12, 13, 10, 11, 14, 15]]


def page_image(px, words, bank):
    t = px[bank * 8192 + (words & 0x1FFF)]
    t = np.where((words >> 14 & 1)[..., None, None] == 1, t[..., ::-1], t)
    t = np.where((words >> 15 & 1)[..., None, None] == 1, t[..., ::-1, :], t)
    return t.swapaxes(1, 2).reshape(256, 512).astype(int)


def seam(g):
    if len(np.unique(g)) <= 3:
        return 9.0
    s = np.abs(g[:, 16::16] - g[:, 15:-1:16]).mean() + np.abs(g[16::16] - g[15:-1:16]).mean()
    n = np.abs(g[:, 9::16] - g[:, 8::16]).mean() + np.abs(g[9::16] - g[8::16]).mean()
    return s / (n + .5)


def sheets(images, prefix, size=(2000, 1500)):
    page, x, y, tall, n = np.zeros(size[::-1], np.uint8), 0, 0, 0, 0
    for g in images:
        h, w = g.shape
        if x + w > size[0]:
            x, y, tall = 0, y + tall + 2, 0
        if y + h > size[1]:
            Image.fromarray(page).save(f"{prefix}-{n + 1}.png")
            page[:], x, y, tall, n = 0, 0, 0, 0, n + 1
        page[y:y + h, x:x + w] = g
        x, tall = x + w + 2, max(tall, h)
    Image.fromarray(page).save(f"{prefix}-{n + 1}.png")


def palette_lists(prog):
    u32 = lambda a: int.from_bytes(prog[a:a + 4], "little")
    u16 = lambda a: int.from_bytes(prog[a:a + 2], "little")
    pal = lambda v: 0x141800 <= v < 0x150000
    a, lists, skipped = PALETTE_LISTS, [], 0
    while a < PALETTE_DATA:
        size, p, rows = u32(a), a + 4, []
        end = a + 2 + size
        if 10 <= size < 0x800:
            while p < end and pal(u32(p)):
                if pal(u32(p + 4)):
                    rows.append((u32(p), u32(p + 4), u16(p + 8), u16(p + 10))); p += 12
                else:
                    rows.append((u32(p), 0, u16(p + 4), u16(p + 6))); p += 8
        if rows and p == end:
            lists.append((a, rows)); a = end
        else:
            a += 2; skipped += 2
    print("palette lists:", len(lists), "bytes not understood:", skipped)
    return lists


def main():
    path, out = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    prog, tiles, spr, pcm = load(path)
    recs = sprite_records(prog)
    with open(f"{out}/sprites.csv", "w", newline="") as f:
        c = csv.writer(f); c.writerow("index sprite_rom_byte_offset width height draw_width draw_height bpp".split())
        c.writerows([r[0], hex(r[1] * 4), (r[2] >> (r[6] == 4)) * (8 if r[6] == 4 else 4), r[3], r[4], r[5], r[6]] for r in recs)
    sheets([sprite_image(spr, r)[::2, ::2] for r in recs if r[6] == 4 and r[3] >= 64 and r[2] >= 16], f"{out}/scenery")
    sheets([sprite_image(spr, r) for r in recs if r[6] == 8 and r[3] >= 56], f"{out}/cars")
    if "--all-sprites" in sys.argv:
        os.makedirs(f"{out}/sprites", exist_ok=True)
        for r in recs:
            Image.fromarray(sprite_image(spr, r)).save(f"{out}/sprites/{r[0]:04d}.png")
    px, p, pages = tile_pixels(tiles), PAGES, []
    for _ in range(PAGE_COUNT):
        raw, used = unpack(prog, p); p += used
        assert len(raw) == 1024
        words = np.frombuffer(raw, "<u2").astype(int).reshape(16, 32)
        # The tile bank is not in the layout, so take the one whose edges join best.
        views = [page_image(px, words, k) for k in range(4)]
        pages.append(min(views, key=seam))
    for n in range(2):
        sheet = Image.new("L", (2048, 1560))
        for i, g in enumerate(pages[n * 96:n * 96 + 96]):
            sheet.paste(Image.fromarray((g * 17).astype(np.uint8)).resize((256, 128)), (i % 8 * 256, i // 8 * 130))
        sheet.save(f"{out}/backgrounds-{n + 1}.png")
    lists = palette_lists(prog)
    with open(f"{out}/palette_lists.csv", "w", newline="") as f:
        c = csv.writer(f); c.writerow("list source second_source palette_ram_offset count_and_flags".split())
        c.writerows([hex(a), hex(s), hex(t) if t else "", hex(d), hex(n)] for a, rows in lists for s, t, d, n in rows)
    # Sample headers: 24-bit address and format, loop, inverted end. The last 1 MB window is banked.
    heads = []
    for i in range(512):
        h = pcm[i * 12:i * 12 + 12]; start = int.from_bytes(h[:3], "big")
        n = 0xFFFF - int.from_bytes(h[5:7], "big")
        heads.append((i, hex(start & 0x3FFFFF), start >> 20 & 0xFE, int.from_bytes(h[3:5], "big"), n))
    with open(f"{out}/samples.csv", "w", newline="") as f:
        c = csv.writer(f); c.writerow("index address format loop length".split()); c.writerows(heads)
    print(len(recs), "sprites;", len(pages), "pages;", len(lists), "palette lists;", len(np.unique(px.reshape(len(px), -1), axis=0)), "unique tiles")
    print("8bpp sprites", sum(r[6] == 8 for r in recs), "layouts end", hex(p))


if __name__ == "__main__":
    main()
