"""Voxel models of the Lorekeeper cast, built in code from the 2D sprites of the earlier trailer
(msavastano/Dreaming, video/sprites.py: same palettes, same silhouettes, one cube per pixel).

Model space is in voxel units: +X forward (the way the character faces), +Y its left, +Z up, origin on the
ground under its middle. A cell (i, j, k) fills [i, i+1] x [j, j+1] x [k, k+1]. VOX is a cell in metres.

Each model is {"cells": {(i, j, k): (bone, (r, g, b), emit)}, "bones": {name: (parent, (x, y, z) pivot)}}.
No bpy here, so the previews and the choreography can use it without Blender.
"""
import numpy as np

VOX = 0.005     # 5 mm cubes: Wren stands 9.5 cm tall on the desk


class Builder:
    def __init__(self):
        self.cells = {}
        self.bones = {"root": (None, (0.0, 0.0, 0.0))}

    def bone(self, name, parent, pivot):
        self.bones[name] = (parent, tuple(float(v) for v in pivot))

    def box(self, bone, x, y, z, col, emit=0.0):
        """Fill cells x0 <= i < x1 and so on. col is 0-255 sRGB."""
        for i in range(x[0], x[1]):
            for j in range(y[0], y[1]):
                for k in range(z[0], z[1]):
                    self.cells[(i, j, k)] = (bone, col, emit)

    def cut(self, x, y, z):
        for i in range(x[0], x[1]):
            for j in range(y[0], y[1]):
                for k in range(z[0], z[1]):
                    self.cells.pop((i, j, k), None)

    def mirror_y(self, bone_map=None):
        """Copy every cell with j >= 0 to the other side (j -> -1 - j), renaming bones with bone_map."""
        bone_map = bone_map or {}
        for (i, j, k), (b, col, e) in list(self.cells.items()):
            if j >= 0:
                self.cells[(i, -1 - j, k)] = (bone_map.get(b, b), col, e)

    def done(self, name):
        return {"name": name, "cells": self.cells, "bones": self.bones}


# ---- palettes (from video/sprites.py) ---------------------------------------------------------------
W = dict(
    o=(18, 16, 24), c=(32, 78, 68), C=(52, 118, 102), d=(20, 50, 44), f=(240, 202, 170), e=(30, 24, 28),
    h=(78, 48, 34), t=(118, 76, 46), T=(156, 104, 64), g=(230, 184, 74), b=(76, 230, 255), B=(190, 250, 255),
    p=(58, 52, 68), l=(52, 34, 24), s=(210, 224, 240), S=(255, 255, 255),
)


