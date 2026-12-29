#!/usr/bin/env python3
"""Rebuilds what the converters need to know of the running arcade game, from the ROMs. usage: make_ref.py orunners.zip REFDIR
Colours and background layouts come out of the ROMs by the recipe in data/arcade.npz (see from_rom.py). Where things stood on the screen, and
when, was measured in the arcade game: data/measured.npz. The pictures of the world map are put together here from both."""
import os, sys, zipfile
import numpy as np
from PIL import Image
import from_rom, render_world
from extract_orunners import load, tile_pixels

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../data")
FORKS = [(24, 108), (75, 108), (121, 129), (167, 150), (213, 171)]         # those that convert_map.py cuts the signs out at
CHECKPOINT = {197: (9632, -20, -11), 203: (9625, -19, -11), 193: (9626, -20, -11), 196: (9631, -21, -3), 194: (9628, -20, -11),
              201: (9630, -20, -11), 195: (9629, -19, -11)}                # field: picture of the turning sign, its place from a fork (y, x)
FINISH, GLOBE = 9633, 9326
# Beside every other strip of the road the grass has two rows of colours of its own (0x1130, 0x1140). In both Switzerlands and in Germany after the first,
# arcade.npz still has the sand of the opening stage there. In the running game they are the same green as in the other Germany.
GRASS, SANDY, GREEN = slice(0x1130, 0x1150), (9, 16, 27), 17


def recolour_back(v):
    """The other way round than from_rom.recolour(): from the palette memory's order to the ROM's"""
    v = v.astype(np.uint32)
    return (v & 0x8000 | (v & 1) << 12 | v >> 1 & 15 | (v >> 5 & 1) << 13 | (v >> 6 & 15) << 4 | (v >> 10 & 1) << 14 | (v >> 11 & 15) << 8).astype(np.uint16)


def page(vram, g, px):
    w = vram[g * 512:g * 512 + 512].astype(int).reshape(16, 32); t = px[8192 + (w & 0x1FFF)]
    t = np.where((w >> 14 & 1)[..., None, None] == 1, t[..., ::-1], t); t = np.where((w >> 15 & 1)[..., None, None] == 1, t[..., ::-1, :], t)
    return np.where(t & 15, t | ((w >> 4 & 0x1FF) >> 1 << 4)[..., None, None], 0).swapaxes(1, 2).reshape(256, 512)


def world_map(rom, px, z, out):
    """The map as it is shown before a race, from the east and from the west, and with the signs on it"""
    rom.lut = z["lut"].astype(int); rec = z["items"]; plain, colours = [], []
    for side, scroll in ((0, (384, 360)), (1, (424, 80))):
        u = z[f"pal{side}"].astype(int) & 0x7FFF; rgb = (np.stack([u & 31, u >> 5 & 31, u >> 10 & 31], -1) * 255 // 31).astype(np.uint8)
        im = np.zeros((224, 320), int)
        for x, (a, b) in zip(scroll, ((1, 2), (3, 4))):                    # the land, then the roads
            w = np.hstack([page(z[f"vid{side}"], g, px) for g in (a, b)])[:224, x:x + 320]; im = np.where(w, w, im)
        plain.append(np.where(im[..., None], rgb[0x1000 + im], 0).astype(np.uint8)); colours.append(rgb[:0x1000])

    def put(im, side, n, y, x):
        r = next(r for r in rec.tolist() if r[5] == n)                     # its colours, as in the recording
        cmd, word = (0x134, 0x1010) if n == GLOBE else (r[4] & ~0xC0, r[10])
        s = np.array(rom.part(cmd, n, word, colours[side])); h, w = s.shape[:2]; y1, x0, x1 = min(y + h, 224), max(x, 0), min(x + w, 320)
        s = s[:y1 - y, x0 - x:x1 - x]; on = s[..., 3] == 255; im[y:y1, x0:x1][on] = s[..., :3][on]

    pics = {"east_plain": plain[0], "west_plain": plain[1]}
    for f, (n, dy, dx) in CHECKPOINT.items():
        im = pics[f"east_{f}"] = plain[0].copy()
        for x, y in FORKS: put(im, 0, n, y + dy, x + dx)
    put(pics["east_193"], 0, FINISH, 171, 218)
    for side, name, x in ((0, "east_215", -79), (1, "west_215", 201)): pics[name] = plain[side].copy(); put(pics[name], side, GLOBE, 164, x)
    for name, im in pics.items(): Image.fromarray(im & 0xF8).save(f"{out}/map/{name}.png")


def board(first, turn):
    """The plate behind AUTOMATIC and MANUAL: a border, a ring of four colours that run round it, and a check of 4 x 4 dots"""
    b = np.ones((84, 76), np.uint8); b[1:-1, 1:-1] = 2; y, x = np.mgrid[:76, :68] // 4; b[4:80, 4:72] = np.array(first)[(x + turn * y) % 4]
    def run(start, step, n, half): return 3 + (start + step * ((np.arange(n) + half) // 2)) % 4
    b[3, 3:73] = run(0, turn, 70, 0); b[80, 3:73] = run(3, -turn, 70, 0); b[3:80, 3] = run(0, -turn, 77, 1); b[3:80, 72] = run(2, turn, 77, 1)
    return b


def make(zip_path, out):
    os.makedirs(f"{out}/map", exist_ok=True); os.makedirs(f"{out}/menu", exist_ok=True)
    prog, gfx = load(zip_path)[:2]; made = from_rom.rebuild(prog, np.load(f"{DATA}/arcade.npz")); files = {}
    for stage in SANDY: made[f"pal{stage}"][GRASS] = made[f"pal{GREEN}"][GRASS]
    for name, a in made.items():
        if name.startswith("pal"): np.concatenate([a, recolour_back(a)]).astype("<u2").tofile(f"{out}/{name}.bin")
        elif name.startswith("vram"): a.astype("<u2").tofile(f"{out}/{name}.bin")
        else: f, k = name.split(":"); files.setdefault(f, {})[k] = a
    np.concatenate([made["pal0"], recolour_back(made["pal0"])]).astype("<u2").tofile(f"{out}/hud_pal.bin")
    measured = np.load(f"{DATA}/measured.npz")
    for name in measured.files: f, k = name.split(":"); files.setdefault(f, {})[k] = measured[name]
    files["menu/board"] |= {"auto": board([7, 10, 9, 8], 1), "manual": board([10, 7, 9, 8], -1)}
    for f, arrays in files.items(): np.savez(f"{out}/{f}.npz", **arrays)
    world_map(render_world.Rom(zip_path), tile_pixels(gfx), files["map/close"], out)


if __name__ == "__main__": make(*sys.argv[1:3])
