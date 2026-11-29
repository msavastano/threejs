"""The farmhouse room, modelled and shaded entirely from code.

Room frame (metres): x -3.6..3.6 (window wall at +x), y -3.2..3.0 (stove wall at +y), ceiling 2.75.
The dancer's stage is the middle of the floor; the main camera looks from the front-left corner
toward the back-right one, like the reference photograph.
"""
import math
import os

import bpy
from mathutils import Euler, Matrix, Vector

import mk

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, "..", "assets", "tex")
X0, X1, Y0, Y1, H = -3.6, 3.6, -3.2, 3.0, 2.75
WIN = dict(y0=0.35, y1=1.45, z0=0.85, z1=2.20)        # window opening in the +x wall
FRAME = dict(x=1.25, z=1.31, w=0.62, h=0.86)          # the empty gilt frame on the back wall


# =====================================================================================================
# materials
# =====================================================================================================
def m_wood(name, dark, light, wear=(0.30, 0.27, 0.23), wear_amt=0.35, rough=0.78, grain=26.0, gloss_wear=0.0):
    N = mk.Nodes(name)
    uv = N.n("TexCoord").outputs["UV"]
    rnd = N.n("Attribute", attribute_name="rnd").outputs["Color"]
    vec = N.n("VectorMath", {0: uv, 1: N.n("VectorMath", {0: rnd, 3: 9.0}, operation="SCALE").outputs[0]}, operation="ADD").outputs[0]
    g, _ = N.noise(N.mapping(vec, scale=(1.3, grain, 1.0)), 3.0, 5.0, 0.6, 1.4)
    big, _ = N.noise(vec, 1.1, 3.0, 0.5, 0.3)
    col = N.mix(N.ramp(g, [(0.28, (0, 0, 0)), (0.72, (1, 1, 1))]), dark, light)
    worn = N.ramp(big, [(0.42, (0, 0, 0)), (0.68, (1, 1, 1))])
    col = N.mix(N.math("MULTIPLY", worn, wear_amt), col, wear)
    r = N.n("SeparateColor", {0: rnd}).outputs[0]
    col = N.mix(1.0, col, N.n("CombineColor", {0: N.math("MULTIPLY_ADD", r, 0.55, 0.70), 1: N.math("MULTIPLY_ADD", r, 0.50, 0.72), 2: N.math("MULTIPLY_ADD", r, 0.45, 0.74)}).outputs[0], "MULTIPLY")
    rr = N.math("SUBTRACT", rough, N.math("MULTIPLY", worn, gloss_wear)) if gloss_wear else rough
    N.bsdf(**{"Base Color": col, "Roughness": rr, "Normal": N.bump(g, 0.35, 0.004)})
    return N.mat


def m_paint_wood(name, paint=(0.62, 0.58, 0.48), wood=(0.16, 0.10, 0.06), chip=0.52):
    N = mk.Nodes(name)
    uv = N.n("TexCoord").outputs["UV"]
    rnd = N.n("Attribute", attribute_name="rnd").outputs["Color"]
    vec = N.n("VectorMath", {0: uv, 1: N.n("VectorMath", {0: rnd, 3: 9.0}, operation="SCALE").outputs[0]}, operation="ADD").outputs[0]
    g, _ = N.noise(N.mapping(vec, scale=(1.3, 22, 1.0)), 3.0, 5.0, 0.6, 1.4)
    p, _ = N.noise(N.mapping(vec, scale=(2.0, 9.0, 1.0)), 4.0, 6.0, 0.65, 0.8)
    mask = N.ramp(p, [(chip - 0.02, (0, 0, 0)), (chip + 0.02, (1, 1, 1))])
    col = N.mix(mask, N.mix(g, paint, [c * 0.8 for c in paint]), N.mix(g, wood, [c * 1.9 for c in wood]))
    h = N.math("MULTIPLY_ADD", mask, -0.6, N.math("MULTIPLY", g, 0.3))
    N.bsdf(**{"Base Color": col, "Roughness": 0.7, "Normal": N.bump(h, 0.4, 0.003)})
    return N.mat