def wren():
    m = Builder()
    m.bone("hips", "root", (0, 0, 5))
    m.bone("chest", "hips", (0, 0, 6))
    m.bone("head", "chest", (0, 0, 11))
    m.bone("leg.L", "hips", (0.5, 2, 5))
    m.bone("leg.R", "hips", (0.5, -2, 5))
    m.bone("arm.L", "chest", (0, 5, 10.5))
    m.bone("arm.R", "chest", (0, -5, 10.5))
    m.bone("sword", "arm.R", (0.5, -5, 6.5))
    m.bone("cape", "chest", (-2.5, 0, 11))
    m.bone("cape2", "cape", (-2.5, 0, 7))
    # leg (left side, mirrored after): trousers over boots, the toe sticks out
    m.box("leg.L", (-1, 2), (1, 4), (2, 5), W["p"])
    m.box("leg.L", (-1, 2), (1, 4), (0, 2), W["l"])
    m.box("leg.L", (2, 3), (1, 4), (0, 1), W["l"])
    # hips and torso: leather tunic in front, cloak round the sides and back, a gold-buckled belt
    m.box("hips", (-2, 2), (0, 4), (5, 6), W["p"])
    m.box("chest", (-2, 2), (0, 4), (6, 11), W["c"])
    m.box("chest", (1, 2), (0, 3), (7, 11), W["t"])
    m.box("chest", (1, 2), (0, 2), (8, 10), W["T"])
    m.box("chest", (-2, 2), (0, 4), (6, 7), W["h"])
    m.box("chest", (1, 2), (0, 2), (6, 7), W["g"])
    m.box("chest", (-2, 1), (3, 4), (9, 11), W["C"])
    # the blue glass bead at the collar (her mother's charm) glows
    m.box("chest", (2, 3), (0, 1), (10, 11), W["b"], emit=6.0)
    # head: a hooded face
    m.box("head", (-3, 3), (0, 4), (11, 18), W["C"])
    m.box("head", (-3, -1), (0, 4), (11, 16), W["c"])
    m.box("head", (-2, 2), (0, 3), (18, 19), W["C"])
    m.box("head", (-3, -2), (0, 2), (16, 19), W["c"])
    m.box("head", (2, 3), (0, 3), (12, 16), W["f"])
    m.box("head", (2, 3), (0, 3), (16, 17), W["h"])
    m.box("head", (2, 3), (2, 3), (15, 16), W["h"])
    m.box("head", (2, 3), (1, 2), (14, 15), W["e"])
    m.box("head", (2, 3), (0, 4), (11, 12), W["c"])
    # arm: cloak sleeve, bare hand
    m.box("arm.L", (-1, 1), (4, 6), (7, 11), W["C"])
    m.box("arm.L", (-1, 1), (4, 6), (7, 8), W["c"])
    m.box("arm.L", (-1, 1), (4, 6), (6, 7), W["f"])
    m.mirror_y({"leg.L": "leg.R", "arm.L": "arm.R"})
    # the short sword in the right hand, pointing forward
    m.box("sword", (0, 1), (-6, -5), (6, 7), W["h"])
    m.box("sword", (1, 2), (-7, -4), (6, 7), W["g"])
    m.box("sword", (1, 2), (-6, -5), (5, 8), W["g"])
    m.box("sword", (2, 10), (-6, -5), (6, 7), W["s"])
    m.box("sword", (2, 9), (-6, -5), (7, 8), W["S"], emit=0.25)
    m.box("sword", (10, 11), (-6, -5), (6, 7), W["S"], emit=0.25)
    # the cloak's cape, two hinged panels down the back
    m.box("cape", (-3, -2), (-4, 4), (7, 11), W["c"])
    m.box("cape", (-3, -2), (-3, 3), (9, 11), W["C"])
    m.box("cape2", (-3, -2), (-4, 4), (3, 7), W["d"])
    m.box("cape2", (-3, -2), (-3, 3), (5, 7), W["c"])
    return m.done("wren")


def hobb():
    skin, hair, coat, apron, foot = (238, 194, 160), (98, 62, 36), (152, 48, 48), (236, 228, 212), (76, 52, 34)
    brass, flame = (255, 200, 70), (255, 250, 210)
    m = Builder()
    m.bone("hips", "root", (0, 0, 2))
    m.bone("chest", "hips", (0, 0, 3))
    m.bone("head", "chest", (0, 0, 8))
    m.bone("leg.L", "hips", (0, 1.5, 2))
    m.bone("leg.R", "hips", (0, -1.5, 2))
    m.bone("arm.L", "chest", (0, 4, 7.5))
    m.bone("arm.R", "chest", (0, -4, 7.5))
    m.bone("lantern", "arm.L", (0.5, 4, 3.5))
    m.box("leg.L", (-1, 1), (1, 3), (0, 2), foot)
    m.box("leg.L", (1, 2), (1, 3), (0, 1), foot)
    m.box("hips", (-2, 2), (0, 3), (2, 3), coat)
    m.box("chest", (-2, 3), (0, 3), (3, 8), coat)
    m.box("chest", (2, 3), (0, 2), (2, 7), apron)
    m.box("chest", (3, 4), (0, 2), (3, 6), apron)
    m.box("head", (-2, 2), (0, 3), (8, 13), skin)
    m.box("head", (-3, 2), (0, 3), (12, 14), hair)
    m.box("head", (-3, -2), (0, 3), (9, 12), hair)
    m.box("head", (-1, 1), (3, 4), (9, 12), skin)        # ears
    m.box("head", (2, 3), (0, 1), (10, 11), skin)        # nose
    m.box("head", (1, 2), (1, 2), (11, 12), (25, 20, 20))
    m.box("arm.L", (-1, 1), (3, 5), (4, 8), apron)
    m.box("arm.L", (-1, 1), (3, 5), (3, 4), skin)
    m.mirror_y({"leg.L": "leg.R", "arm.L": "arm.R"})
    # the brass lantern in his left hand
    m.box("lantern", (0, 1), (4, 5), (2, 3), brass)
    m.box("lantern", (-1, 2), (3, 6), (1, 2), brass)
    m.box("lantern", (-1, 2), (3, 6), (-3, -2), brass)
    m.box("lantern", (-1, 2), (3, 6), (-2, 1), flame, emit=9.0)
    for i, j in ((-1, 3), (1, 3), (-1, 5), (1, 5)):
        m.box("lantern", (i, i + 1), (j, j + 1), (-2, 1), brass)
    return m.done("hobb")


