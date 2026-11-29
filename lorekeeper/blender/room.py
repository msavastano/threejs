"""The room, the desk and everything on it, modelled and shaded from code (no downloaded assets).

Frame: see stage.py. The desk top is z = 0, the desk stands in the back-left corner, the window is in the
left wall, and the camera comes in from the far right-front of the room.
"""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

import mk
import stage as S

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")


# =====================================================================================================
# materials
# =====================================================================================================
def m_wood(name, dark, light, rough=0.5, grain=26.0, bump=0.25, coat=0.0):
    N = mk.Nodes(name)
    uv = N.n("TexCoord").outputs["UV"]
    rnd = N.n("Attribute", attribute_name="rnd").outputs["Color"]
    vec = N.n("VectorMath", {0: uv, 1: N.n("VectorMath", {0: rnd, 3: 9.0}, operation="SCALE").outputs[0]}, operation="ADD").outputs[0]
    g, _ = N.noise(N.mapping(vec, scale=(1.3, grain, 1.0)), 3.0, 5.0, 0.6, 1.4)
    big, _ = N.noise(vec, 2.1, 3.0, 0.5, 0.3)
    col = N.mix(N.ramp(g, [(0.30, (0, 0, 0)), (0.70, (1, 1, 1))]), dark, light)
    col = N.mix(N.math("MULTIPLY", big, 0.35), col, [c * 0.55 for c in dark])
    r = N.n("SeparateColor", {0: rnd}).outputs[0]
    tint = N.math("MULTIPLY_ADD", r, 0.36, 0.80)
    col = N.mix(1.0, col, N.n("CombineColor", {0: tint, 1: tint, 2: tint}).outputs[0], "MULTIPLY")
    rr = N.math("MULTIPLY_ADD", g, 0.18, rough - 0.09)
    ins = {"Base Color": col, "Roughness": rr, "Normal": N.bump(g, bump, 0.003)}
    b = N.bsdf(**ins)
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.12
    return N.mat


def m_simple(name, color, rough=0.6, metallic=0.0, noise=0.0, noise_scale=40.0, bump=0.0, emit=None, emit_strength=1.0, rnd_amt=0.0, coat=0.0):
    N = mk.Nodes(name)
    col = tuple(color) + (1.0,)
    ins = {"Roughness": rough, "Metallic": metallic}
    if noise or bump:
        P = N.n("TexCoord").outputs["Object"]
        f, _ = N.noise(P, noise_scale, 4.0, 0.6)
        if noise:
            col = N.mix(N.math("MULTIPLY", f, noise), color, [c * 0.45 for c in color])
        if bump:
            ins["Normal"] = N.bump(f, bump, 0.002)
    if rnd_amt:
        rnd = N.n("Attribute", attribute_name="rnd").outputs["Color"]
        r = N.n("SeparateColor", {0: rnd}).outputs[0]
        tint = N.math("MULTIPLY_ADD", r, rnd_amt, 1.0 - rnd_amt / 2)
        col = N.mix(1.0, col, N.n("CombineColor", {0: tint, 1: tint, 2: tint}).outputs[0], "MULTIPLY")
    ins["Base Color"] = col
    if emit is not None:
        ins["Emission Color"] = tuple(emit) + (1.0,)
        ins["Emission Strength"] = emit_strength
    b = N.bsdf(**ins)
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.08
    return N.mat


def m_books(name):
    """Book cloth: the colour comes from the per-piece random attribute."""
    N = mk.Nodes(name)
    rnd = N.n("Attribute", attribute_name="rnd").outputs["Color"]
    r = N.n("SeparateColor", {0: rnd}).outputs
    col = N.ramp(r[0], [(0.0, (0.20, 0.035, 0.03)), (0.2, (0.03, 0.10, 0.09)), (0.4, (0.32, 0.22, 0.09)), (0.6, (0.04, 0.06, 0.16)),
                        (0.8, (0.16, 0.10, 0.06)), (1.0, (0.28, 0.06, 0.05))], "CONSTANT")
    f, _ = N.noise(N.n("TexCoord").outputs["Object"], 300.0, 2.0, 0.6)
    N.bsdf(**{"Base Color": col, "Roughness": 0.72, "Normal": N.bump(f, 0.25, 0.001)})
    return N.mat


def m_rug(name):
    N = mk.Nodes(name)
    P = N.n("TexCoord").outputs["Object"]
    xyz = N.n("SeparateXYZ", {0: P}).outputs
    band = N.math("ABSOLUTE", N.math("SINE", N.math("MULTIPLY", xyz[0], 9.0)))
    band2 = N.math("ABSOLUTE", N.math("SINE", N.math("MULTIPLY", xyz[1], 9.0)))
    k = N.math("MULTIPLY", band, band2)
    col = N.ramp(k, [(0.0, (0.05, 0.03, 0.016)), (0.25, (0.055, 0.012, 0.010)), (0.6, (0.020, 0.020, 0.024)), (1.0, (0.055, 0.012, 0.010))])
    f, _ = N.noise(P, 220.0, 2.0, 0.7)
    N.bsdf(**{"Base Color": col, "Roughness": 0.95, "Normal": N.bump(f, 0.6, 0.003)})
    return N.mat


def m_screen(name, image_path, strength=1.35):
    """The laptop display: the captured page as light, under a glossy glass."""
    N = mk.Nodes(name)
    tex = N.n("TexImage")
    if image_path and os.path.exists(image_path):
        tex.image = bpy.data.images.load(os.path.abspath(image_path), check_existing=True)
    tex.extension = "EXTEND"
    N.link(N.n("TexCoord").outputs["UV"], tex.inputs["Vector"])
    N.bsdf(**{"Base Color": (0.004, 0.004, 0.005, 1), "Roughness": 0.16, "Emission Color": tex.outputs["Color"], "Emission Strength": strength})
    return N.mat


