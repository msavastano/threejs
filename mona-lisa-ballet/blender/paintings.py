"""Paint the room's flat art with numpy and PIL (seeded): the sfumato landscape that waits in the
empty frame, three sepia portraits and the worn rug.   python paintings.py ../assets/tex"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def fbm(r, w, h, base, octaves=5, fall=0.5):
    out = np.zeros((h, w))
    amp = 1.0
    for o in range(octaves):
        n = base * 2 ** o
        g = r.rand(max(2, int(h / w * n) + 2), n + 2)
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        out += np.asarray(im, float) / 255 * amp
        amp *= fall
    return (out - out.min()) / (out.max() - out.min())


def ridge(r, w, n, rough):
    x = np.linspace(0, 1, w)
    y = np.zeros(w)
    for k in range(1, n):
        y += np.sin(x * math.pi * 2 * k * (1 + r.rand()) + r.rand() * 7) / k ** rough
    return y / np.abs(y).max()


def landscape(path):
    r = np.random.RandomState(1503)
    W, Hh = 744, 1032
    yy = np.linspace(0, 1, Hh)[:, None]
    sky_top, sky_low = np.array([120, 142, 128.0]), np.array([196, 186, 132.0])
    img = sky_top + (sky_low - sky_top) * np.clip(yy / 0.48, 0, 1) ** 0.8
    img = np.repeat(img[:, None, :], W, 1).reshape(Hh, W, 3)
    img += (fbm(r, W, Hh, 5)[..., None] - 0.5) * 26
    X = np.arange(W)
    layers = [(0.34, 0.07, (104, 132, 128), 9, 1.0), (0.40, 0.08, (86, 118, 112), 12, 0.9), (0.47, 0.07, (84, 104, 86), 9, 1.1),
              (0.55, 0.06, (92, 92, 58), 7, 1.2), (0.64, 0.05, (78, 70, 38), 6, 1.3), (0.76, 0.04, (52, 44, 24), 5, 1.4)]
    for base, amp, col, n, rough in layers:
        top = (base + amp * ridge(r, W, n, rough)) * Hh
        mask = np.arange(Hh)[:, None] > top[None, :]
        shade = 1.0 - 0.25 * np.clip((np.arange(Hh)[:, None] - top[None, :]) / (0.2 * Hh), 0, 1)
        img = np.where(mask[..., None], np.array(col, float) * shade[..., None], img)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.2))
    d = ImageDraw.Draw(im, "RGBA")
    # the winding road on the left, the river and its bridge on the right
    pts = [(0.30 + 0.10 * math.sin(t * 9.0) * (0.3 + t), 0.56 + 0.26 * t) for t in np.linspace(0, 1, 60)]
    for i in range(len(pts) - 1):
        wd = 3 + 16 * (i / len(pts))
        d.line([(pts[i][0] * W, pts[i][1] * Hh), (pts[i + 1][0] * W, pts[i + 1][1] * Hh)], fill=(176, 142, 82, 150), width=int(wd))
    riv = [(0.98 - 0.22 * t + 0.05 * math.sin(t * 7), 0.50 + 0.20 * t) for t in np.linspace(0, 1, 50)]
    for i in range(len(riv) - 1):
        d.line([(riv[i][0] * W, riv[i][1] * Hh), (riv[i + 1][0] * W, riv[i + 1][1] * Hh)], fill=(126, 150, 140, 150), width=int(4 + 10 * i / 50))
    bx, by = 0.80 * W, 0.665 * Hh
    for k in range(4):
        d.arc([bx - 46 + k * 24, by - 9, bx - 22 + k * 24, by + 13], 180, 360, fill=(70, 58, 36, 220), width=3)
    d.line([(bx - 50, by - 9), (bx + 52, by - 9)], fill=(70, 58, 36, 220), width=3)
    # the loggia's ledge and the two column bases at the picture's edges
    d.rectangle([0, 0.86 * Hh, W, Hh], fill=(40, 32, 18, 235))
    d.rectangle([0, 0.845 * Hh, W, 0.86 * Hh], fill=(84, 68, 40, 235))
    for xx in (0.0, 0.93):
        d.ellipse([xx * W - 10, 0.80 * Hh, xx * W + 0.07 * W + 10, 0.86 * Hh], fill=(58, 46, 26, 235))
    im = im.filter(ImageFilter.GaussianBlur(1.6))
    a = np.asarray(im, float)
    crack = fbm(r, W, Hh, 60, 3, 0.6)
    a *= (1 - 0.22 * (np.abs(crack - 0.5) < 0.012))[..., None]
    a = a * np.array([1.0, 0.94, 0.74]) * 0.92                                   # yellowed varnish
    vig = 1 - 0.35 * ((np.linspace(-1, 1, W)[None, :] ** 2 + np.linspace(-1, 1, Hh)[:, None] ** 2) / 2) ** 1.2
    Image.fromarray(np.clip(a * vig[..., None], 0, 255).astype(np.uint8)).save(path)


def portrait(path, seed, w, h, kind):
    r = np.random.RandomState(seed)
    S = 3
    W, Hh = w * S, h * S
    im = Image.new("RGB", (W, Hh), (150, 124, 86))
    d = ImageDraw.Draw(im)
    d.ellipse([W * 0.06, Hh * 0.05, W * 0.94, Hh * 0.95], fill=(196, 172, 128))
    ink = (44, 30, 20)
    cx = W * 0.5
    d.ellipse([cx - W * 0.42, Hh * 0.62, cx + W * 0.42, Hh * 1.3], fill=ink)                       # shoulders
    d.polygon([(cx - W * 0.09, Hh * 0.52), (cx + W * 0.09, Hh * 0.52), (cx + W * 0.13, Hh * 0.70), (cx - W * 0.13, Hh * 0.70)], fill=(120, 96, 70))
    d.ellipse([cx - W * 0.15, Hh * 0.22, cx + W * 0.15, Hh * 0.58], fill=(150, 122, 90))             # face
    if kind == "man":
        d.pieslice([cx - W * 0.17, Hh * 0.18, cx + W * 0.17, Hh * 0.46], 180, 360, fill=ink)        # hair
        d.polygon([(cx - W * 0.10, Hh * 0.62), (cx, Hh * 0.74), (cx + W * 0.10, Hh * 0.62)], fill=(206, 190, 160))   # collar
        d.ellipse([cx - W * 0.10, Hh * 0.46, cx + W * 0.10, Hh * 0.60], fill=(66, 46, 30))           # beard
    else:
        d.ellipse([cx - W * 0.19, Hh * 0.15, cx + W * 0.19, Hh * 0.42], fill=ink)                    # hair in a bun
        d.ellipse([cx - W * 0.07, Hh * 0.10, cx + W * 0.07, Hh * 0.22], fill=ink)
        d.ellipse([cx - W * 0.13, Hh * 0.27, cx + W * 0.13, Hh * 0.56], fill=(150, 122, 90))
        d.polygon([(cx - W * 0.12, Hh * 0.64), (cx, Hh * 0.70), (cx + W * 0.12, Hh * 0.64), (cx, Hh * 0.60)], fill=(206, 190, 160))
    for sx in (-1, 1):
        d.ellipse([cx + sx * W * 0.06 - 4, Hh * 0.385, cx + sx * W * 0.06 + 4, Hh * 0.40], fill=ink)
    im = im.filter(ImageFilter.GaussianBlur(S * 1.6)).resize((w, h), Image.LANCZOS)
    a = np.asarray(im, float)
    a += (fbm(r, w, h, 8)[..., None] - 0.5) * 34 + r.randn(h, w, 1) * 5
    a *= np.array([1.0, 0.90, 0.72])
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(path)


def rug(path):
    r = np.random.RandomState(77)
    W, Hh = 1350, 875
    im = Image.new("RGB", (W, Hh), (112, 44, 34))
    d = ImageDraw.Draw(im)
    cream, navy, rose, gold = (182, 160, 122), (40, 44, 58), (150, 84, 66), (160, 118, 62)
    for inset, col, wd in ((26, cream, 10), (44, navy, 26), (78, gold, 6), (92, cream, 4)):
        d.rectangle([inset, inset, W - inset, Hh - inset], outline=col, width=wd)
    for i in range(34):                                   # border rosettes
        x = 60 + i * (W - 120) / 33
        for y in (57, Hh - 57):
            d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=rose if i % 2 else cream)
    for j in range(22):
        y = 60 + j * (Hh - 120) / 21
        for x in (57, W - 57):
            d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=rose if j % 2 else cream)
    cx, cy = W / 2, Hh / 2
    for k, (rx_, ry_, col) in enumerate(((330, 240, navy), (300, 214, cream), (285, 200, (124, 52, 40)), (170, 120, gold), (150, 104, navy), (70, 50, cream))):
        pts = []
        for a in np.linspace(0, 2 * math.pi, 96, endpoint=False):
            m = 1 + 0.10 * math.cos(8 * a) + 0.05 * math.cos(16 * a)
            pts.append((cx + rx_ * m * math.cos(a), cy + ry_ * m * math.sin(a)))
        d.polygon(pts, fill=col)
    for i in range(-7, 8):                                # field of small diamonds
        for j in range(-4, 5):
            x, y = cx + i * 76 + (38 if j % 2 else 0), cy + j * 74
            if abs((x - cx) / 350) ** 2 + abs((y - cy) / 255) ** 2 < 1 or not (110 < x < W - 110 and 110 < y < Hh - 110):
                continue
            col = (cream, navy, gold)[(i + j) % 3]
            d.polygon([(x, y - 16), (x + 13, y), (x, y + 16), (x - 13, y)], fill=col)
            d.polygon([(x, y - 7), (x + 6, y), (x, y + 7), (x - 6, y)], fill=(112, 44, 34))
    for c_x, c_y in ((0.17, 0.2), (0.83, 0.2), (0.17, 0.8), (0.83, 0.8)):
        d.pieslice([c_x * W - 90, c_y * Hh - 70, c_x * W + 90, c_y * Hh + 70], 0, 360, fill=navy)
        d.pieslice([c_x * W - 66, c_y * Hh - 50, c_x * W + 66, c_y * Hh + 50], 0, 360, fill=gold)
    im = im.filter(ImageFilter.GaussianBlur(1.1))
    a = np.asarray(im, float)
    fade = fbm(r, W, Hh, 5, 5)
    wear = np.clip((fade - 0.42) * 2.6, 0, 1)[..., None]
    dust = np.array([150, 128, 98.0])
    a = a * (1 - 0.62 * wear) + dust * 0.62 * wear
    a = a * 0.80 + dust * 0.20
    weave = 1 + 0.07 * np.sin(np.arange(Hh)[:, None] * 2.1) + 0.05 * np.sin(np.arange(W)[None, :] * 2.6)
    a *= weave[..., None]
    a += r.randn(Hh, W, 1) * 7
    fr = 16                                               # pale fringe on the short ends
    for x0 in (0, W - fr):
        strip = np.ones((Hh, fr, 3)) * np.array([170, 156, 128.0])
        strip *= (0.6 + 0.4 * (np.sin(np.arange(Hh)[:, None, None] * 1.3) > -0.2))
        a[:, x0:x0 + fr] = strip
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(path)


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    landscape(os.path.join(out, "landscape.png"))
    portrait(os.path.join(out, "portrait1.png"), 1, 300, 390, "woman")
    portrait(os.path.join(out, "portrait2.png"), 2, 340, 420, "man")
    portrait(os.path.join(out, "portrait3.png"), 3, 420, 340, "woman")
    rug(os.path.join(out, "rug.png"))
    print("painted", os.listdir(out))