def garra():
    skin, hair, tunic, apron, boot = (214, 158, 122), (46, 32, 28), (74, 48, 32), (112, 72, 46), (40, 28, 22)
    wood, steel, scar = (140, 96, 54), (165, 178, 195), (248, 210, 195)
    m = Builder()
    m.bone("hips", "root", (0, 0, 6))
    m.bone("chest", "hips", (0, 0, 7))
    m.bone("head", "chest", (0, 0, 14))
    m.bone("leg.L", "hips", (0, 2.5, 6))
    m.bone("leg.R", "hips", (0, -2.5, 6))
    m.bone("arm.L", "chest", (0, 7, 13))
    m.bone("arm.R", "chest", (0, -7, 13))
    m.bone("hammer", "arm.R", (0.5, -7, 7.5))
    m.box("leg.L", (-2, 2), (1, 4), (3, 6), tunic)
    m.box("leg.L", (-2, 2), (1, 4), (0, 3), boot)
    m.box("leg.L", (2, 3), (1, 4), (0, 1), boot)
    m.box("hips", (-3, 3), (0, 5), (6, 7), tunic)
    m.box("chest", (-3, 3), (0, 6), (7, 14), tunic)
    m.box("chest", (2, 4), (0, 4), (6, 13), apron)
    m.box("chest", (3, 4), (0, 1), (13, 14), apron)
    m.box("head", (-3, 3), (0, 4), (14, 20), skin)
    m.box("head", (-3, 2), (0, 4), (19, 21), hair)
    m.box("head", (-4, -2), (0, 4), (15, 20), hair)
    m.box("head", (-5, -3), (0, 2), (18, 21), hair)      # bun
    m.box("head", (2, 3), (1, 2), (17, 18), (24, 18, 18))
    m.box("head", (3, 4), (0, 1), (16, 17), skin)
    m.box("arm.L", (-2, 1), (6, 9), (10, 14), tunic)
    m.box("arm.L", (-2, 1), (6, 9), (6, 10), skin)
    m.mirror_y({"leg.L": "leg.R", "arm.L": "arm.R"})
    m.box("arm.L", (-2, 1), (8, 9), (6, 8), scar)        # the burn on her left hand
    # smith's hammer in the right hand, head up
    m.box("hammer", (0, 1), (-8, -7), (5, 14), wood)
    m.box("hammer", (-2, 3), (-9, -6), (14, 17), steel)
    return m.done("garra")