def m_image(name, image_path, rough=0.6, emit=0.0):
    N = mk.Nodes(name)
    tex = N.n("TexImage")
    if image_path and os.path.exists(image_path):
        tex.image = bpy.data.images.load(os.path.abspath(image_path), check_existing=True)
    N.link(N.n("TexCoord").outputs["UV"], tex.inputs["Vector"])
    ins = {"Base Color": tex.outputs["Color"], "Roughness": rough}
    if emit:
        ins["Emission Color"] = tex.outputs["Color"]
        ins["Emission Strength"] = emit
    N.bsdf(**ins)
    return N.mat


def m_sky(name):
    """What the window looks out on: a night sky that is lighter toward the horizon."""
    N = mk.Nodes(name)
    z = N.n("SeparateXYZ", {0: N.n("NewGeometry").outputs["Position"]}).outputs[2]
    col = N.ramp(N.math("MULTIPLY_ADD", z, 0.5, 0.35), [(0.0, (0.05, 0.09, 0.20)), (0.6, (0.012, 0.022, 0.07)), (1.0, (0.004, 0.008, 0.03))])
    N.emission(col, 1.6)
    return N.mat


def m_voxel(name="Voxel"):
    """Voxel characters: colour and glow come from per-vertex attributes written by voxmesh. Every cube face
    carries a 0..1 UV; a thin dark groove is drawn (and bumped) along its edges so each cube reads as a pixel."""
    N = mk.Nodes(name)
    col = N.n("Attribute", attribute_name="Col").outputs["Color"]
    emit = N.n("Attribute", attribute_name="emit").outputs["Fac"]
    uv = N.n("SeparateXYZ", {0: N.n("TexCoord").outputs["UV"]}).outputs
    du = N.math("MINIMUM", uv[0], N.math("SUBTRACT", 1.0, uv[0]))
    dv = N.math("MINIMUM", uv[1], N.math("SUBTRACT", 1.0, uv[1]))
    d = N.math("MINIMUM", du, dv)
    flat = N.n("MapRange", {"Value": d, "From Min": 0.025, "From Max": 0.085}, interpolation_type="SMOOTHSTEP").outputs[0]
    shade = N.math("MULTIPLY_ADD", flat, 0.72, 0.28)
    base = N.mix(1.0, col, N.n("CombineColor", {0: shade, 1: shade, 2: shade}).outputs[0], "MULTIPLY")
    # per-object light, animated by bake_film: `glow` adds to every cube's emission, `tintmix` pulls its colour toward `tint`
    glow = N.n("Attribute", attribute_type="OBJECT", attribute_name="glow").outputs["Fac"]
    tint = N.n("Attribute", attribute_type="OBJECT", attribute_name="tint").outputs["Color"]
    tmix = N.n("Attribute", attribute_type="OBJECT", attribute_name="tintmix").outputs["Fac"]
    ecol = N.mix(tmix, col, tint)
    N.bsdf(**{"Base Color": base, "Roughness": N.math("MULTIPLY_ADD", flat, -0.25, 0.70), "Emission Color": ecol,
              "Emission Strength": N.math("ADD", emit, glow), "Normal": N.bump(flat, 0.55, 0.0006)})
    N.mat["film_voxel"] = True
    return N.mat


