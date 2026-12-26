#!/usr/bin/env python3
"""The portrait of Virtua Formula, lit like the arcade's portraits of its cars, and the picture it is loaded with.

usage: portrait.py VRDX.32x GENDIR        (GENDIR holds PORT0.BIN, IDLE.BIN and LOAD0.BIN)
Writes PORT8.BIN: 256 colours, 320 x 224 pixels. The checked border is the one of PORT0.BIN."""
import sys
import numpy as np
from PIL import Image
from formula import RGB, Car, about

BOX = 16, 24, 288, 144                                      # where the picture lies in the border
FINE = 3
LAMP = np.array((-.55, .85, -.75)) / np.linalg.norm((-.55, .85, -.75))


def corners(points, faces, crease=52):
    """Normals at the corners of every face: rounded between faces that meet at a small angle"""
    flat = []
    for flags, _, c, n in faces:
        p = points[list(c)]; m = np.cross(p[2] - p[0], p[3] - p[1]) if c[3] != c[2] else np.cross(p[1] - p[0], p[2] - p[0])
        flat.append(m / max(np.linalg.norm(m), 1e-9))
    at = {}
    for i, (_, _, c, _) in enumerate(faces):
        for k in set(c): at.setdefault(tuple(points[k].round()), []).append(i)
    out = []
    for i, (_, _, c, _) in enumerate(faces):
        r = []
        for k in c:
            s = sum(flat[j] for j in at[tuple(points[k].round())] if flat[i] @ flat[j] > np.cos(np.radians(crease))); r.append(s / np.linalg.norm(s) if np.linalg.norm(s) > 0 else flat[i])
        out.append(np.array(r))
    return out


