#!/usr/bin/env python3
"""Render OutRunners models in colour and export the course data.

usage: render_world.py orunners.zip OUTDIR
Keep extract_orunners.py in the same folder. Needs numpy and Pillow.

Tables used (V60 addresses):
  0x34138 model -> frames -> parts {flags, sprite*3, y, x}
  0x32BA4 palette set -> one palette word per part
  0x31DDC stage -> sprite palette block, 0x3CC00 stage -> road script
  0x20800 zone  -> scenery events {road segment, 0, handler, object data}
"""
import csv, math, os, sys
import numpy as np
from PIL import Image, ImageDraw
from extract_orunners import load, SPRITE_TABLE, SPRITE_COUNT

STAGES, BG = 31, (70, 90, 120, 255)
# Handlers whose object data starts {model, palette set, flags, ...}
SIMPLE = {0x1287C, 0x129AB, 0x12B84, 0x12DB7, 0x12BAE, 0x12AF4, 0x12ACF, 0x129F4}


class Rom:
    def __init__(self, path):
        self.b, _, self.spr, _ = load(path)
        lut = np.zeros(0x8000, int)                    # indirect palettes copied to sprite RAM
        for ram, rom, size in ((0x1000, 0x107020, 0x2400), (0x3400, 0x10C44, 0x180)):
            lut[ram // 2:(ram + size) // 2] = np.frombuffer(self.b, "<u2", size // 2, rom)
        self.lut, self.models = lut, 0
        while 0x30000 < self.u32(0x34138 + 4 * self.models) < 0x200000:
            self.models += 1

    def u32(self, a): return int.from_bytes(self.b[a:a + 4], "little")
    def u16(self, a): return int.from_bytes(self.b[a:a + 2], "little")
    def s16(self, a): return int.from_bytes(self.b[a:a + 2], "little", signed=True)
    def s8(self, a): return int.from_bytes(self.b[a:a + 1], "little", signed=True)

    def palette(self, stage):
        pal = np.zeros((0x2000, 3), np.uint8)
        for p in (0x153904, 0x3153C, 0x31740, self.u32(0x31DDC + 4 * stage)):
            first, size = (self.u16(p) - 0x8000) // 2, self.u16(p + 2)
            v = np.frombuffer(self.b, "<u2", size // 2, p + 4).astype(int)
            # upper half of palette RAM: xBGRBBBBGGGGRRRR, low bit of each channel on top
            rgb = np.stack([v >> 12 & 1 | v << 1 & 30, v >> 13 & 1 | v >> 3 & 30, v >> 14 & 1 | v >> 7 & 30], -1)
            pal[first:first + len(v)] = rgb * 255 // 31
        return pal

    def part(self, cmd, index, word, pal):
        p = SPRITE_TABLE + 12 * index
        size, off, _, bank, _, hi = (self.u16(p + 2 * k) for k in range(6))
        at, wb, rows = off | bank << 4 | (hi >> 13 & 1 | hi >> 15 << 1) << 20, size & 255, size >> 8
        wide = cmd & 0x200
        if wide:
            g = self.spr[at * 4:(at + wb * rows) * 4].reshape(rows, wb * 4).astype(int)
        else:
            d = self.spr[at * 4:(at + (wb >> 1) * rows) * 4]
            g = np.stack([d >> 4, d & 15], -1).reshape(rows, -1).astype(int)
        show = np.ones(g.shape, bool) if cmd & 0x100 else g != (255 if wide else 15)
        if cmd & 0x2000:
            t = self.lut[8 * (word & 0x1FFF):8 * (word & 0x1FFF) + 16]
            c = t[g >> 4] & 0xFFF0 | g & 15 if wide else t[g]
            clear = 0xFF0 if wide else 0xFFF
            shadow = (c & 0xFFF) == 0xFFE if not wide else np.zeros(g.shape, bool)
            show &= (c & clear) != clear
        else:
            c = word & (0x7F00 if wide else 0x7FF0) | g
            shadow = (c & 0xFFF) == 0xFFE
            show &= g != 0
        rgb = pal[c & 0xFFF].copy()
        rgb[shadow] = 0
        im = np.dstack([rgb, np.where(show, np.where(shadow, 110, 255), 0).astype(np.uint8)])
        if cmd & 0x40: im = im[:, ::-1]
        if cmd & 0x80: im = im[::-1]
        return Image.fromarray(im.copy(), "RGBA")

    def model(self, m, palset, pal, frame=0):
        p, words = self.u32(self.u32(0x34138 + 4 * m) + 4 + 4 * frame), self.u32(0x32BA4 + 4 * palset)
        n, parts = self.u16(p), []
        if not 0 < n < 40:
            return None
        for k in range(n):
            q = p + 2 + 8 * k
            cmd, idx, y, x = self.u16(q), self.u16(q + 2) // 3, self.s16(q + 4), self.s16(q + 6)
            if idx >= SPRITE_COUNT:
                return None
            im = self.part(cmd, idx, self.u16(words + 2 * k), pal)
            shift = lambda size, how: {1: size - 1, 2: 0}.get(how, (size - 1) // 2)
            parts.append((x - shift(im.width, cmd & 3), y - shift(im.height, cmd >> 2 & 3), im))
        x0, y0 = min(a[0] for a in parts), min(a[1] for a in parts)
        w = max(x + i.width for x, _, i in parts) - x0
        h = max(y + i.height for _, y, i in parts) - y0
        if w > 900 or h > 700:
            return None
        out = Image.new("RGBA", (w, h))
        for x, y, i in parts:
            out.alpha_composite(i, (x - x0, y - y0))
        return out

    def road(self, stage):
        """Runs of (segments, pitch rate, turn rate, half-width code, flag) up to the fork or end."""
        p, runs, nxt = self.u32(0x3CC00 + 4 * stage), [], ()
        while True:
            n = self.s16(p)
            if n > 0:
                runs.append((n, self.s8(p + 2), self.s8(p + 3), self.b[p + 4], self.b[p + 5])); p += 6
                continue
            p += 2
            if n == 0: break
            if n == -1: p = self.u32(p)
            elif n == -2: nxt = (self.b[p], self.b[p + 1]); break
            elif n in (-3, -5): p += 4
            elif n == -4: p += 2
            elif n != -6: raise ValueError(f"stage {stage}: command {n}")
        return runs, nxt

    def scenery(self, zone):
        p, out = self.u32(0x20800 + 4 * zone), []
        while self.u16(p + 2) == 0:
            out.append((self.u16(p), self.u32(p + 4), self.u32(p + 8))); p += 12
        return out, self.u16(p)


def sheet(images, path, width=2000, bg=BG):
    rows, x, y, tall = [], 0, 0, 0
    for i in images:
        if x + i.width > width:
            x, y, tall = 0, y + tall + 4, 0
        rows.append((i, x, y)); x += i.width + 4; tall = max(tall, i.height)
    c = Image.new("RGBA", (width, y + tall), bg)
    for i, x, y in rows:
        c.alpha_composite(i, (x, y))
    c.convert("RGB").save(path)


def main():
    rom, out = Rom(sys.argv[1]), sys.argv[2]
    os.makedirs(out, exist_ok=True)
    pals = [rom.palette(s) for s in range(STAGES)]
    seen, skipped = {}, 0
    with open(f"{out}/scenery.csv", "w", newline="") as f:
        c = csv.writer(f)
        c.writerow("stage segment handler object_data model palette_set side_offset height_offset spacing repeats road_side".split())
        for s in range(STAGES):
            for seg, fn, d in rom.scenery(s)[0]:
                row = [s, seg, hex(fn), hex(d)]
                if fn in SIMPLE:
                    m, p = rom.u16(d), rom.u16(d + (4 if fn == 0x12BAE else 2))
                    side, height, spacing, repeats = (rom.s16(d + 8 + 2 * k) for k in range(4))
                    if fn == 0x12BAE:                  # height is fixed in its code, no repeats
                        height, spacing, repeats = -256 if m == 0x165 else 0, "", ""
                    elif fn == 0x12DB7:                # these two words mean something else here
                        spacing, repeats = "", ""
                    if m < rom.models and p < 753:
                        seen.setdefault((m, p), s)
                        # road_side: road half-widths added to side_offset, negative = left
                        row += [m, p, side, height, spacing, repeats, (rom.b[d + 7] ^ 128) - 128]
                c.writerow(row)
    pics = []
    for (m, p), s in sorted(seen.items(), key=lambda k: (k[1], k[0])):
        try: i = rom.model(m, p, pals[s])
        except (IndexError, ValueError): i = None
        if i is None: skipped += 1; continue
        pics.append(i.resize((max(1, i.width // 2), max(1, i.height // 2)), Image.LANCZOS))
    half = len(pics) // 2
    sheet(pics[:half], f"{out}/scenery-colour-1.png"); sheet(pics[half:], f"{out}/scenery-colour-2.png")
    cars = []
    for car in range(8):
        m, p = rom.u16(0x926C + 2 * car), rom.u16(0x9510 + 2 * car)
        cars += [i for i in (rom.model(m, p, pals[0], k) for k in (2, 7, 0)) if i]
    sheet(cars, f"{out}/player-cars.png", 700)
    print(rom.models, "models;", len(seen), "scenery model/palette pairs;", skipped, "not drawn;", len(cars), "car views")

    grid, cell = Image.new("RGB", (8 * 250, 4 * 260), (24, 28, 36)), 250
    d = ImageDraw.Draw(grid)
    with open(f"{out}/road.csv", "w", newline="") as f:
        c = csv.writer(f); c.writerow("stage run segments pitch_rate turn_rate width flag next_left next_right".split())
        for s in range(STAGES):
            runs, nxt = rom.road(s)
            end = rom.scenery(s)[1]
            c.writerows([s, k, *r, *(nxt or ("", ""))] for k, r in enumerate(runs))
            yaw, x, y, pts = 0, 0.0, 0.0, [(0, 0)]
            for n, _, turn, *_ in runs:
                for _ in range(n):
                    if len(pts) > end: break
                    yaw += turn                       # 4096 units to a full circle, positive = right
                    x += math.sin(yaw * math.tau / 4096); y -= math.cos(yaw * math.tau / 4096)
                    pts.append((x, y))
            a = np.array(pts); a -= a.min(0); k = 200 / max(a.max(), 1); ox, oy = s % 8 * cell + 25, s // 8 * 260 + 35
            q = [(ox + px * k, oy + py * k) for px, py in a]
            d.line(q, fill=(250, 200, 60), width=4)
            d.ellipse([q[0][0] - 5, q[0][1] - 5, q[0][0] + 5, q[0][1] + 5], fill=(80, 220, 120))
            d.text((s % 8 * cell + 8, s // 8 * 260 + 6), f"stage {s}" + (f"  ->  {nxt[0]} / {nxt[1]}" if nxt else "  (finish)"), fill=(230, 230, 230), font_size=16)
            total = sum(r[0] for r in runs)
            print(s, total, end, nxt, end=" | ")
    print(); grid.save(f"{out}/course-maps.png")


if __name__ == "__main__":
    main()