def materials(screen_image=None):
    M = {}
    M["desk"] = m_wood("Desk", (0.085, 0.040, 0.018), (0.30, 0.155, 0.065), rough=0.38, grain=30.0, bump=0.18, coat=0.25)
    M["floor"] = m_wood("Floor", (0.050, 0.028, 0.016), (0.17, 0.095, 0.050), rough=0.45, grain=22.0, bump=0.3)
    M["shelf"] = m_wood("Shelf", (0.10, 0.055, 0.03), (0.34, 0.20, 0.10), rough=0.55, grain=26.0)
    M["pencilwood"] = m_simple("PencilWood", (0.62, 0.42, 0.24), rough=0.7)
    M["wall"] = m_simple("Wall", (0.045, 0.085, 0.085), rough=0.9, noise=0.25, noise_scale=3.0, bump=0.08)
    M["trim"] = m_simple("Trim", (0.50, 0.46, 0.38), rough=0.6)
    M["ceiling"] = m_simple("Ceiling", (0.30, 0.29, 0.26), rough=0.95)
    M["alu"] = m_simple("Aluminium", (0.20, 0.205, 0.22), rough=0.34, metallic=0.9, noise=0.08, noise_scale=400.0)
    M["key"] = m_simple("Key", (0.012, 0.012, 0.014), rough=0.5)
    M["black"] = m_simple("Black", (0.008, 0.008, 0.009), rough=0.35)
    M["bezel"] = m_simple("Bezel", (0.004, 0.004, 0.005), rough=0.2)
    M["brass"] = m_simple("Brass", (0.80, 0.52, 0.18), rough=0.3, metallic=1.0, noise=0.15, noise_scale=60.0)
    M["lampshade"] = m_simple("LampShade", (0.035, 0.10, 0.085), rough=0.35, coat=0.6)
    M["bulb"] = m_simple("Bulb", (1.0, 0.8, 0.5), emit=(1.0, 0.62, 0.28), emit_strength=38.0)
    M["fairy"] = m_simple("Fairy", (1.0, 0.8, 0.5), emit=(1.0, 0.56, 0.20), emit_strength=42.0)
    M["wire"] = m_simple("Wire", (0.01, 0.012, 0.01), rough=0.5)
    M["books"] = m_books("Books")
    M["pages"] = m_simple("Pages", (0.78, 0.72, 0.58), rough=0.9, noise=0.2, noise_scale=900.0)
    M["ceramic"] = m_simple("Ceramic", (0.72, 0.66, 0.54), rough=0.22, noise=0.12, noise_scale=30.0, coat=0.4)
    M["coffee"] = m_simple("Coffee", (0.035, 0.016, 0.008), rough=0.08)
    M["terracotta"] = m_simple("Terracotta", (0.48, 0.20, 0.10), rough=0.85, noise=0.3, noise_scale=80.0, bump=0.2)
    M["leaf"] = m_simple("Leaf", (0.05, 0.22, 0.07), rough=0.45, rnd_amt=0.5)
    M["soil"] = m_simple("Soil", (0.03, 0.02, 0.012), rough=1.0)
    M["die"] = m_simple("Die", (0.42, 0.02, 0.035), rough=0.18, coat=0.5)
    M["pencil"] = m_simple("PencilPaint", (0.85, 0.52, 0.04), rough=0.35)
    M["graphite"] = m_simple("Graphite", (0.03, 0.03, 0.035), rough=0.4, metallic=0.3)
    M["rubber"] = m_simple("Rubber", (0.80, 0.36, 0.38), rough=0.8)
    M["eraser"] = m_simple("Eraser", (0.82, 0.80, 0.74), rough=0.85)
    M["notebook"] = m_simple("Notebook", (0.025, 0.06, 0.045), rough=0.65, noise=0.2, noise_scale=500.0, bump=0.15)
    M["sticky"] = m_simple("Sticky", (0.85, 0.70, 0.18), rough=0.85)
    M["fabric"] = m_simple("Fabric", (0.035, 0.035, 0.045), rough=0.95, noise=0.3, noise_scale=600.0, bump=0.3)
    M["curtain"] = m_simple("Curtain", (0.30, 0.25, 0.19), rough=0.95, noise=0.2, noise_scale=300.0, bump=0.2)
    M["chrome"] = m_simple("Chrome", (0.55, 0.55, 0.58), rough=0.25, metallic=1.0)
    M["frame"] = m_simple("Frame", (0.035, 0.022, 0.014), rough=0.45)
    M["rug"] = m_rug("Rug")
    M["sky"] = m_sky("Sky")
    M["moon"] = m_simple("MoonDisc", (1, 1, 1), emit=(0.80, 0.88, 1.0), emit_strength=9.0)
    M["screen"] = m_screen("Screen", screen_image)
    M["print1"] = m_image("Print1", os.path.join(ASSETS, "prints", "trailer_wolf.jpg"))
    M["print2"] = m_image("Print2", os.path.join(ASSETS, "prints", "trailer_inn.jpg"))
    M["print3"] = m_image("Print3", os.path.join(ASSETS, "prints", "trailer_smithy.jpg"))
    M["voxel"] = m_voxel()
    return M


# =====================================================================================================
# kit: one mesh per (material, bevel) so a prop is a few calls
# =====================================================================================================
class Kit:
    def __init__(self, coll, M):
        self.coll, self.M, self.meshes = coll, M, {}

    def __call__(self, mat, bevel=0.0, seed=None):
        key = (mat, bevel)
        if key not in self.meshes:
            self.meshes[key] = mk.Mesh(f"{mat}_{int(bevel * 10000)}", seed=seed or (len(self.meshes) + 3))
        return self.meshes[key]

    def finish(self):
        out = []
        for (mat, bevel), mesh in self.meshes.items():
            if mesh.v:
                out.append(mesh.make(self.coll, self.M[mat], bevel=bevel))
        return out


def rz(a):
    return Matrix.Rotation(a, 3, "Z")


def V(*p):
    return Vector(p)


def quad(coll, name, corners, mat, uvs=((0, 1), (1, 1), (1, 0), (0, 0))):
    """A single textured rectangle: corners top-left, top-right, bottom-right, bottom-left."""
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(c) for c in corners], [], [(3, 2, 1, 0)])
    uv = me.uv_layers.new(name="UVMap")
    order = (3, 2, 1, 0)
    for li, vi in enumerate(order):
        uv.data[li].uv = uvs[vi]
    me.materials.append(mat)
    me.update()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