def raster(size, tris):
    """tris: (x, y, 1 / z, values at the corners, number). Returns the nearest one's values and number for each pixel."""
    W, H = size; depth = np.zeros((H, W)); number = np.full((H, W), -1); value = np.zeros((H, W, 6))
    for X, Y, K, V, i in tris:
        d = (X[1] - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (Y[1] - Y[0])
        x0, x1 = max(0, int(X.min())), min(W, int(X.max()) + 2); y0, y1 = max(0, int(Y.min())), min(H, int(Y.max()) + 2)
        if abs(d) < 1e-9 or x0 >= x1 or y0 >= y1: continue
        gx, gy = np.arange(x0, x1)[None] + .5, np.arange(y0, y1)[:, None] + .5
        b = ((gx - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (gy - Y[0])) / d; c = ((X[1] - X[0]) * (gy - Y[0]) - (gx - X[0]) * (Y[1] - Y[0])) / d
        a = 1 - b - c; k = a * K[0] + b * K[1] + c * K[2]; s = np.s_[y0:y1, x0:x1]; m = (a >= 0) & (b >= 0) & (c >= 0) & (k > depth[s] * 1.00005)
        if not m.any(): continue
        v = (a[..., None] * K[0] * V[0] + b[..., None] * K[1] * V[1] + c[..., None] * K[2] * V[2]) / np.maximum(k, 1e-12)[..., None]
        depth[s][m] = k[m]; number[s][m] = i; value[s][m] = v[m]
    return number, value


def three(faces):
    for i, (_, _, c, _) in enumerate(faces):
        yield i, (0, 1, 2), c
        if c[3] != c[2]: yield i, (0, 2, 3), c


def portrait(car, yaw=36, pitch=13, eye=(270, 440, 7600), focus=1.95, roll=5):
    points, faces = car.points, car.faces; normals = corners(points, faces); W, H = BOX[2] * FINE, BOX[3] * FINE
    view = about(2, roll) @ about(0, -pitch) @ about(1, yaw); f = focus * W; home = np.array((0, eye[1], 0))
    q = (points - home) @ view.T + (eye[0], 0, eye[2]); x, y, k = W / 2 + f * q[:, 0] / q[:, 2], H / 2 - f * q[:, 1] / q[:, 2], 1 / q[:, 2]
    number, value = raster((W, H), [(x[[c[j] for j in t]], y[[c[j] for j in t]], k[[c[j] for j in t]], np.hstack([points[[c[j] for j in t]], normals[i][list(t)]]), i) for i, t, c in three(faces)])
    # the ground and the sky behind it
    camera = home - np.array((eye[0], 0, eye[2])) @ view; gx, gy = np.meshgrid(np.arange(W) + .5, np.arange(H) + .5)
    ray = np.stack([(gx - W / 2) / f, (H / 2 - gy) / f, np.ones((H, W))], -1) @ view; far = -camera[1] / np.where(ray[..., 1] < -1e-4, ray[..., 1], -1e-4); down = (ray[..., 1] < -1e-4) & (far < 60000)
    ground = camera + ray * far[..., None]; hit = number >= 0; place = np.where(hit[..., None], value[..., :3], ground)
    # what the lamp sees
    side = np.cross(LAMP, (0, 1, 0)); side /= np.linalg.norm(side); up = np.cross(side, LAMP); S, scale = 1400, .19
    lit = lambda p: (S / 2 + p @ side * scale, S / 2 - p @ up * scale, p @ LAMP)
    lx, ly, lz = lit(points); _, seen = raster((S, S), [(lx[[c[j] for j in t]], ly[[c[j] for j in t]], 1e5 + lz[[c[j] for j in t]], np.repeat(lz[[c[j] for j in t]][:, None], 6, 1), i) for i, t, c in three(faces)])
    height = np.where(seen[..., 0] == 0, -1e9, seen[..., 0]); shade = np.zeros((H, W)); px, py, pz = lit(place)
    for dx in (-3, 0, 3):
        for dy in (-3, 0, 3): shade += height[np.clip(py + dy, 0, S - 1).astype(int), np.clip(px + dx, 0, S - 1).astype(int)] > pz + 28
    sun = 1 - shade / 9
    # light
    n = value[..., 3:]; n = n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9); to = camera - place; to /= np.linalg.norm(to, axis=-1, keepdims=True)
    n = np.where((n * to).sum(-1, keepdims=True) < 0, -n, n); tone = np.array([(RGB[c >> 8] + RGB[min((c >> 8) + 1, len(RGB) - 1)]) / 2 if c & 1 else RGB[c >> 8] for _, c, _, _ in faces]) / 31
    base = (tone[number] ** 1.6) * hit[..., None]; dull = np.array([f[3] is not None for f in faces])[number] & hit
    half = LAMP + to; half /= np.linalg.norm(half, axis=-1, keepdims=True); shine = np.clip((n * half).sum(-1), 0, 1); face = np.clip(n @ LAMP, 0, 1); edge = 1 - np.clip((n * to).sum(-1), 0, 1)
    mirror = 2 * (n * to).sum(-1, keepdims=True) * n - to; above = np.clip(mirror[..., 1], 0, 1)                     # a blue sky mirrored in the paint
    c = base * (.20 + .12 * n[..., 1:2] + 1.35 * (face * sun)[..., None]) + np.where(dull, .12, 1)[..., None] * ((1.1 * shine ** 40 + .30 * shine ** 7) * sun)[..., None] * (1, .95, .85) + np.where(dull, 0, .04 + .3 * edge ** 3)[..., None] * above[..., None] * (.35, .5, 1)
    grain = np.sin(ground[..., 0] * .004 + 2 * np.sin(ground[..., 2] * .0011)) * .5 + np.sin(ground[..., 2] * .013 + ground[..., 0] * .002) * .3; away = np.clip(far / 16000, 0, 1)
    road = np.array((.010, .018, .095)) * (1.25 + .16 * grain * (1 - away))[..., None] * (.22 + .78 * sun)[..., None] + np.array((.006, .010, .07)) * away[..., None] + np.array((.10, .16, .36)) * (np.exp(-((ground - (-2600, 0, -1200)) ** 2).sum(-1) / 9e6) * sun * .6)[..., None]
    rise = np.clip(1 - gy / H * 1.6, 0, 1)[..., None]; sky = np.array((.008, .008, .09)) * rise + np.array((.02, .03, .24)) * (1 - rise)
    c = np.where(hit[..., None], c, np.where(down[..., None], road, sky)); c = np.clip(c, 0, 1) ** (1 / 1.75)
    return (c.reshape(BOX[3], FINE, BOX[2], FINE, 3).mean((1, 3)) * 31 + .5).astype(int)


def pack(im):
    """15-bit colours to 255 of them and a byte for each pixel"""
    rgb = np.stack([im & 31, im >> 5 & 31, im >> 10 & 31], -1); used, n = np.unique(im, return_counts=True)
    if len(used) > 255:
        q = Image.fromarray((rgb * 8).astype("u1")).quantize(255, Image.Quantize.MEDIANCUT, kmeans=3, dither=Image.Dither.NONE); p = (np.array((q.getpalette() + [0] * 765)[:765]).reshape(255, 3) + 4) // 8
        p = np.minimum(p, 31); return np.r_[0, p @ (1, 32, 1024)].astype(">u2").tobytes() + (np.array(q) + 1).astype("u1").tobytes()
    return np.r_[0, used, [0] * (255 - len(used))].astype(">u2").tobytes() + (np.searchsorted(used, im) + 1).astype("u1").tobytes()


if __name__ == "__main__":
    b = open(f"{sys.argv[2]}/PORT0.BIN", "rb").read(); im = np.frombuffer(b[:512], ">u2").astype(int)[np.frombuffer(b[512:], "u1").reshape(224, 320)]
    x, y, w, h = BOX; im[y:y + h, x:x + w] = portrait(Car(open(sys.argv[1], "rb").read())) @ (1, 32, 1024)
    open(f"{sys.argv[2]}/PORT8.BIN", "wb").write(pack(im))