def m_plaster(name, plane, brick=None):
    """Peeling plaster over brick. plane 'x' (wall spans x, z) or 'y' (spans y, z); brick = (centre_u, centre_z, radius)."""
    N = mk.Nodes(name)
    P = N.n("NewGeometry").outputs["Position"]
    xyz = N.n("SeparateXYZ", {0: P}).outputs
    u = xyz[0] if plane == "x" else xyz[1]
    z = xyz[2]
    uvz = N.n("CombineXYZ", {0: u, 1: z, 2: 0.0}).outputs[0]
    big, _ = N.noise(P, 0.55, 4.0, 0.55, 0.4)
    mid, _ = N.noise(P, 2.3, 5.0, 0.6, 0.5)
    fine, _ = N.noise(P, 38.0, 3.0, 0.6, 0.0)
    plaster = N.ramp(big, [(0.30, (0.30, 0.205, 0.105)), (0.47, (0.50, 0.365, 0.19)), (0.62, (0.60, 0.47, 0.27)), (0.78, (0.42, 0.29, 0.15))])
    plaster = N.mix(N.math("MULTIPLY", mid, 0.55), plaster, (0.66, 0.55, 0.36))
    # damp, darker toward the floor and the ceiling
    damp = N.ramp(z, [(0.0, (0.45, 0.45, 0.45)), (0.35, (1, 1, 1))])
    plaster = N.mix(1.0, plaster, damp, "MULTIPLY")
    # the under-coat showing where the top coat has flaked away
    pn, _ = N.noise(P, 1.9, 8.0, 0.66, 1.3)
    peel = N.ramp(pn, [(0.60, (0, 0, 0)), (0.61, (1, 1, 1))])
    edge = N.ramp(pn, [(0.575, (0, 0, 0)), (0.60, (1, 1, 1)), (0.611, (0, 0, 0))])
    col = N.mix(peel, plaster, N.mix(mid, (0.30, 0.225, 0.14), (0.44, 0.35, 0.24)))
    col = N.mix(N.math("MULTIPLY", edge, 0.5), col, (0.74, 0.66, 0.50))
    # hairline cracks
    vor = N.n("TexVoronoi", {"Vector": N.n("VectorMath", {0: P, 1: N.n("VectorMath", {0: N.noise(P, 1.6, 3.0)[1], 3: 0.5}, operation="SCALE").outputs[0]}, operation="ADD").outputs[0],
                              "Scale": 4.2}, feature="DISTANCE_TO_EDGE").outputs["Distance"]
    crack = N.ramp(vor, [(0.0015, (1, 1, 1)), (0.0055, (0, 0, 0))])
    cz_, _ = N.noise(P, 0.8, 3.0, 0.5, 0.0)                 # cracks only where the wall has moved
    crack = N.math("MULTIPLY", crack, N.ramp(cz_, [(0.50, (0, 0, 0)), (0.62, (1, 1, 1))]))
    col = N.mix(N.math("MULTIPLY", crack, 0.45), col, (0.16, 0.11, 0.07))
    height = N.math("SUBTRACT", N.math("MULTIPLY_ADD", fine, 0.12, N.math("MULTIPLY", peel, -0.5)), N.math("MULTIPLY", crack, 0.4))
    if brick:
        bu, bz, br = brick
        d = N.math("SQRT", N.math("ADD", N.math("POWER", N.math("SUBTRACT", u, bu), 2.0), N.math("POWER", N.math("MULTIPLY", N.math("SUBTRACT", z, bz), 1.15), 2.0)))
        bn, _ = N.noise(P, 1.9, 6.0, 0.65, 1.2)
        bm = N.math("SUBTRACT", N.math("MULTIPLY_ADD", bn, 1.5, -0.75), N.math("DIVIDE", N.math("SUBTRACT", d, br), br))
        bmask = N.ramp(bm, [(0.495, (0, 0, 0)), (0.505, (1, 1, 1))])
        bedge = N.ramp(bm, [(0.46, (0, 0, 0)), (0.495, (1, 1, 1)), (0.506, (0, 0, 0))])
        bt = N.n("TexBrick", {"Vector": uvz, "Color1": (0.30, 0.105, 0.055, 1), "Color2": (0.40, 0.17, 0.085, 1), "Mortar": (0.40, 0.34, 0.26, 1),
                              "Scale": 1.0, "Mortar Size": 0.011, "Mortar Smooth": 0.3, "Bias": -0.2, "Brick Width": 0.235, "Row Height": 0.078})
        bt.offset = 0.5
        bcol = N.mix(N.math("MULTIPLY", mid, 0.6), bt.outputs["Color"], (0.22, 0.10, 0.06))
        bcol = N.mix(N.math("MULTIPLY", fine, 0.35), bcol, (0.50, 0.40, 0.30))
        col = N.mix(bmask, col, bcol)
        col = N.mix(N.math("MULTIPLY", bedge, 0.6), col, (0.78, 0.70, 0.55))
        height = N.math("ADD", N.math("MULTIPLY", height, N.math("SUBTRACT", 1.0, bmask)),
                        N.math("MULTIPLY", bmask, N.math("MULTIPLY_ADD", bt.outputs["Fac"], -0.9, -1.2)))
    N.bsdf(**{"Base Color": col, "Roughness": 0.92, "Normal": N.bump(height, 0.55, 0.012)})
    return N.mat


def m_simple(name, color, rough=0.6, metallic=0.0, noise_amt=0.0, noise_col=(0, 0, 0), noise_scale=8.0, bump=0.0, rnd_amt=0.0, emit=None):
    N = mk.Nodes(name)
    col = color + ((1,) if len(color) == 3 else ())
    h = None
    if noise_amt:
        P = N.n("TexCoord").outputs["Object"]
        rnd = N.n("Attribute", attribute_name="rnd").outputs["Color"]
        vec = N.n("VectorMath", {0: P, 1: N.n("VectorMath", {0: rnd, 3: 5.0}, operation="SCALE").outputs[0]}, operation="ADD").outputs[0]
        h, _ = N.noise(vec, noise_scale, 5.0, 0.6, 0.5)
        col = N.mix(N.math("MULTIPLY", N.ramp(h, [(0.35, (0, 0, 0)), (0.7, (1, 1, 1))]), noise_amt), color, noise_col)
    if rnd_amt:
        rnd = N.n("Attribute", attribute_name="rnd").outputs["Color"]
        r = N.n("SeparateColor", {0: rnd}).outputs[0]
        col = N.mix(1.0, col, N.n("CombineColor", {0: N.math("MULTIPLY_ADD", r, rnd_amt, 1 - rnd_amt / 2), 1: N.math("MULTIPLY_ADD", r, rnd_amt, 1 - rnd_amt / 2),
                                                    2: N.math("MULTIPLY_ADD", r, rnd_amt, 1 - rnd_amt / 2)}).outputs[0], "MULTIPLY")
    ins = {"Base Color": col, "Roughness": rough, "Metallic": metallic}
    if bump and h is not None:
        ins["Normal"] = N.bump(h, bump, 0.004)
    if emit:
        ins["Emission Color"] = emit[0] + (1,)
        ins["Emission Strength"] = emit[1]
    N.bsdf(**ins)
    return N.mat