# =====================================================================================================
# the shell: floor, walls, window
# =====================================================================================================
def build_shell(K):
    r = np.random.RandomState(11)
    x0, x1, y0, y1 = S.WALL_LEFT, S.ROOM_X1, S.ROOM_Y0, S.WALL_BACK
    # floor boards run along x
    bw = 0.135
    y = y0
    while y < y1:
        x = x0
        while x < x1:
            L = min(x1 - x, r.uniform(0.9, 2.2))
            K("floor", 0.0015).box((x + L / 2, y + bw / 2, S.FLOOR - 0.01), (L - 0.002, bw - 0.002, 0.02))
            x += L
        y += bw
    t = 0.10
    H = S.CEIL - S.FLOOR
    zc = (S.CEIL + S.FLOOR) / 2
    wall = K("wall")
    wall.box(((x0 + x1) / 2, y1 + t / 2, zc), (x1 - x0 + 2 * t, t, H))                 # back
    wall.box((x1 + t / 2, (y0 + y1) / 2, zc), (t, y1 - y0, H))                         # right
    wall.box(((x0 + x1) / 2, y0 - t / 2, zc), (x1 - x0 + 2 * t, t, H))                 # front (behind the camera)
    W = S.WINDOW                                                                       # left wall with the window opening
    wall.box((x0 - t / 2, (y0 + W["y0"]) / 2, zc), (t, W["y0"] - y0, H))
    wall.box((x0 - t / 2, (W["y1"] + y1) / 2, zc), (t, y1 - W["y1"], H))
    wall.box((x0 - t / 2, (W["y0"] + W["y1"]) / 2, (S.FLOOR + W["z0"]) / 2), (t, W["y1"] - W["y0"], W["z0"] - S.FLOOR))
    wall.box((x0 - t / 2, (W["y0"] + W["y1"]) / 2, (S.CEIL + W["z1"]) / 2), (t, W["y1"] - W["y0"], S.CEIL - W["z1"]))
    K("ceiling").box(((x0 + x1) / 2, (y0 + y1) / 2, S.CEIL + 0.05), (x1 - x0 + 2 * t, y1 - y0 + 2 * t, 0.1))
    trim = K("trim", 0.003)
    trim.box(((x0 + x1) / 2, y1 - 0.008, S.FLOOR + 0.05), (x1 - x0, 0.016, 0.10))
    trim.box((x0 + 0.008, (y0 + W["y0"]) / 2, S.FLOOR + 0.05), (0.016, W["y0"] - y0, 0.10))
    trim.box((x0 + 0.008, (y0 + y1) / 2, S.FLOOR + 0.05), (0.016, y1 - y0, 0.10))
    # window frame, sill and glazing bars
    yc, zc2 = (W["y0"] + W["y1"]) / 2, (W["z0"] + W["z1"]) / 2
    wy, wz = W["y1"] - W["y0"], W["z1"] - W["z0"]
    fx = x0 - t / 2
    for yy in (W["y0"] + 0.02, W["y1"] - 0.02, yc):
        trim.box((fx, yy, zc2), (0.05, 0.04 if yy != yc else 0.028, wz))
    for zz in (W["z0"] + 0.02, W["z1"] - 0.02, zc2 + 0.12):
        trim.box((fx, yc, zz), (0.05, wy, 0.04 if zz != zc2 + 0.12 else 0.028))
    trim.box((x0 + 0.03, yc, W["z0"] - 0.012), (0.10, wy + 0.10, 0.024))
    # curtains gathered at both sides
    cur = K("curtain")
    for side, yy in ((-1, W["y0"] - 0.05), (1, W["y1"] + 0.05)):
        def folds(u, v, side=side):
            return (0.035 * math.sin(u * 26.0) * (0.5 + 0.5 * v) + 0.02 * math.sin(u * 7.0 + 1.0), 0.0, 0.0)
        cur.grid((x0 + 0.07, yy - 0.17, S.FLOOR + 0.04), (0, 0.34, 0), (0, 0, W["z1"] + 0.16 - S.FLOOR), 44, 6, fn=folds)
    K("brass").cyl((x0 + 0.07, W["y0"] - 0.32, W["z1"] + 0.16), (x0 + 0.07, W["y1"] + 0.32, W["z1"] + 0.16), 0.010)
    # the rug under the chair
    K("rug").box((0.55, -1.25, S.FLOOR + 0.006), (2.3, 1.6, 0.012))


def build_sky(coll, M):
    x = S.WALL_LEFT - 2.5
    sky = quad(coll, "Sky", [(x, 3, 4), (x, -6, 4), (x, -6, -3), (x, 3, -3)], M["sky"])
    # the moon, placed where the opening shot sees it through the window
    me = bpy.data.meshes.new("MoonDisc")
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=0.17, matrix=Matrix.Translation((x + 0.02, -1.62, 1.42)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M["moon"])
    ob = bpy.data.objects.new("MoonDisc", me)
    coll.objects.link(ob)
    return sky


# =====================================================================================================
# furniture
# =====================================================================================================
def build_desk(K):
    D = S.DESK
    cx, cy = (D["x0"] + D["x1"]) / 2, (D["y0"] + D["y1"]) / 2
    w, d = D["x1"] - D["x0"], D["y1"] - D["y0"]
    top = K("desk", 0.004)
    # three long boards make the top
    for i in range(3):
        bd = d / 3
        top.box((cx, D["y0"] + bd * (i + 0.5), -D["thick"] / 2), (w, bd - 0.0012, D["thick"]), grain=0)
    leg = K("desk", 0.003)
    for sx in (-1, 1):
        for sy in (-1, 1):
            leg.box((cx + sx * (w / 2 - 0.05), cy + sy * (d / 2 - 0.05), (-D["thick"] + S.FLOOR) / 2), (0.05, 0.05, S.DESK_H - D["thick"]), grain=2)
    leg.box((cx, D["y1"] - 0.05, -D["thick"] - 0.045), (w - 0.10, 0.02, 0.09), grain=0)
    leg.box((cx, D["y0"] + 0.05, -D["thick"] - 0.045), (w - 0.10, 0.02, 0.09), grain=0)
    for sx in (-1, 1):
        leg.box((cx + sx * (w / 2 - 0.05), cy, -D["thick"] - 0.045), (0.02, d - 0.10, 0.09), grain=1)
    # a drawer under the right half
    leg.box((0.42, cy - 0.01, -D["thick"] - 0.085), (0.52, d - 0.06, 0.13), grain=0)
    K("brass", 0.002).box((0.42, D["y0"] + 0.012, -D["thick"] - 0.085), (0.11, 0.012, 0.014))


