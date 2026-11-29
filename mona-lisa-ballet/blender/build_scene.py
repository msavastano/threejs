"""Rebuild the whole film scene from nothing: room, marionette, rig, cloth, strings, lights, cameras
and every keyframe.

  blender -b --factory-startup --python build_scene.py -- <out.blend> [--engine eevee|cycles] [--no-bake]

or, live:  exec(compile(open(path).read(), path, "exec"), {"__name__": "__main__", "__file__": path})

Frame f shows film time (f - 1) / 24. Everything is seeded; two builds give the same scene.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import importlib

import choreo
import cloth
import kin
import mk
import puppet
import room

for m in (kin, choreo, cloth, mk, puppet, room):
    importlib.reload(m)

FPS = choreo.FPS
F_END = int(round(choreo.DURATION * FPS))
PREP = os.path.join(HERE, "..", "prep")
ASSETS = os.path.join(HERE, "..", "assets")
T, BAR = choreo.T, choreo.BAR


def fr(t):
    return 1 + int(round(t * FPS))


# =====================================================================================================
# the puppet's paint, skirt, strings and control cross
# =====================================================================================================
def m_puppet():
    N = mk.Nodes("ML puppet paint")
    a = N.n("Attribute", attribute_name="Col")
    img = bpy.data.images.load(os.path.join(ASSETS, "face.png"), check_existing=True)
    uv = N.n("UVMap", uv_map="face").outputs[0]
    tex = N.n("TexImage", {"Vector": uv}, image=img, extension="CLIP")
    fac = N.math("MULTIPLY", tex.outputs["Alpha"], a.outputs["Alpha"])
    col = N.mix(fac, a.outputs["Color"], tex.outputs["Color"])
    N.bsdf(**{"Base Color": col, "Roughness": 0.46, "Coat Weight": 0.25, "Coat Roughness": 0.25})
    return N.mat


def m_skirt():
    N = mk.Nodes("ML skirt")
    uv = N.n("TexCoord").outputs["UV"]
    sx = N.n("SeparateXYZ", {0: uv}).outputs
    pl = N.math("SINE", N.math("MULTIPLY", sx[0], 2 * math.pi * cloth.NC / 2))
    base = N.mix(N.math("MULTIPLY_ADD", pl, 0.5, 0.5), (0.020, 0.058, 0.040), (0.045, 0.115, 0.075))
    hem = N.ramp(sx[1], [(0.925, (0, 0, 0)), (0.935, (1, 1, 1)), (0.975, (1, 1, 1)), (0.985, (0, 0, 0))])
    col = N.mix(hem, base, (0.50, 0.34, 0.10))
    n, _ = N.noise(N.mapping(uv, scale=(300, 60, 1)), 1.0, 2.0)
    N.bsdf(**{"Base Color": col, "Roughness": 0.85, "Sheen Weight": 0.6, "Sheen Roughness": 0.4, "Normal": N.bump(n, 0.15, 0.002)})
    return N.mat


def build_skirt(coll, f0, f1, cache):
    seq = cloth.with_pleats(cloth.simulate(f0, f1))
    cloth.write_pc2(cache, seq, start=f0)
    me = bpy.data.meshes.new("Skirt")
    me.from_pydata([tuple(p) for p in seq[0].reshape(-1, 3)], [], cloth.skirt_faces())
    uvl = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        r, c = divmod(poly.vertices[0], cloth.NC)
        quad = [(c / cloth.NC, r / (cloth.NR - 1)), ((c + 1) / cloth.NC, r / (cloth.NR - 1)),
                ((c + 1) / cloth.NC, (r + 1) / (cloth.NR - 1)), (c / cloth.NC, (r + 1) / (cloth.NR - 1))]
        for li, uv in zip(poly.loop_indices, quad):
            uvl.data[li].uv = uv
        poly.use_smooth = True
    ob = bpy.data.objects.new("Skirt", me)
    coll.objects.link(ob)
    me.materials.append(m_skirt())
    mc = ob.modifiers.new("Cache", "MESH_CACHE")
    mc.cache_format = "PC2"
    mc.filepath = cache
    mc.frame_start = f0
    sub = ob.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = sub.render_levels = 2
    sol = ob.modifiers.new("Solidify", "SOLIDIFY")
    sol.thickness = 0.004
    return ob


def build_strings(coll, M, f0, f1, cache):
    seq = cloth.strings(f0, f1)
    cloth.write_pc2(cache, seq, start=f0)
    me = bpy.data.meshes.new("Strings")
    me.from_pydata([tuple(p) for p in seq[0]], [], cloth.string_faces())
    ob = bpy.data.objects.new("Strings", me)
    coll.objects.link(ob)
    me.materials.append(M["string"])
    mc = ob.modifiers.new("Cache", "MESH_CACHE")
    mc.cache_format = "PC2"
    mc.filepath = cache
    mc.frame_start = f0
    ob.visible_shadow = False
    return ob


def build_control(coll, M, f0, f1, bake=True):
    c = mk.Mesh("Control cross", 3)
    c.box((0, 0.0, 0), (0.035, 0.56, 0.02))                 # spine
    c.box((0, 0.0, 0.012), (0.22, 0.03, 0.016))             # head bar
    c.box((0, -0.22, 0.012), (0.72, 0.03, 0.016))           # hand bar
    c.box((0, -0.10, -0.03), (0.46, 0.026, 0.016))          # knee bar
    c.cyl((0, 0.05, 0.02), (0, 0.05, 0.06), 0.008, seg=8)   # the hook it hangs by
    ob = c.make(coll, M["furn"], bevel=0.003)
    ob.rotation_mode = "QUATERNION"
    last = None
    for f in (range(f0, f1 + 1) if bake else [f0]):
        m = cloth.control_matrix((f - 1) / FPS)
        ob.location = Vector(m[:3, 3])
        q = puppet.mat(m[:3, :3]).to_quaternion()
        if last is not None and last.dot(q) < 0:
            q.negate()
        last = q.copy()
        ob.rotation_quaternion = q
        if bake:
            ob.keyframe_insert("location", frame=f)
            ob.keyframe_insert("rotation_quaternion", frame=f)
    return ob


# =====================================================================================================
# light
# =====================================================================================================
SUN_EL, SUN_AZ = 27.0, 17.0        # elevation; azimuth swings the beam toward the camera side


def build_lights(coll, engine):
    sc = bpy.context.scene
    w = bpy.data.worlds.get("ML world") or bpy.data.worlds.new("ML world")
    sc.world = w
    w.use_nodes = True
    bg = [n for n in w.node_tree.nodes if n.type == "BACKGROUND"][0]
    bg.inputs[0].default_value = (0.55, 0.42, 0.28, 1)
    bg.inputs[1].default_value = 0.035
    def light(name, kind, loc, rot=(0, 0, 0), energy=10, color=(1, 1, 1), **kw):
        d = bpy.data.lights.new(name, kind)
        d.energy, d.color = energy, color
        for k, v in kw.items():
            setattr(d, k, v)
        ob = bpy.data.objects.new(name, d)
        ob.location, ob.rotation_euler = loc, rot
        coll.objects.link(ob)
        return ob
    # the sun travels from the window (+x) into the room: toward -x, down, and a little toward -y
    el, az = math.radians(SUN_EL), math.radians(SUN_AZ)
    d = Vector((-math.cos(el) * math.cos(az), -math.cos(el) * math.sin(az), -math.sin(el)))
    sun = light("Sun", "SUN", (5, 2, 4), energy=7.5, color=(1.0, 0.83, 0.62), angle=math.radians(1.6))
    sun.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    win = room.WIN
    sky = light("Window sky", "AREA", (room.X1 - 0.05, (win["y0"] + win["y1"]) / 2, (win["z0"] + win["z1"]) / 2), (0, math.radians(-90), 0),
                energy=260, color=(0.80, 0.88, 1.0), shape="RECTANGLE", size=win["y1"] - win["y0"], size_y=win["z1"] - win["z0"])
    bounce = light("Floor bounce", "AREA", (0.6, -0.2, 0.05), (math.radians(180), 0, 0), energy=95, color=(1.0, 0.72, 0.45), shape="DISK", size=2.6)
    fill = light("Room fill", "AREA", (-1.8, -2.6, 2.3), (math.radians(58), 0, math.radians(-35)), energy=120, color=(1.0, 0.80, 0.60), shape="DISK", size=3.0)
    fire = light("Stove glow", "POINT", (-1.45, 2.10, 0.50), energy=26, color=(1.0, 0.42, 0.12), shadow_soft_size=0.08)
    for f in range(1, F_END + 1, 2):                      # the fire breathes (seeded)
        t = (f - 1) / FPS
        fire.data.energy = 26 * (1.0 + 0.22 * math.sin(t * 7.3) + 0.16 * math.sin(t * 12.7 + 1.3) + 0.10 * math.sin(t * 23.1 + 0.4))
        fire.data.keyframe_insert("energy", frame=f)
    for ob in (sky, bounce, fill):
        ob.data.use_shadow = ob.name != "Floor bounce"
    if engine != "CYCLES":
        # haze, so the sun through the window draws shafts
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, (room.Y0 + room.Y1) / 2, room.H / 2))
        vol = bpy.context.active_object
        vol.name = "Haze"
        vol.scale = (room.X1 - room.X0 - 0.1, room.Y1 - room.Y0 - 0.1, room.H - 0.05)
        for c in list(vol.users_collection):
            c.objects.unlink(vol)
        coll.objects.link(vol)
        N = mk.Nodes("ML haze")
        v = N.n("VolumePrincipled", {"Color": (0.9, 0.85, 0.75, 1), "Density": 0.045, "Anisotropy": 0.45})
        N.link(v.outputs[0], N.out.inputs["Volume"])
        vol.data.materials.append(N.mat)
        vol.display_type = "WIRE"
        vol.visible_shadow = False
        for ob, f_ in ((sky, 0.35), (bounce, 0.0), (fill, 0.08), (fire, 0.6)):
            if hasattr(ob.data, "volume_factor"):
                ob.data.volume_factor = f_
    return dict(sun=sun, sky=sky, bounce=bounce, fill=fill, fire=fire)


def build_dust(coll, M):
    """Motes drifting in the room; they only read where the sunbeam lights them."""
    r = mk.rng(99)
    obs = []
    for g in range(3):
        m = mk.Mesh("Dust %d" % g, 100 + g)
        for i in range(70):
            p = Vector((r.uniform(-1.6, 2.9), r.uniform(-1.6, 1.8), r.uniform(0.25, 2.2)))
            s = 0.0009 + 0.0011 * r.rand()
            m.lathe(p, [(0.0, -s), (s, 0.0), (0.0, s)], 4)
        ob = m.make(coll, M["dust"])
        ob.visible_shadow = False
        for f in (1, F_END):
            u = (f - 1) / max(1, F_END - 1)
            ob.location = Vector((0.25 * math.sin(g * 2.1), 0.2 * math.cos(g * 1.7), -0.10 - 0.05 * g)) * u * (1 if g % 2 else -1) + Vector((0, 0, 0.12 * u))
            ob.keyframe_insert("location", frame=f)
        obs.append(ob)
    return obs


# =====================================================================================================
# cameras: one per shot, cut by timeline markers
# =====================================================================================================
def stage(fx, ex, z):
    """A point given as metres downstage (toward the main camera) and stage-left of the stage centre."""
    a = math.radians(choreo.STAGE_YAW)
    f = Vector((math.sin(a), -math.cos(a), 0))
    e = Vector((math.cos(a), math.sin(a), 0))
    return Vector((choreo.STAGE_O[0], choreo.STAGE_O[1], 0)) + f * fx + e * ex + Vector((0, 0, z))


def body(t, z=None, smooth=0.6):
    """Where she is (smoothed), for cameras that follow her."""
    acc = Vector((0, 0, 0))
    n = 0
    for k in range(-4, 5):
        M = kin.solve(choreo.raw(min(max(t + k * smooth / 4, 0), choreo.DURATION)))
        acc += Vector(M["chest"][:3, 3])
        n += 1
    p = acc / n
    if z is not None:
        p.z = z
    return p


def shots():
    """(name, t0, t1, lens, fstop, [(t, camera position)], [(t, look-at point)])"""
    F = room.FRAME
    S = []
    S.append(("A wide", 0.0, T(2), 21, 5.6,
              [(0.0, Vector((-2.95, -2.95, 1.62))), (T(2), Vector((-2.45, -2.65, 1.52)))],
              [(0.0, Vector((0.75, 0.55, 1.12))), (T(2), Vector((0.55, 0.45, 1.10)))]))
    def rel(t, down, left, z):
        """A camera position relative to where she is at time t: metres downstage and stage-left of her."""
        return body(t, 0.0) + stage(down, left, 0.0) - stage(0, 0, 0) + Vector((0, 0, z))
    S.append(("B wakes", T(2), T(8), 35, 2.8,
              [(T(2), stage(3.7, -0.55, 1.15)), (T(8), stage(3.1, -0.2, 1.08))],
              [(T(2), body(T(3), 0.98)), (T(8), body(T(7), 0.92))]))
    S.append(("C barre", T(8), T(12), 28, 2.8,
              [(T(8), stage(2.75, 1.2, 0.90)), (T(12), stage(2.85, 0.7, 0.95))],
              [(T(8), body(T(9), 0.95)), (T(12), body(T(11), 1.05))]))
    S.append(("D arabesque", T(12), T(16), 32, 2.8,
              [(T(12), stage(0.5, 3.25, 1.0)), (T(16), stage(1.7, 2.85, 0.95))],
              [(T(12), body(T(13), 1.0)), (T(16), body(T(15), 1.0))]))
    S.append(("E pirouette", T(16), T(18), 35, 2.8,
              [(T(16), stage(3.55, 0.2, 0.75)), (T(18), stage(3.1, -0.05, 0.82))],
              [(T(16), body(T(16.5), 0.95)), (T(18), body(T(17.5), 0.95))]))
    S.append(("F waltz and leap", T(18), T(24), 28, 4.0,
              [(T(18), Vector((0.95, -2.95, 1.30))), (T(20.5), Vector((0.75, -2.9, 1.28))), (T(24), Vector((-0.75, -2.55, 1.22)))],
              [(t_, body(t_, 0.98)) for t_ in np.arange(T(18), T(24) + 0.01, 0.5)]))
    S.append(("G clogs", T(24), T(26), 28, 2.8,
              [(T(24), Vector((-1.15, -1.25, 0.20))), (T(26), Vector((-0.75, -1.35, 0.24)))],
              [(t_, body(t_, 0.74)) for t_ in np.arange(T(24), T(26) + 0.01, 0.5)]))
    S.append(("G2 ta-da", T(26), T(28), 45, 2.8,
              [(T(26), Vector((-0.55, -1.75, 1.22))), (T(28), Vector((-0.45, -1.45, 1.25)))],
              [(T(26), body(T(27), 1.18)), (T(28), body(T(27.5), 1.20))]))
    S.append(("H walk", T(28), T(32), 30, 4.0,
              [(T(28), Vector((-1.35, -2.35, 1.50))), (T(32), Vector((-0.75, -2.15, 1.45)))],
              [(t_, body(t_, 1.05)) for t_ in np.arange(T(28), T(32) + 0.01, 0.5)]))
    S.append(("I portrait", T(32), choreo.DURATION, None, 4.0,
              [(T(32), Vector((0.35, -2.85, 1.48))), (T(36.5), Vector((F["x"], -3.0, F["z"]))), (choreo.DURATION, Vector((F["x"], -3.0, F["z"])))],
              [(T(32), Vector((F["x"], choreo.FRAME_SPOT[1], 1.22))), (T(36.5), Vector((F["x"], room.Y1, F["z"]))), (choreo.DURATION, Vector((F["x"], room.Y1, F["z"])))]))
    return S


def build_cameras(coll, focus):
    sc = bpy.context.scene
    for m in list(sc.timeline_markers):
        sc.timeline_markers.remove(m)
    cams = {}
    for name, t0, t1, lens, fstop, pos, look in shots():
        cd = bpy.data.cameras.new("Cam " + name)
        cd.sensor_width = 36
        cd.lens = lens or 60
        cd.clip_start, cd.clip_end = 0.05, 60
        cd.dof.use_dof = True
        cd.dof.focus_object = focus
        cd.dof.aperture_fstop = fstop
        cam = bpy.data.objects.new("Cam " + name, cd)
        tgt = bpy.data.objects.new("Aim " + name, None)
        tgt.empty_display_size = 0.1
        coll.objects.link(cam)
        coll.objects.link(tgt)
        con = cam.constraints.new("TRACK_TO")
        con.target, con.track_axis, con.up_axis = tgt, "TRACK_NEGATIVE_Z", "UP_Y"
        for ob, keys in ((cam, pos), (tgt, look)):
            for t, p in keys:
                ob.location = p
                ob.keyframe_insert("location", frame=fr(t))
        if lens is None:                               # the last shot zooms as it slides onto the frame's axis
            for t, l in ((T(32), 52), (T(36.5), 88), (choreo.DURATION, 92)):
                cd.lens = l
                cd.keyframe_insert("lens", frame=fr(t))
        mk_ = sc.timeline_markers.new(name, frame=fr(t0))
        mk_.camera = cam
        cams[name] = cam
    sc.camera = cams["A wide"]
    return cams


def build_focus(coll, bake=True):
    e = bpy.data.objects.new("Focus", None)
    coll.objects.link(e)
    for f in (range(1, F_END + 1, 3) if bake else [1]):
        M = kin.solve(choreo.raw((f - 1) / FPS))
        e.location = Vector(M["chest"][:3, 3]) + Vector((0, 0, 0.2))
        if bake:
            e.keyframe_insert("location", frame=f)
    return e


# =====================================================================================================
def render_settings(engine):
    sc = bpy.context.scene
    r = sc.render
    r.fps = FPS
    sc.frame_start, sc.frame_end = 1, F_END
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
    if engine == "CYCLES":
        r.engine = "CYCLES"
        sc.cycles.samples = 24
        sc.cycles.use_denoising = True
    else:
        for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                r.engine = name
                break
            except TypeError:
                continue
        e = sc.eevee
        for k, v in (("taa_render_samples", 24), ("use_raytracing", True), ("use_shadows", True), ("use_volumetric_shadows", True),
                     ("volumetric_tile_size", "4"), ("volumetric_samples", 96), ("volumetric_end", 14.0), ("use_gtao", True),
                     ("shadow_ray_count", 2), ("shadow_step_count", 6), ("use_fast_gi", True)):
            if hasattr(e, k):
                try:
                    setattr(e, k, v)
                except (TypeError, ValueError):
                    pass
        r.use_motion_blur = True
        if hasattr(r, "motion_blur_shutter"):
            r.motion_blur_shutter = 0.25
    vs = sc.view_settings
    for vt in ("AgX", "Filmic"):
        try:
            vs.view_transform = vt
            break
        except TypeError:
            continue
    for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            vs.look = look
            break
        except TypeError:
            continue
    vs.exposure = 0.55
    r.image_settings.file_format = "PNG"


def main(out=None, engine="EEVEE", bake=True):
    sc = bpy.context.scene
    coll = mk.collection("GEN_film")
    for block in (bpy.data.meshes, bpy.data.armatures, bpy.data.cameras, bpy.data.lights, bpy.data.actions):
        for d in list(block):
            if d.users == 0:
                block.remove(d)
    render_settings(engine)
    M = room.materials()
    room.build(coll, M)
    rig = puppet.build_armature(coll)
    mona = puppet.build_mesh(coll, rig, m_puppet())
    os.makedirs(PREP, exist_ok=True)
    f1 = F_END if bake else 1
    skirt = build_skirt(coll, 1, f1, os.path.abspath(os.path.join(PREP, "skirt.pc2")))
    strings = build_strings(coll, M, 1, f1, os.path.abspath(os.path.join(PREP, "strings.pc2")))
    build_control(coll, M, 1, f1, bake)
    if bake:
        puppet.bake(rig, 1, F_END)
    else:
        puppet.pose_now(rig, 0.0)
    build_lights(coll, engine)
    build_dust(coll, M)
    focus = build_focus(coll, bake)
    build_cameras(coll, focus)
    sc.frame_set(1)
    if out:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out))
        print("saved", out)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = argv[0] if argv and not argv[0].startswith("--") else None
    eng = "CYCLES" if "--engine" in argv and argv[argv.index("--engine") + 1].lower() == "cycles" else "EEVEE"
    if "--factory" in argv or bpy.app.background:
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
    main(out, eng, "--no-bake" not in argv)


def check_sightlines():
    """Does the post (or a wall) come between any shot's camera and the dancer? Prints the bad stretches."""
    import room as R
    post = Vector((-2.40, -1.25, 0))
    bad = []
    for name, t0, t1, lens, fstop, pos, look in shots():
        for t in np.arange(t0, t1, 0.25):
            def at(keys):
                ts = [k[0] for k in keys]
                i = int(np.clip(np.searchsorted(ts, t) - 1, 0, len(keys) - 2))
                u = np.clip((t - ts[i]) / (ts[i + 1] - ts[i]), 0, 1)
                return keys[i][1].lerp(keys[i + 1][1], u)
            c, b = at(pos), body(t)
            d = (b - c).xy
            u = np.clip((post.xy - c.xy).dot(d) / d.length_squared, 0, 1)
            if ((c.xy + d * u) - post.xy).length < 0.22:
                bad.append((name, round(float(t), 2), "post"))
            if not (R.X0 + 0.15 < c.x < R.X1 - 0.15 and R.Y0 + 0.15 < c.y < R.Y1 - 0.15):
                bad.append((name, round(float(t), 2), "camera outside the room"))
    print("SIGHTLINES", bad if bad else "clear")
    return bad