def pebble():
    dark, mid, light, pack, gold = (88, 94, 106), (128, 136, 150), (166, 175, 190), (128, 78, 42), (220, 175, 72)
    m = Builder()
    m.bone("body", "root", (0, 0, 10))
    m.bone("neck", "body", (6, 0, 13))
    m.bone("head", "neck", (9, 0, 18))
    m.bone("ears", "head", (9, 0, 21))
    m.bone("tail", "body", (-8, 0, 13))
    m.bone("pack", "body", (0, 0, 14))
    for name, x, y in (("leg.FL", 5, 1), ("leg.FR", 5, -3), ("leg.BL", -7, 1), ("leg.BR", -7, -3)):
        m.bone(name, "body", (x + 1, y + 1, 8))
        col = dark if name in ("leg.FR", "leg.BL") else mid
        m.box(name, (x, x + 2), (y, y + 2), (1, 8), col)
        m.box(name, (x, x + 2), (y, y + 2), (0, 1), (40, 40, 48))
    m.box("body", (-8, 8), (-3, 3), (7, 14), mid)
    m.box("body", (-8, 8), (-3, 3), (12, 14), light)
    m.box("body", (-8, 8), (-2, 2), (7, 8), dark)
    m.box("body", (-8, -7), (-3, 3), (8, 13), dark)
    m.box("neck", (5, 9), (-2, 2), (12, 18), mid)
    m.box("neck", (5, 6), (-1, 1), (14, 19), dark)       # mane
    m.box("head", (7, 13), (-2, 2), (16, 21), mid)
    m.box("head", (11, 15), (-2, 2), (16, 19), light)
    m.box("head", (14, 15), (-2, 2), (16, 17), dark)
    for j in (-2, 1):
        m.box("head", (10, 11), (j, j + 1), (19, 20), (20, 18, 22))
        m.box("ears", (8, 9), (j, j + 1), (21, 25), dark if j < 0 else mid)
    m.box("tail", (-9, -8), (-1, 1), (6, 13), dark)
    m.box("pack", (-3, 4), (-4, 4), (10, 15), pack)
    m.box("pack", (-3, 4), (-3, 3), (15, 16), pack)
    m.box("pack", (-2, 3), (-4, 4), (14, 15), gold)
    for j in (-5, 4):
        m.box("pack", (0, 1), (j, j + 1), (12, 13), gold)
    return m.done("pebble")


def wolf():
    dark, mid, silver, red, pink, fang = (30, 31, 44), (62, 66, 86), (130, 146, 175), (255, 38, 68), (255, 160, 175), (245, 248, 255)
    m = Builder()
    m.bone("body", "root", (0, 0, 14))
    m.bone("chest", "body", (2, 0, 15))
    m.bone("head", "chest", (10, 0, 18))
    m.bone("jaw", "head", (14, 0, 16))
    m.bone("tail", "body", (-12, 0, 17))
    m.bone("tail2", "tail", (-17, 0, 17))
    for name, par, x, y in (("FL", "chest", 6, 1), ("FR", "chest", 6, -4), ("BL", "body", -11, 1), ("BR", "body", -11, -4)):
        up, lo = "leg." + name, "shin." + name
        m.bone(up, par, (x + 1.5, y + 1.5, 11))
        m.bone(lo, up, (x + 1.5, y + 1.5, 5))
        col = dark if name in ("FR", "BL") else mid
        m.box(up, (x, x + 3), (y, y + 3), (5, 12), col)
        m.box(lo, (x, x + 2), (y, y + 3), (1, 5), col)
        m.box(lo, (x, x + 4), (y, y + 3), (0, 1), dark)
        m.box(lo, (x + 4, x + 5), (y, y + 1), (0, 1), fang)       # claws
        m.box(lo, (x + 4, x + 5), (y + 2, y + 3), (0, 1), fang)
    # hindquarters, barrel and deep chest
    m.box("body", (-12, 2), (-4, 4), (10, 19), dark)
    m.box("body", (-12, 2), (-3, 3), (19, 20), mid)
    m.box("body", (-12, -6), (-4, 4), (10, 20), mid)
    m.box("body", (-6, 2), (-4, 4), (10, 11), mid)
    m.box("chest", (2, 10), (-4, 4), (9, 20), mid)
    m.box("chest", (2, 10), (-4, 4), (9, 12), dark)
    m.box("chest", (8, 10), (-3, 3), (12, 16), silver)
    for x in (-10, -6, -2):                                    # silver-tipped hackles down the spine
        m.box("body", (x, x + 2), (-1, 1), (20, 22), silver)
        m.box("body", (x, x + 1), (-1, 1), (22, 23), silver)
    for x in (3, 7):
        m.box("chest", (x, x + 2), (-1, 1), (20, 22), silver)
        m.box("chest", (x, x + 1), (-1, 1), (22, 23), silver)
    # head, snout, jaw
    m.box("head", (10, 17), (-4, 4), (15, 23), mid)
    m.box("head", (10, 13), (-4, 4), (15, 18), dark)
    m.box("head", (17, 23), (-2, 2), (17, 20), dark)
    m.box("head", (17, 20), (-2, 2), (20, 21), mid)
    m.box("head", (22, 23), (-1, 1), (19, 20), (8, 8, 12))
    for j in (-4, 3):
        m.box("head", (16, 17), (j, j + 1), (20, 21), red, emit=14.0)
        m.box("head", (15, 16), (j, j + 1), (20, 21), pink, emit=4.0)
        m.box("head", (16, 17), (j, j + 1), (21, 22), dark)
    for j in (-3, 2):
        m.box("head", (17, 18), (j, j + 1), (20, 21), red, emit=14.0)
        m.box("head", (11, 13), (j, j + 1), (23, 26), silver if j < 0 else dark)   # ears
        m.box("head", (12, 13), (j, j + 1), (26, 27), silver if j < 0 else dark)
    for i, j in ((21, -2), (21, 1), (19, -2), (19, 1)):       # upper fangs
        m.box("head", (i, i + 1), (j, j + 1), (16, 17), fang)
    m.box("jaw", (14, 22), (-2, 2), (14, 16), dark)
    m.box("jaw", (15, 21), (-1, 1), (15, 16), (120, 30, 44))
    for i, j in ((20, -2), (20, 1), (17, -2), (17, 1)):       # lower fangs
        m.box("jaw", (i, i + 1), (j, j + 1), (16, 17), fang)
    belly = (20, 20, 30)
    m.box("body", (-11, 2), (-3, 3), (10, 11), belly)
    m.box("chest", (2, 9), (-3, 3), (9, 10), belly)
    m.box("body", (-12, 2), (-4, 4), (17, 19), mid)
    m.box("tail", (-17, -12), (-2, 2), (14, 19), dark)
    m.box("tail2", (-22, -17), (-2, 2), (14, 18), dark)
    m.box("tail2", (-22, -17), (-1, 1), (18, 19), silver)
    m.box("tail2", (-23, -22), (-1, 1), (15, 18), silver)
    return m.done("wolf")