def build_shelf(K, M, coll):
    z = 0.60
    sh = K("shelf", 0.003)
    sh.box((-0.02, S.WALL_BACK - 0.105, z), (1.50, 0.21, 0.026), grain=0)
    for x in (-0.60, 0.56):
        K("black", 0.002).box((x, S.WALL_BACK - 0.09, z - 0.07), (0.02, 0.17, 0.02))
        K("black", 0.002).box((x, S.WALL_BACK - 0.012, z - 0.10), (0.02, 0.02, 0.18))
    # a row of books, a few leaning
    r = np.random.RandomState(5)
    x = -0.70
    while x < 0.02:
        bw, bh, bd = r.uniform(0.018, 0.042), r.uniform(0.17, 0.25), r.uniform(0.12, 0.16)
        lean = math.radians(r.choice([0, 0, 0, 0, 6])) if x > -0.6 else 0
        book(K, (x + bw / 2, S.WALL_BACK - 0.11, z + 0.013), (bd, bw, bh), upright=True, lean=lean, rnd=r.rand(3))
        x += bw + 0.002 + (0.02 if lean else 0)
    pot(K, (0.30, S.WALL_BACK - 0.11, z + 0.013), 0.055, 0.075, leaves=11, seed=3, trailing=True)
    K("brass").lathe((0.58, S.WALL_BACK - 0.11, z + 0.013), [(0.0, 0.0), (0.03, 0.0), (0.035, 0.012), (0.012, 0.03), (0.010, 0.09), (0.03, 0.10), (0.032, 0.11), (0.0, 0.112)], seg=18)
    # three framed prints of the game's 2D trailer on the back wall
    for i, (x, zc, w, h, mat) in enumerate(((-0.40, 1.06, 0.34, 0.20, "print1"), (0.05, 1.12, 0.30, 0.18, "print2"), (0.47, 1.04, 0.30, 0.18, "print3"))):
        picture(K, coll, M[mat], f"Print{i}", (x, S.WALL_BACK, zc), w, h)


def picture(K, coll, mat, name, c, w, h, border=0.022, depth=0.018):
    x, y, z = c
    fr = K("frame", 0.002)
    for sx in (-1, 1):
        fr.box((x + sx * (w / 2 + border / 2), y - depth / 2, z), (border, depth, h + 2 * border))
    for sz in (-1, 1):
        fr.box((x, y - depth / 2, z + sz * (h / 2 + border / 2)), (w, depth, border))
    yy = y - depth * 0.45
    quad(coll, name, [(x - w / 2, yy, z + h / 2), (x + w / 2, yy, z + h / 2), (x + w / 2, yy, z - h / 2), (x - w / 2, yy, z - h / 2)], mat)


def book(K, c, size, yaw=0.0, upright=False, lean=0.0, rnd=None):
    """A book lying flat (size = w, d, h; spine on its -y side) or standing on a shelf (size = depth, thickness, height)."""
    x, y, z = c
    w, d, h = size
    rnd = np.random.RandomState(int(abs(x * 1e4 + y * 1e3))).rand(3) if rnd is None else rnd
    cover, pages = K("books", 0.0012), K("pages")
    if upright:
        R = Euler((lean, 0, 0)).to_matrix()
        o = Vector((x, y, z))
        cover.box(o + R @ Vector((0, -d / 2 + 0.0015, h / 2)), (w, 0.003, h), rot=R, rnd=rnd)
        cover.box(o + R @ Vector((0, d / 2 - 0.0015, h / 2)), (w, 0.003, h), rot=R, rnd=rnd)
        cover.box(o + R @ Vector((-w / 2 + 0.0015, 0, h / 2)), (0.003, d, h), rot=R, rnd=rnd)
        pages.box(o + R @ Vector((0.002, 0, h / 2)), (w - 0.008, d - 0.006, h - 0.008), rot=R)
        return
    R = rz(yaw)
    o = Vector((x, y, z))
    cover.box(o + R @ Vector((0, 0, 0.0015)), (w, d, 0.003), rot=R, rnd=rnd)
    cover.box(o + R @ Vector((0, 0, h - 0.0015)), (w, d, 0.003), rot=R, rnd=rnd)
    cover.box(o + R @ Vector((0, -d / 2 + 0.0015, h / 2)), (w, 0.003, h), rot=R, rnd=rnd)
    pages.box(o + R @ Vector((0, 0.003, h / 2)), (w - 0.008, d - 0.008, h - 0.006), rot=R)


def pot(K, c, r, h, leaves=9, seed=1, trailing=False):
    x, y, z = c
    K("terracotta").lathe(c, [(0.0, 0.0), (r * 0.72, 0.0), (r, h * 0.86), (r * 1.08, h * 0.86), (r * 1.08, h), (r * 0.92, h), (r * 0.90, h * 0.9), (0.0, h * 0.9)], seg=22)
    K("soil").cyl((x, y, z + h * 0.86), (x, y, z + h * 0.91), r * 0.9, seg=18)
    rs = np.random.RandomState(seed)
    leaf = K("leaf")
    for i in range(leaves):
        a = 2 * math.pi * i / leaves + rs.uniform(-0.2, 0.2)
        tilt = rs.uniform(0.35, 1.05)
        L = rs.uniform(0.9, 1.6) * r * (1.6 if trailing else 1.0)
        base = Vector((x + math.cos(a) * r * 0.3, y + math.sin(a) * r * 0.3, z + h * 0.9))
        mid = base + Vector((math.cos(a) * math.sin(tilt), math.sin(a) * math.sin(tilt), math.cos(tilt))) * L * 0.6
        droop = -0.9 * L if trailing and i % 2 == 0 else 0.0
        tip = mid + Vector((math.cos(a) * math.sin(tilt + 0.5), math.sin(a) * math.sin(tilt + 0.5), math.cos(tilt + 0.5))) * L * 0.5 + Vector((0, 0, droop * 0.5))
        rr = rs.rand(3)
        leaf.cyl(base, mid, r * 0.07, r * 0.16, seg=6, rnd=rr)
        leaf.cyl(mid, tip, r * 0.16, r * 0.01, seg=6, rnd=rr)