def m_books(name):
    N = mk.Nodes(name)
    rnd = N.n("Attribute", attribute_name="rnd").outputs["Color"]
    r = N.n("SeparateColor", {0: rnd}).outputs[0]
    col = N.ramp(r, [(0.0, (0.20, 0.05, 0.04)), (0.25, (0.06, 0.10, 0.08)), (0.5, (0.22, 0.14, 0.06)), (0.75, (0.05, 0.06, 0.12)), (1.0, (0.30, 0.22, 0.12))], "CONSTANT")
    N.bsdf(**{"Base Color": col, "Roughness": 0.75})
    return N.mat


def m_image(name, file, rough=0.7, emit=0.0, tint=None):
    N = mk.Nodes(name)
    img = bpy.data.images.load(os.path.join(TEX, file), check_existing=True)
    t = N.n("TexImage", image=img, extension="EXTEND")
    col = t.outputs["Color"]
    if tint:
        col = N.mix(1.0, col, tint, "MULTIPLY")
    ins = {"Base Color": col, "Roughness": rough}
    if emit:
        ins["Emission Color"] = col
        ins["Emission Strength"] = emit
    N.bsdf(**ins)
    return N.mat


def m_outside(name):
    """What the window looks out on: a blown-out sky over a pale field."""
    N = mk.Nodes(name)
    P = N.n("NewGeometry").outputs["Position"]
    z = N.n("SeparateXYZ", {0: P}).outputs[2]
    n, _ = N.noise(P, 1.6, 4.0, 0.6, 0.6)
    zz = N.math("ADD", z, N.math("MULTIPLY", n, 0.5))
    col = N.ramp(zz, [(0.30, (0.36, 0.33, 0.16)), (0.42, (0.62, 0.58, 0.36)), (0.50, (0.95, 0.93, 0.84)), (1.0, (1.0, 0.98, 0.94))])
    N.emission(col, 2.6)
    return N.mat


def materials():
    M = {}
    M["floor"] = m_wood("ML floor", (0.050, 0.030, 0.017), (0.19, 0.125, 0.075), wear=(0.30, 0.25, 0.19), wear_amt=0.55, rough=0.74, gloss_wear=0.26)
    M["beam"] = m_wood("ML beam", (0.035, 0.022, 0.013), (0.13, 0.085, 0.05), wear_amt=0.2, rough=0.85, grain=14)
    M["plank"] = m_wood("ML plank", (0.028, 0.019, 0.012), (0.105, 0.070, 0.042), wear=(0.20, 0.17, 0.14), wear_amt=0.4, rough=0.82)
    M["furn"] = m_wood("ML furniture", (0.060, 0.032, 0.016), (0.20, 0.115, 0.055), wear_amt=0.25, rough=0.6)
    M["white"] = m_paint_wood("ML chipped white")
    M["sash"] = m_paint_wood("ML sash", paint=(0.70, 0.67, 0.58), chip=0.60)
    M["wall_x"] = m_plaster("ML plaster x", "x", brick=(-2.45, 1.50, 0.85))
    M["wall_y"] = m_plaster("ML plaster y", "y")
    M["iron"] = m_simple("ML iron", (0.030, 0.024, 0.020), 0.5, 0.85, 0.5, (0.16, 0.07, 0.03), 14.0, bump=0.3)
    M["tin"] = m_simple("ML tin", (0.22, 0.21, 0.19), 0.45, 0.9, 0.5, (0.12, 0.09, 0.06), 9.0, bump=0.2)
    M["leather"] = m_simple("ML leather", (0.20, 0.085, 0.035), 0.5, 0.0, 0.75, (0.42, 0.25, 0.12), 5.0, bump=0.35)
    M["cloth"] = m_simple("ML cloth", (0.42, 0.33, 0.20), 0.95, 0.0, 0.5, (0.25, 0.18, 0.10), 6.0, bump=0.2)
    M["gilt"] = m_simple("ML gilt", (0.62, 0.42, 0.13), 0.38, 1.0, 0.55, (0.16, 0.09, 0.03), 22.0, bump=0.25)
    M["darkframe"] = m_simple("ML dark frame", (0.03, 0.018, 0.01), 0.45, 0.0, 0.3, (0.10, 0.06, 0.03), 20.0)
    M["brass"] = m_simple("ML brass", (0.55, 0.38, 0.12), 0.4, 1.0, 0.4, (0.10, 0.07, 0.03), 18.0)
    M["glass"] = m_simple("ML lamp glass", (0.50, 0.42, 0.28), 0.25, 0.0)
    M["ember"] = m_simple("ML ember", (0.9, 0.25, 0.03), 0.6, 0.0, emit=((1.0, 0.30, 0.04), 14.0))
    M["dried"] = m_simple("ML dried flowers", (0.36, 0.22, 0.10), 0.9, 0.0, 0.6, (0.50, 0.16, 0.10), 30.0, rnd_amt=0.6)
    M["ceramic"] = m_simple("ML ceramic", (0.42, 0.40, 0.33), 0.3, 0.0, 0.3, (0.2, 0.17, 0.12), 6.0)
    M["books"] = m_books("ML books")
    M["rug"] = m_image("ML rug", "rug.png", 0.95)
    M["landscape"] = m_image("ML landscape", "landscape.png", 0.55)
    for i in (1, 2, 3):
        M["portrait%d" % i] = m_image("ML portrait %d" % i, "portrait%d.png" % i, 0.6)
    M["outside"] = m_outside("ML outside")
    M["string"] = m_simple("ML string", (0.62, 0.56, 0.44), 0.8)
    M["dust"] = m_simple("ML dust", (1.0, 0.95, 0.85), 1.0, emit=((1.0, 0.9, 0.75), 0.05))
    return M