CAST = {"wren": wren, "pebble": pebble, "hobb": hobb, "garra": garra, "wolf": wolf}


# ---- arrays ---------------------------------------------------------------------------------------------
def srgb_to_linear(c):
    c = np.asarray(c, np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


JITTER = {"wolf": 0.16, "pebble": 0.08}


def arrays(model, seed=7, jitter=None):
    """Flat arrays for a model: cell centres (N, 3) in voxel units, linear colours, emission, bone index,
    bone names, and `shell` (cells with at least one open face)."""
    cells = model["cells"]
    keys = sorted(cells)
    names = list(model["bones"])
    idx = {n: i for i, n in enumerate(names)}
    pos = np.array(keys, np.float64) + 0.5
    col = srgb_to_linear([cells[k][1] for k in keys])
    emit = np.array([cells[k][2] for k in keys])
    bone = np.array([idx[cells[k][0]] for k in keys])
    r = np.random.RandomState(seed)
    jitter = JITTER.get(model.get("name"), 0.05) if jitter is None else jitter
    col = np.clip(col * (1.0 + (r.rand(len(keys), 1) - 0.5) * 2 * jitter), 0, 1)
    occupied = set(keys)
    shell = np.array([any((i + a, j + b, k + c) not in occupied for a, b, c in
                          ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))) for i, j, k in keys])
    return {"pos": pos, "col": col, "emit": emit, "bone": bone, "names": names, "shell": shell,
            "pivot": np.array([model["bones"][n][1] for n in names], np.float64),
            "parent": [model["bones"][n][0] for n in names]}


if __name__ == "__main__":
    for name, fn in CAST.items():
        a = arrays(fn())
        lo, hi = a["pos"].min(0) - 0.5, a["pos"].max(0) + 0.5
        print(f"{name:7s} {len(a['pos']):5d} cells ({int(a['shell'].sum())} shell)  size {(hi - lo) * VOX * 100} cm  bones {len(a['names'])}")