def build_laptop(K, coll, M):
    L = S.LAPTOP
    o, Rn = S.laptop_frame()
    R = Matrix(Rn.tolist())
    o = Vector(o)
    w, d, bh = L["w"], L["d"], L["base_h"]

    def P(x, y, z):
        return o + R @ Vector((x, y, z))

    alu = K("alu", 0.003)
    alu.box(P(0, -d / 2, -bh / 2), (w, d, bh), rot=R)
    K("black").box(P(0, -d * 0.36, 0.0003), (w * 0.86, d * 0.50, 0.0006), rot=R)          # keyboard well
    keys = K("key", 0.0008)
    rows = [14, 14, 14, 13, 12, 9]
    kw_total, kd = w * 0.83, d * 0.50 / 6.3
    for ri, n in enumerate(rows):
        yk = -d * 0.36 + d * 0.25 - kd * (ri + 0.5) - 0.002 * ri
        if ri == 5:        # the bottom row with a wide space bar
            widths = [1, 1, 1, 1.25, 5.5, 1.25, 1, 1, 1]
        elif ri in (2, 3, 4):
            widths = [1.6 + 0.25 * (ri - 2)] + [1] * (n - 2) + [1.6 + 0.25 * (4 - ri)]
        else:
            widths = [1] * n
        unit = kw_total / sum(widths)
        xk = -kw_total / 2
        for wk in widths:
            keys.box(P(xk + wk * unit / 2, yk, 0.0012), (wk * unit - 0.0022, kd - 0.0022, 0.0018), rot=R)
            xk += wk * unit
    K("bezel").box(P(0, -d * 0.83, 0.0003), (w * 0.34, d * 0.24, 0.0006), rot=R)
    K("black").cyl(P(-w * 0.40, 0.003, 0.004), P(w * 0.40, 0.003, 0.004), 0.0055, seg=12)  # hinge
    # the lid
    _, right, up, normal = S.lid_axes()
    right, up, normal = Vector(right), Vector(up), Vector(normal)
    Rl = Matrix((right, normal * -1.0, up)).transposed()        # columns: x = right, y = into the lid's back, z = up the lid
    lid_c = o + up * (L["lid_h"] / 2)
    alu.box(lid_c, (w, L["lid_t"], L["lid_h"]), rot=Rl)
    K("bezel").box(lid_c + normal * (L["lid_t"] / 2 + 0.0002), (w - 0.006, 0.0006, L["lid_h"] - 0.006), rot=Rl)
    c = [Vector(S.screen_point(u, v)) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
    scr = quad(coll, "Screen", c, M["screen"])
    return scr


def build_lamp(K, coll):
    bx, by = S.LAMP["base"]
    hx, hy, hz = S.LAMP["head"]
    brass, shade = K("brass"), K("lampshade")
    brass.lathe((bx, by, 0), [(0.0, 0.0), (0.075, 0.0), (0.078, 0.006), (0.070, 0.016), (0.020, 0.022), (0.012, 0.035), (0.0, 0.035)], seg=28)
    elbow = Vector((bx - 0.03, by + 0.05, 0.30))
    brass.cyl((bx, by, 0.03), elbow, 0.0065, seg=10)
    brass.cyl(elbow, (hx - 0.02, hy + 0.012, hz + 0.03), 0.0065, seg=10)
    brass.cyl(elbow + Vector((0, -0.012, 0)), elbow + Vector((0, 0.012, 0)), 0.012, seg=12)
    head = Vector((hx, hy, hz))
    aim = (Vector(S.LAMP["aim"]) - head).normalized()
    # shade: a cone opening along `aim`
    zax = aim
    xax = zax.cross(Vector((0, 0, 1))).normalized()
    yax = zax.cross(xax)
    Rm = Matrix((xax, yax, zax)).transposed()
    prof = [(0.018, -0.045), (0.022, -0.04), (0.030, -0.01), (0.075, 0.055), (0.078, 0.058), (0.072, 0.055), (0.028, -0.008), (0.018, -0.03)]
    seg = 28
    verts, faces = [], []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for rr, hh in prof:
            verts.append(head + Rm @ Vector((rr * math.cos(a), rr * math.sin(a), hh)))
    n = len(prof)
    for i in range(seg):
        j = (i + 1) % seg
        for k in range(n - 1):
            faces.append([i * n + k, j * n + k, j * n + k + 1, i * n + k + 1])
    shade._add(verts, faces, [[(0, 0), (1, 0), (1, 1), (0, 1)]] * len(faces), smooth=True)
    bulb = bpy.data.objects.new("Bulb", bpy.data.meshes.new("Bulb"))
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=0.017)
    bm.to_mesh(bulb.data)
    bm.free()
    bulb.location = head + aim * 0.012
    coll.objects.link(bulb)
    return bulb, head, aim