# =====================================================================================================
# furniture
# =====================================================================================================
def rz(a):
    return Matrix.Rotation(a, 3, "Z")


def place(R, o, p):
    return Vector(o) + R @ Vector(p)


def chair(mesh, o, yaw, seat_h=0.45, w=0.42, back_h=0.95, slats=3):
    R = rz(yaw)
    e = (0, 0, yaw)
    for sx in (-1, 1):
        for sy in (-1, 1):
            top = back_h if sy > 0 else seat_h
            mesh.box(place(R, o, (sx * (w / 2 - 0.02), sy * (w / 2 - 0.02), top / 2)), (0.038, 0.038, top), e, grain=2)
        mesh.box(place(R, o, (sx * (w / 2 - 0.02), 0, 0.2)), (0.022, w - 0.06, 0.03), e)
    mesh.box(place(R, o, (0, -w / 2 + 0.02, 0.25)), (w - 0.06, 0.022, 0.03), e)
    mesh.box(place(R, o, (0, 0, seat_h)), (w, w, 0.03), e, grain=1)
    for i in range(slats):
        z = seat_h + 0.14 + i * (back_h - seat_h - 0.2) / max(1, slats - 1)
        mesh.box(place(R, o, (0, w / 2 - 0.02, z)), (w - 0.05, 0.02, 0.05), e)


def table(mesh, o, yaw, w, d, h, leg=0.045, shelf=None):
    R = rz(yaw)
    e = (0, 0, yaw)
    mesh.box(place(R, o, (0, 0, h - 0.015)), (w, d, 0.03), e)
    mesh.box(place(R, o, (0, 0, h - 0.07)), (w - 0.08, d - 0.08, 0.08), e)
    for sx in (-1, 1):
        for sy in (-1, 1):
            mesh.box(place(R, o, (sx * (w / 2 - 0.05), sy * (d / 2 - 0.05), (h - 0.03) / 2)), (leg, leg, h - 0.03), e, grain=2)
    if shelf:
        mesh.box(place(R, o, (0, 0, shelf)), (w - 0.1, d - 0.1, 0.02), e)


def armchair(soft, wood, o, yaw):
    """A sagging leather club chair: every block gets rounded by bevel + subdivision."""
    R = rz(yaw)
    e = (0, 0, yaw)
    def b(p, s, rx=0.0):
        soft.box(place(R, o, p), s, (R @ Euler((rx, 0, 0)).to_matrix()), grain=0)
    b((0, 0.02, 0.24), (0.74, 0.74, 0.26))                    # base
    b((0, -0.03, 0.41), (0.50, 0.60, 0.15))                   # seat cushion
    b((0, 0.33, 0.62), (0.74, 0.20, 0.68), -0.16)             # back
    b((0, 0.22, 0.62), (0.48, 0.14, 0.42), -0.18)             # back cushion
    for sx in (-1, 1):
        b((sx * 0.32, -0.02, 0.44), (0.18, 0.72, 0.36))       # arms
        b((sx * 0.32, -0.02, 0.63), (0.20, 0.74, 0.10))
    for sx in (-1, 1):
        for sy in (-1, 1):
            wood.box(place(R, o, (sx * 0.30, sy * 0.30 + 0.02, 0.055)), (0.06, 0.06, 0.11), e, grain=2)


def picture(frame_mesh, coll, mat, c, w, h, normal, depth=0.035, border=0.05):
    """A framed picture on a wall: c = centre on the wall surface, normal = which way it faces ('-y', '-x', '+x', '+y')."""
    n = {"-y": Vector((0, -1, 0)), "+y": Vector((0, 1, 0)), "-x": Vector((-1, 0, 0)), "+x": Vector((1, 0, 0))}[normal]
    t = Vector((0, 0, 1)).cross(n)                 # along the wall
    c = Vector(c)
    yaw = math.atan2(t.y, t.x)
    for s in (-1, 1):
        frame_mesh.box(c + n * depth / 2 + t * s * (w / 2 + border / 2), (border, depth, h + 2 * border), (0, 0, yaw), grain=2)
        frame_mesh.box(c + n * depth / 2 + Vector((0, 0, s * (h / 2 + border / 2))), (w, depth, border), (0, 0, yaw), grain=0)
    m = mk.Mesh("picture")
    o = c + n * 0.006 - t * (w / 2) + Vector((0, 0, -h / 2))
    m.grid(o, t * w, Vector((0, 0, h)), 1, 1, smooth=False)
    # the image's u must read left to right for a viewer looking at the wall
    ob = m.make(coll, mat)
    uv = ob.data.uv_layers[0].data
    for l in uv:
        l.uv = (1.0 - l.uv[0], l.uv[1])
    return ob