def build_props(K, coll, M):
    # the stack of books on the right, biggest at the bottom
    z = 0.0
    bx, by = S.BOOKS["c"]
    for i, (w, d, h, extra) in enumerate(S.BOOKS["stack"]):
        book(K, (bx, by, z), (w, d, h), yaw=S.BOOKS["yaw"] + math.radians(extra), rnd=np.array([0.05 + 0.4 * i, 0.3, 0.6]))
        z += h
    # mug with a handle and coffee
    mx, my = S.MUG["c"]
    r, h = S.MUG["r"], S.MUG["h"]
    K("ceramic").lathe((mx, my, 0), [(0.0, 0.0), (r * 0.86, 0.0), (r, 0.006), (r, h), (r - 0.004, h), (r - 0.004, 0.008), (0.0, 0.008)], seg=32)
    K("coffee").cyl((mx, my, h * 0.80), (mx, my, h * 0.82), r - 0.004, seg=28)
    pts = [Vector((mx + r - 0.002 + 0.026 * math.sin(a), my, h * 0.5 + 0.028 * math.cos(a))) for a in np.linspace(0.15, math.pi - 0.15, 9)]
    for a, b in zip(pts[:-1], pts[1:]):
        K("ceramic").cyl(a, b, 0.0058, seg=10)
    # pencil cup at the back
    cx, cy = S.CUP["c"]
    r, h = S.CUP["r"], S.CUP["h"]
    K("black").lathe((cx, cy, 0), [(0.0, 0.0), (r, 0.0), (r, h), (r - 0.003, h), (r - 0.003, 0.004), (0.0, 0.004)], seg=24)
    rs = np.random.RandomState(8)
    for i in range(7):
        a = rs.uniform(0, 2 * math.pi)
        tilt = rs.uniform(0.08, 0.28)
        base = Vector((cx + math.cos(a) * r * 0.45, cy + math.sin(a) * r * 0.45, 0.006))
        dirv = Vector((math.cos(a) * math.sin(tilt), math.sin(a) * math.sin(tilt), math.cos(tilt)))
        pencil(K, base, dirv, rs.uniform(0.13, 0.17), paint=("pencil", "rubber", "lampshade", "die")[i % 4])
    # a pencil lying on the desk, its tip toward the laptop
    pc = S.PENCIL
    dirv = Vector((math.cos(pc["yaw"]), math.sin(pc["yaw"]), 0))
    pencil(K, Vector((pc["c"][0], pc["c"][1], pc["r"])) - dirv * pc["length"] / 2, dirv, pc["length"], r=pc["r"])
    # notebook with an elastic band, and a pad of sticky notes
    nb = S.NOTEBOOK
    Rn = rz(nb["yaw"])
    o = Vector((nb["c"][0], nb["c"][1], 0))
    K("notebook", 0.0015).box(o + Vector((0, 0, nb["h"] / 2)), (nb["w"], nb["d"], nb["h"]), rot=Rn)
    K("pages").box(o + Rn @ Vector((0.002, 0, nb["h"] / 2)), (nb["w"] - 0.002, nb["d"] - 0.006, nb["h"] - 0.004), rot=Rn)
    K("black").box(o + Rn @ Vector((nb["w"] * 0.32, 0, nb["h"] / 2)), (0.006, nb["d"] + 0.001, nb["h"] + 0.001), rot=Rn)
    er = S.ERASER
    K("eraser", 0.002).box((er["c"][0], er["c"][1], er["size"][2] / 2), er["size"], rot=rz(er["yaw"]))
    K("sticky", 0.0005).box((-0.21, 0.20, 0.006), (0.076, 0.076, 0.012), rot=rz(0.3))
    # the plant at the front-left corner
    pot(K, (S.PLANT["c"][0], S.PLANT["c"][1], 0), S.PLANT["r"], S.PLANT["h"], leaves=12, seed=4)
    # a d20
    die = bpy.data.objects.new("Die", bpy.data.meshes.new("Die"))
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=S.DIE["size"] / 2 * 1.2)
    bm.to_mesh(die.data)
    bm.free()
    die.data.materials.append(M["die"])
    bev = die.modifiers.new("Bevel", "BEVEL")
    bev.width, bev.segments = 0.0006, 2
    coll.objects.link(die)
    die.location = (S.DIE["c"][0], S.DIE["c"][1], S.DIE["size"] * 0.475)
    die.rotation_euler = (0.553574, 0.0, 0.4)         # rests on a face
    return die


def pencil(K, base, dirv, length, r=0.0036, paint="pencil"):
    dirv = dirv.normalized()
    K(paint).cyl(base + dirv * 0.020, base + dirv * (length - 0.018), r, seg=6, smooth=False)
    K("pencilwood").cyl(base + dirv * (length - 0.018), base + dirv * (length - 0.004), r, r * 0.3, seg=6, smooth=False)
    K("graphite").cyl(base + dirv * (length - 0.004), base + dirv * length, r * 0.3, 0.0001, seg=6)
    K("chrome").cyl(base + dirv * 0.010, base + dirv * 0.020, r * 1.04, seg=10)
    K("rubber").cyl(base, base + dirv * 0.010, r * 0.98, seg=10)


def build_chair(K):
    cx, cy = S.CHAIR["c"]
    R = rz(S.CHAIR["yaw"])
    o = Vector((cx, cy, S.FLOOR))

    def P(x, y, z):
        return o + R @ Vector((x, y, z))

    fab = K("fabric", 0.02)
    fab.box(P(0, 0, 0.47), (0.46, 0.44, 0.07), rot=R)
    Rb = R @ Euler((math.radians(-8), 0, 0)).to_matrix()
    fab.box(P(0, 0.21, 0.80), (0.42, 0.06, 0.48), rot=Rb)
    ch = K("chrome")
    ch.cyl(P(0, 0, 0.08), P(0, 0, 0.44), 0.025, seg=12)
    ch.cyl(P(0, 0.19, 0.44), P(0, 0.22, 0.60), 0.012, seg=8)
    for i in range(5):
        a = 2 * math.pi * i / 5
        ch.cyl(P(0, 0, 0.09), P(0.30 * math.cos(a), 0.30 * math.sin(a), 0.05), 0.016, 0.012, seg=8)
        K("black").cyl(P(0.30 * math.cos(a) - 0.012, 0.30 * math.sin(a), 0.025), P(0.30 * math.cos(a) + 0.012, 0.30 * math.sin(a), 0.025), 0.025, seg=12)