def lantern(iron, glass, c, hang=0.0):
    c = Vector(c)
    iron.lathe(c, [(0.0, 0.0), (0.065, 0.0), (0.07, 0.02), (0.055, 0.045), (0.03, 0.055)], 14)
    glass.lathe(c, [(0.03, 0.055), (0.052, 0.10), (0.05, 0.17), (0.028, 0.21)], 14)
    iron.lathe(c, [(0.028, 0.21), (0.045, 0.225), (0.03, 0.26), (0.012, 0.275), (0.0, 0.28)], 14)
    for a in range(2):
        x = (-1, 1)[a] * 0.062
        iron.cyl(c + Vector((x, 0, 0.03)), c + Vector((x, 0, 0.24)), 0.003, seg=6)
    if hang:
        iron.cyl(c + Vector((0, 0, 0.28)), c + Vector((0, 0, 0.28 + hang)), 0.003, seg=6)


def dried_bunch(mesh, c, n, seed, spread=0.12, height=0.25, up=True):
    r = mk.rng(seed)
    c = Vector(c)
    for i in range(n):
        d = Vector((r.randn() * spread, r.randn() * spread, height * (0.7 + 0.5 * r.rand()) * (1 if up else -1)))
        tip = c + d
        mesh.cyl(c, tip, 0.002, 0.0015, seg=5, caps=False)
        for k in range(3):
            q = tip + Vector((r.randn(), r.randn(), r.randn())) * 0.018
            s = 0.012 + 0.012 * r.rand()
            mesh.lathe(q, [(0.0, -s), (s * 0.8, -s * 0.4), (s, 0.2 * s), (s * 0.5, s * 0.9), (0.0, s)], 6)


# =====================================================================================================
# the room
# =====================================================================================================
def build(coll, M):
    r = mk.rng(7)
    obs = {}

    # ---- floorboards: individual planks running front to back ----------------------------------------
    fl = mk.Mesh("Floor", 11)
    bw = 0.148
    x = X0
    while x < X1:
        y = Y0
        while y < Y1:
            ln = min(1.6 + 2.6 * r.rand(), Y1 - y)
            fl.box((x + bw / 2, y + ln / 2, -0.015 + r.randn() * 0.0012), (bw - 0.004, ln - 0.004, 0.03), (r.randn() * 0.002, r.randn() * 0.003, 0))
            y += ln
        x += bw
    obs["floor"] = fl.make(coll, M["floor"], bevel=0.003)
    sub = mk.Mesh("Subfloor")
    sub.box((0, (Y0 + Y1) / 2, -0.06), (X1 - X0 + 0.4, Y1 - Y0 + 0.4, 0.04))
    sub.make(coll, M["darkframe"])

    # ---- walls -------------------------------------------------------------------------------------
    wx = mk.Mesh("Walls back and front")
    wx.box((0, Y1 + 0.1, H / 2), (X1 - X0 + 0.4, 0.2, H + 0.2))
    wx.box((0, Y0 - 0.1, H / 2), (X1 - X0 + 0.4, 0.2, H + 0.2))
    obs["wall_x"] = wx.make(coll, M["wall_x"])
    wy = mk.Mesh("Walls left and right")
    wy.box((X0 - 0.1, (Y0 + Y1) / 2, H / 2), (0.2, Y1 - Y0, H + 0.2))
    w = WIN                                              # the window wall is four blocks round the opening
    wy.box((X1 + 0.1, (Y0 + w["y0"]) / 2, H / 2), (0.2, w["y0"] - Y0, H + 0.2))
    wy.box((X1 + 0.1, (w["y1"] + Y1) / 2, H / 2), (0.2, Y1 - w["y1"], H + 0.2))
    wy.box((X1 + 0.1, (w["y0"] + w["y1"]) / 2, w["z0"] / 2), (0.2, w["y1"] - w["y0"], w["z0"]))
    wy.box((X1 + 0.1, (w["y0"] + w["y1"]) / 2, (w["z1"] + H + 0.1) / 2), (0.2, w["y1"] - w["y0"], H + 0.1 - w["z1"]))
    obs["wall_y"] = wy.make(coll, M["wall_y"])

    # ---- ceiling: boards, joists, one heavy beam on a post -------------------------------------------
    ce = mk.Mesh("Ceiling", 5)
    y = Y0
    while y < Y1:
        ce.box((0, y + 0.11, H + 0.015 + r.randn() * 0.002), (X1 - X0, 0.216, 0.03))
        y += 0.22
    xj = X0 + 0.45
    while xj < X1:
        ce.box((xj, (Y0 + Y1) / 2, H - 0.085), (0.11, Y1 - Y0, 0.17), (0, 0, r.randn() * 0.004))
        xj += 0.82
    ce.box((0, -1.25, 2.47), (X1 - X0, 0.20, 0.24))
    ce.box((-2.40, -1.25, 2.35 / 2), (0.17, 0.17, 2.35), grain=2)
    for s in (-1, 1):                                    # braces
        ce.box((-2.40 + s * 0.27, -1.25, 2.12), (0.62, 0.09, 0.09), (0, s * math.radians(45), 0))
    obs["ceiling"] = ce.make(coll, M["beam"], bevel=0.006)

    # ---- dark plank cladding: right wall toward the front, wainscot on the left wall ------------------
    pl = mk.Mesh("Planks", 21)
    y = Y0
    while y < -0.12:
        wd = 0.15 + 0.06 * r.rand()
        pl.box((X1 - 0.012, y + wd / 2, H / 2), (0.024, wd - 0.005, H), (0, r.randn() * 0.002, 0), grain=2)
        y += wd
    y = Y0
    while y < Y1:
        wd = 0.13 + 0.05 * r.rand()
        pl.box((X0 + 0.011, y + wd / 2, 0.51), (0.022, wd - 0.004, 1.02), grain=2)
        y += wd
    pl.box((X0 + 0.03, (Y0 + Y1) / 2, 1.04), (0.05, Y1 - Y0, 0.05))                 # dado rail
    pl.box((X0 + 0.02, 0.3, 1.78), (0.035, 2.3, 0.09))                               # peg rail
    for py in (-0.7, -0.25, 0.2, 0.65, 1.1):
        pl.cyl((X0 + 0.03, py, 1.78), (X0 + 0.12, py, 1.80), 0.011, 0.014, seg=8)
    # skirting along the back wall, and a plank door in the front wall
    pl.box((0, Y1 - 0.012, 0.07), (X1 - X0, 0.024, 0.14))
    for i in range(5):
        pl.box((0.55 + i * 0.185, Y0 + 0.014, 1.0), (0.18, 0.028, 2.0), grain=2)
    for zz in (0.35, 1.65):
        pl.box((0.92, Y0 + 0.04, zz), (0.9, 0.03, 0.10))
    obs["planks"] = pl.make(coll, M["plank"], bevel=0.003)

    # ---- window: casing, sashes, sill; daylight beyond -------------------------------------------------
    sa = mk.Mesh("Window", 31)
    wy0, wy1, wz0, wz1 = w["y0"], w["y1"], w["z0"], w["z1"]
    cy, cw, chh = (wy0 + wy1) / 2, wy1 - wy0, wz1 - wz0
    for s in (-1, 1):
        sa.box((X1 - 0.02, cy + s * (cw / 2 + 0.055), (wz0 + wz1) / 2), (0.05, 0.11, chh + 0.24), grain=2)        # casing
    sa.box((X1 - 0.02, cy, wz1 + 0.065), (0.05, cw + 0.26, 0.13))
    sa.box((X1 - 0.07, cy, wz0 - 0.03), (0.20, cw + 0.22, 0.05))                                                     # sill
    sa.box((X1 - 0.02, cy, wz0 - 0.10), (0.04, cw + 0.12, 0.10))
    xs = X1 + 0.06
    for s in (-1, 1):
        sa.box((xs, cy + s * (cw / 2 - 0.02), (wz0 + wz1) / 2), (0.04, 0.04, chh), grain=2)                         # stiles
    for zz in (wz0 + 0.02, (wz0 + wz1) / 2, wz1 - 0.02):
        sa.box((xs, cy, zz), (0.045, cw, 0.045))                                                                    # rails
    for k in (1, 2):
        sa.box((xs, wy0 + cw * k / 3, (wz0 + wz1) / 2), (0.022, 0.022, chh), grain=2)                               # glazing bars
    for zz in (wz0 + chh * 0.25, wz0 + chh * 0.75):
        sa.box((xs, cy, zz), (0.022, cw, 0.022))
    obs["window"] = sa.make(coll, M["sash"], bevel=0.003)
    out = mk.Mesh("Outside")
    out.grid((X1 + 2.2, -6, -2.0), (0, 14, 0), (0, 0, 7.0), 1, 1, smooth=False)
    ob = out.make(coll, M["outside"])
    ob.visible_shadow = False
    obs["outside"] = ob

    # ---- stove, pipe, kettle, coal bucket ---------------------------------------------------------------
    st = mk.Mesh("Stove", 41)
    so = Vector((-1.45, 2.42, 0))
    st.box(so + Vector((0, 0, 0.47)), (0.56, 0.44, 0.50))
    st.box(so + Vector((0, 0, 0.735)), (0.62, 0.50, 0.03))
    st.box(so + Vector((0, 0, 0.21)), (0.60, 0.48, 0.03))
    st.box(so + Vector((0, -0.225, 0.50)), (0.30, 0.02, 0.26))                       # door
    st.box(so + Vector((0, -0.228, 0.31)), (0.34, 0.02, 0.05))                       # ash drawer
    st.cyl(so + Vector((0.11, -0.24, 0.50)), so + Vector((0.11, -0.27, 0.50)), 0.012, seg=8)
    for sx in (-1, 1):
        for sy in (-1, 1):
            st.cyl(so + Vector((sx * 0.24, sy * 0.18, 0.20)), so + Vector((sx * 0.27, sy * 0.21, 0.0)), 0.028, 0.018, seg=8)
        st.cyl(so + Vector((sx * 0.12, 0.02, 0.75)), so + Vector((sx * 0.12, 0.02, 0.757)), 0.07, seg=14)      # hob lids
    st.cyl(so + Vector((0, 0.13, 0.75)), so + Vector((0, 0.13, 2.02)), 0.07, seg=16)
    st.cyl(so + Vector((0, 0.13, 1.95)), so + Vector((0, 0.13, 2.08)), 0.078, seg=16)
    st.cyl(so + Vector((0, 0.10, 2.05)), so + Vector((0, 0.62, 2.12)), 0.07, seg=16)
    obs["stove"] = st.make(coll, M["iron"], bevel=0.004)
    em = mk.Mesh("Embers")
    for i in range(5):
        em.box(so + Vector((-0.10 + i * 0.05, -0.237, 0.50)), (0.016, 0.004, 0.16))
    obs["embers"] = em.make(coll, M["ember"])
    tin = mk.Mesh("Tinware", 43)
    tin.lathe(so + Vector((0.13, 0.0, 0.757)), [(0.0, 0.0), (0.085, 0.0), (0.095, 0.05), (0.07, 0.12), (0.035, 0.14), (0.03, 0.155), (0.0, 0.16)], 16)   # kettle
    tin.cyl(so + Vector((0.20, 0.0, 0.84)), so + Vector((0.31, 0.0, 0.90)), 0.014, 0.009, seg=8)
    tin.lathe((-0.72, 2.50, 0.0), [(0.0, 0.0), (0.11, 0.0), (0.14, 0.26), (0.145, 0.27)], 16)                                                            # bucket
    tin.box(so + Vector((0, -0.05, 0.004)), (0.95, 0.85, 0.006))                                                                                           # hearth sheet
    obs["tin"] = tin.make(coll, M["tin"])

    # ---- wooden furniture -----------------------------------------------------------------------------
    fu = mk.Mesh("Furniture", 51)
    chair(fu, (-2.55, 2.45, 0), math.radians(8))
    table(fu, (2.95, 2.55, 0), 0, 0.75, 0.48, 0.72, shelf=0.25)                    # corner table
    # trunk by the left wall
    fu.box((-3.12, 0.25, 0.24), (0.50, 0.98, 0.46))
    fu.box((-3.12, 0.25, 0.50), (0.52, 1.00, 0.07))
    # cabinet on the right wall
    co = Vector((3.33, -2.15, 0))
    fu.box(co + Vector((0, 0, 0.48)), (0.46, 1.30, 0.90))
    fu.box(co + Vector((-0.01, 0, 0.945)), (0.52, 1.38, 0.035))
    for s in (-1, 1):
        fu.box(co + Vector((-0.235, s * 0.31, 0.47)), (0.02, 0.56, 0.74), grain=2)
        fu.cyl(co + Vector((-0.245, s * 0.06, 0.52)), co + Vector((-0.27, s * 0.06, 0.52)), 0.012, seg=8)
    obs["furniture"] = fu.make(coll, M["furn"], bevel=0.004)
    straps = mk.Mesh("Trunk straps")
    for yy in (-0.05, 0.55):
        straps.box((-3.12, yy, 0.27), (0.515, 0.045, 0.545))
    straps.box((-2.865, 0.25, 0.40), (0.012, 0.09, 0.09))
    straps.make(coll, M["iron"], bevel=0.002)
    wh = mk.Mesh("White furniture", 53)
    chair(wh, (2.25, -2.75, 0), math.radians(-150), slats=3)
    table(wh, (2.45, -1.2, 0), math.radians(10), 0.50, 0.50, 0.62, shelf=0.2)
    obs["white"] = wh.make(coll, M["white"], bevel=0.004)

    # ---- armchairs ----------------------------------------------------------------------------------
    soft, legs = mk.Mesh("Armchairs", 61), mk.Mesh("Armchair feet", 62)
    armchair(soft, legs, (2.85, 2.05, 0), math.radians(60))
    armchair(soft, legs, (2.95, -0.45, 0), math.radians(100))
    ob = soft.make(coll, M["leather"], bevel=0.05, subsurf=2)
    ob.modifiers["Bevel"].segments = 3
    obs["armchairs"] = ob
    legs.make(coll, M["furn"])
    cu = mk.Mesh("Cushion")
    cu.box((2.90, -0.42, 0.56), (0.40, 0.12, 0.36), (math.radians(-18), 0, math.radians(100)))
    cu.make(coll, M["cloth"], bevel=0.05, subsurf=2)

    # ---- pictures -------------------------------------------------------------------------------------
    gf, df = mk.Mesh("Gilt frame", 71), mk.Mesh("Dark frames", 72)
    F = FRAME
    obs["landscape"] = picture(gf, coll, M["landscape"], (F["x"], Y1, F["z"]), F["w"], F["h"], "-y", depth=0.06, border=0.085)
    for s in (-1, 1):                                    # an inner fillet, so the frame has a carved step
        gf.box((F["x"] + s * (F["w"] / 2 + 0.008), Y1 - 0.066, F["z"]), (0.022, 0.016, F["h"] + 0.03), grain=2)
        gf.box((F["x"], Y1 - 0.066, F["z"] + s * (F["h"] / 2 + 0.008)), (F["w"] + 0.03, 0.016, 0.022))
    obs["gilt"] = gf.make(coll, M["gilt"], bevel=0.012)
    picture(df, coll, M["portrait1"], (-0.35, Y1, 1.58), 0.20, 0.26, "-y")
    picture(df, coll, M["portrait2"], (X1 - 0.024, -0.95, 1.62), 0.34, 0.42, "-x")
    picture(df, coll, M["portrait3"], (X1 - 0.024, -2.25, 1.72), 0.42, 0.34, "-x")
    picture(df, coll, M["portrait1"], (X1, 2.35, 1.55), 0.24, 0.30, "-x")
    df.make(coll, M["darkframe"], bevel=0.006)

    # ---- small things -----------------------------------------------------------------------------------
    iron, glass = mk.Mesh("Lanterns", 81), mk.Mesh("Lantern glass", 82)
    lantern(iron, glass, (X0 + 0.13, 0.65, 1.46), hang=0.05)
    lantern(iron, glass, (X1 - 0.11, -1.55, 1.38), hang=0.10)
    lantern(iron, glass, (3.30, -1.75, 0.965))
    lantern(iron, glass, (X1 - 0.10, 1.80, 1.50), hang=0.10)
    iron.make(coll, M["iron"])
    glass.make(coll, M["glass"])
    bk = mk.Mesh("Books", 91)
    xb = -0.28
    for i in range(7):                                   # on the cabinet, standing
        t = 0.025 + 0.02 * r.rand()
        hgt = 0.17 + 0.06 * r.rand()
        bk.box((3.36, -2.45 + xb, 0.965 + hgt / 2), (0.14, t, hgt), (r.randn() * 0.03, 0, 0), grain=2)
        xb += t + 0.003
    for i in range(4):                                   # stacked on the corner table and its shelf
        bk.box((2.80 + r.randn() * 0.01, 2.56, 0.735 + 0.015 + i * 0.032), (0.20, 0.14, 0.03), (0, 0, r.randn() * 0.15))
    for i in range(3):
        bk.box((3.0, 2.55, 0.26 + 0.016 + i * 0.03), (0.22, 0.15, 0.028), (0, 0, r.randn() * 0.2))
    bk.box((2.47, -1.22, 0.62 + 0.016), (0.21, 0.15, 0.03), (0, 0, 0.5))
    bk.make(coll, M["books"], bevel=0.003)
    ce_ = mk.Mesh("Vases", 93)
    vase = [(0.0, 0.0), (0.04, 0.0), (0.06, 0.06), (0.05, 0.14), (0.028, 0.19), (0.035, 0.22)]
    ce_.lathe((3.12, 2.60, 0.735), vase, 14)
    ce_.lathe((3.34, -1.72 - 0.45, 0.965), [(a * 1.2, b * 1.2) for a, b in vase], 14)
    ce_.make(coll, M["ceramic"])
    dr = mk.Mesh("Dried flowers", 95)
    dried_bunch(dr, (3.12, 2.60, 0.94), 16, 3)
    dried_bunch(dr, (3.34, -2.17, 1.22), 20, 4, spread=0.14, height=0.3)
    dried_bunch(dr, (X0 + 0.10, 1.1, 1.74), 18, 5, spread=0.05, height=0.34, up=False)
    dried_bunch(dr, (X1 - 0.10, -2.9, 2.2), 14, 6, spread=0.05, height=0.36, up=False)
    dr.make(coll, M["dried"])
    # the music box on the side table: lid open, brass cylinder, a little crank
    mb, mbb = mk.Mesh("Music box", 98), mk.Mesh("Music box brass", 99)
    bo = Vector((2.36, -1.08, 0.635))
    Rb = rz(math.radians(35))
    eb = (0, 0, math.radians(35))
    mb.box(place(Rb, bo, (0, 0, 0.008)), (0.17, 0.11, 0.016), eb)
    for sy_ in (-1, 1):
        mb.box(place(Rb, bo, (0, sy_ * 0.05, 0.04)), (0.17, 0.01, 0.05), eb)
    for sx_ in (-1, 1):
        mb.box(place(Rb, bo, (sx_ * 0.08, 0, 0.04)), (0.01, 0.10, 0.05), eb)
    mb.box(place(Rb, bo, (0, 0.085, 0.115)), (0.17, 0.012, 0.11), Rb @ Euler((math.radians(-20), 0, 0)).to_matrix())
    mbb.cyl(place(Rb, bo, (-0.06, 0, 0.042)), place(Rb, bo, (0.06, 0, 0.042)), 0.019, seg=14)
    mbb.box(place(Rb, bo, (0, -0.028, 0.03)), (0.13, 0.03, 0.004), eb)
    mbb.cyl(place(Rb, bo, (0.085, 0, 0.042)), place(Rb, bo, (0.115, 0, 0.042)), 0.004, seg=6)
    mbb.cyl(place(Rb, bo, (0.115, 0, 0.042)), place(Rb, bo, (0.115, 0, 0.075)), 0.004, seg=6)
    mb.make(coll, M["furn"], bevel=0.002)
    mbb.make(coll, M["brass"])
    # a coat and a rag on the pegs
    cl = mk.Mesh("Hanging cloth", 97)
    def folds(u, v):
        return (0.035 * math.sin(u * 14 + 3 * v) * (0.3 + v) + 0.02 * math.sin(u * 31), 0.03 * math.sin(v * 9 + u * 5) * (1 - v), 0)
    cl.grid((X0 + 0.15, -0.95, 0.72), (0, 0.46, 0), (0, 0, 1.06), 18, 14, lambda u, v: folds(u, 1 - v))
    cl.grid((X0 + 0.14, -0.38, 1.18), (0, 0.24, 0), (0, 0, 0.60), 10, 10, lambda u, v: folds(u * 0.6 + 2, 1 - v))
    cl.make(coll, M["cloth"], solidify=0.006)
    # rug, lying a little askew downstage
    rg = mk.Mesh("Rug")
    rgw, rgd = 2.7, 1.75
    Rr = rz(math.radians(14))
    o = Vector((-1.0, -1.55, 0.004))
    rg.grid(o + Rr @ Vector((-rgw / 2, -rgd / 2, 0)), Rr @ Vector((rgw, 0, 0)), Rr @ Vector((0, rgd, 0)), 24, 16,
            lambda u, v: (0, 0, 0.004 * math.sin(u * 23 + v * 7) * math.sin(v * 17)))
    obs["rug"] = rg.make(coll, M["rug"], solidify=0.008)
    return obs