def build_fairy_lights(K, coll, M):
    """A string of warm bulbs along the back wall and down the left one; they are the bokeh behind the action."""
    pts = []
    anchors = [(-0.84, -1.6, 1.30), (-0.84, -0.20, 1.34), (-0.84, 0.385, 1.28), (-0.30, 0.385, 1.36), (0.35, 0.385, 1.30), (1.05, 0.385, 1.38), (1.75, 0.385, 1.31), (2.5, 0.385, 1.40)]
    for (a, b) in zip(anchors[:-1], anchors[1:]):
        a, b = Vector(a), Vector(b)
        n = max(6, int((b - a).length / 0.035))
        for i in range(n):
            u = i / n
            p = a.lerp(b, u)
            p.z -= 0.07 * math.sin(math.pi * u) * min(1.0, (b - a).length)
            pts.append(p)
    # a second string draped low behind the desk, so low camera angles get warm bokeh too
    low = [(-0.845, -0.30, 0.34), (-0.845, 0.10, 0.20), (-0.845, 0.385, 0.27), (-0.45, 0.385, 0.17), (-0.05, 0.385, 0.29), (0.40, 0.385, 0.16), (0.85, 0.385, 0.30), (1.35, 0.385, 0.20), (1.9, 0.385, 0.33)]
    breaks = {len(pts)}
    for (a, b) in zip(low[:-1], low[1:]):
        a, b = Vector(a), Vector(b)
        n = max(6, int((b - a).length / 0.03))
        for i in range(n):
            u = i / n
            p = a.lerp(b, u)
            p.z -= 0.05 * math.sin(math.pi * u)
            pts.append(p)
    wire = K("wire")
    for i, (a, b) in enumerate(zip(pts[:-1], pts[1:])):
        if i + 1 in breaks:
            continue
        wire.cyl(a, b, 0.0012, seg=4, caps=False)
    me = bpy.data.meshes.new("FairyBulbs")
    bm = bmesh.new()
    rs = np.random.RandomState(2)
    for i in range(2, len(pts) - 1, 3):
        p = pts[i] + Vector((0, 0, -0.012))
        if abs(p.x - S.WALL_LEFT) < 0.03:
            p.x += 0.012
        else:
            p.y -= 0.012
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.0065 * rs.uniform(0.9, 1.1), matrix=Matrix.Translation(p))
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M["fairy"])
    ob = bpy.data.objects.new("FairyBulbs", me)
    coll.objects.link(ob)
    return ob


# =====================================================================================================
# lights
# =====================================================================================================
def light(coll, name, kind, loc, energy, color, aim=None, **props):
    ld = bpy.data.lights.new(name, kind)
    ld.energy, ld.color = energy, color
    for k, v in props.items():
        if hasattr(ld, k):
            setattr(ld, k, v)
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    if aim is not None:
        d = Vector(aim) - Vector(loc)
        ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    coll.objects.link(ob)
    return ob


def build_lights(coll, lamp_head, lamp_aim):
    L = {}
    L["lamp"] = light(coll, "Lamp", "SPOT", lamp_head + lamp_aim * 0.02, 60.0, (1.0, 0.66, 0.36), aim=lamp_head + lamp_aim,
                      spot_size=math.radians(112), spot_blend=0.55, shadow_soft_size=0.022)
    # the display lights the keyboard and whoever stands in front of it
    o, right, up, normal = S.lid_axes()
    c = S.screen_point(0.5, 0.5, lift=0.004)
    L["screen"] = light(coll, "ScreenGlow", "AREA", c, 0.55, (1.0, 0.86, 0.66), aim=c + normal, shape="RECTANGLE",
                        size=S.LAPTOP["screen_w"], size_y=S.LAPTOP["screen_h"])
    # moonlight through the window: a hard shaft across the floor and a cool rim on the desk
    W = S.WINDOW
    wc = Vector((S.WALL_LEFT - 1.3, (W["y0"] + W["y1"]) / 2 - 0.5, 1.9))
    L["moon"] = light(coll, "Moon", "AREA", wc, 520.0, (0.50, 0.66, 1.0), aim=(0.9, -0.55, -0.4), shape="DISK", size=0.5)
    # a faint cool fill so the room reads, and a warm wash on the wall from the fairy lights
    L["fill"] = light(coll, "Fill", "AREA", (1.4, -1.8, 1.6), 26.0, (0.42, 0.55, 0.95), aim=(0.2, -0.3, 0.0), shape="DISK", size=2.2)
    L["wash"] = light(coll, "Wash", "AREA", (0.2, 0.20, 1.30), 2.2, (1.0, 0.55, 0.22), aim=(0.2, 0.42, 0.9), shape="RECTANGLE", size=2.4, size_y=0.25)
    # a cool kicker from behind the action so the voxels get a rim against the dark room
    L["rim"] = light(coll, "Rim", "AREA", (-0.75, 0.28, 0.42), 3.2, (0.45, 0.62, 1.0), aim=(-0.1, -0.2, 0.03), shape="DISK", size=0.25)
    # light bounced back from the room side, so faces turned to the camera are not black
    L["front"] = light(coll, "Front", "AREA", (0.25, -1.05, 0.55), 5.0, (1.0, 0.80, 0.62), aim=(0.0, -0.15, 0.03), shape="DISK", size=0.9)
    return L


def build_world():
    w = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.010, 0.016, 0.034, 1.0)
    bg.inputs[1].default_value = 1.0


def build(coll, M):
    K = Kit(coll, M)
    build_shell(K)
    build_desk(K)
    build_shelf(K, M, coll)
    screen = build_laptop(K, coll, M)
    bulb, head, aim = build_lamp(K, coll)
    bulb.data.materials.append(M["bulb"])
    die = build_props(K, coll, M)
    build_chair(K)
    fairy = build_fairy_lights(K, coll, M)
    sky = build_sky(coll, M)
    objs = K.finish()
    lights = build_lights(coll, head, aim)
    build_world()
    return {"screen": screen, "die": die, "lights": lights, "bulb": bulb, "fairy": fairy, "sky": sky, "objs": objs}
