"""Writes the whole choreography into the Blender scene: rig keys for the cast, point caches for the swarms,
the camera, the lights, the die, the screen's video, and a camera track for the code film's lettering.

Called by build_scene.main(); frame f shows film time (f - 1) / 24.
"""
import json
import math
import os

import bpy
import numpy as np

import choreo as C
import export_tracks
from export_tracks import cam_matrix
import rig as RG
import stage as S
import swarms as SW
import voxmesh
from vox import VOX

HERE = os.path.dirname(os.path.abspath(__file__))
FILM = os.path.dirname(HERE)
PREP = os.path.join(FILM, "prep")
CACHE = os.path.join(PREP, "cache")
SCREEN_MOVIE = os.path.join(PREP, "screen.mp4")
FPS = C.FPS


def frames_between(t0, t1):
    """Frames whose time lies in [t0, t1)."""
    a = int(math.ceil(t0 * FPS - 1e-6)) + 1
    b = int(math.ceil(t1 * FPS - 1e-6))
    return list(range(max(1, a), min(C.F_END, b) + 1))


def set_prop_keys(ob, name, frames, values):
    voxmesh.set_keys(ob, f'["{name}"]', frames, values)


def init_glow(ob, tint=(1.0, 1.0, 1.0)):
    ob["glow"] = 0.0
    ob["tintmix"] = 0.0
    ob["tint"] = [float(c) for c in tint]


def bake_cast(cast, frames, times):
    for name, c in cast.items():
        poses = [C.cast_pose(name, t) for t in times]
        voxmesh.bake(c["rig"], c["arr"], frames, poses)
        init_glow(c["ob"])
        set_prop_keys(c["ob"], "glow", frames, [C.glow(name, t) if p is not None else 0.0 for t, p in zip(times, poses)])
        on = [i for i, p in enumerate(poses) if p is not None]
        if on:
            voxmesh.show_between(c["ob"], frames[on[0]], frames[on[-1]])


def unlit_material():
    """Light only, no surface: the bead flies within a centimetre of the screen and of the lamps that stand in
    for its glow, and any lit surface there burns out to white. Colour and strength come from the object's
    `tint` and `glow`, like the voxel material."""
    m = bpy.data.materials.new("VoxelUnlit")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    tint = nt.nodes.new("ShaderNodeAttribute")
    tint.attribute_type, tint.attribute_name = "OBJECT", "tint"
    glow = nt.nodes.new("ShaderNodeAttribute")
    glow.attribute_type, glow.attribute_name = "OBJECT", "glow"
    nt.links.new(tint.outputs["Color"], em.inputs["Color"])
    nt.links.new(glow.outputs["Fac"], em.inputs["Strength"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return m


def bake_swarms(coll, mat):
    os.makedirs(CACHE, exist_ok=True)
    out = []
    unlit = None
    for sw in SW.all_swarms():
        segs = getattr(sw, "segments", None) or [(sw.t0, sw.t1)]
        for si, (t0, t1) in enumerate(segs):
            fr = frames_between(t0, t1)
            if not fr:
                continue
            N = sw.n
            cen = np.empty((len(fr), N, 3), np.float32)
            frm = np.empty((len(fr), N, 3, 3), np.float32)
            siz = np.empty((len(fr), N), np.float32)
            for i, f in enumerate(fr):
                cen[i], frm[i], siz[i] = sw.sample(C.frame_time(f))
            name = sw.name if len(segs) == 1 else f"{sw.name}_{si}"
            # a segment stays on screen, holding its last frame, until the next one takes over
            last = frames_between(t0, segs[si + 1][0])[-1] if si + 1 < len(segs) else fr[-1]
            m = mat
            if getattr(sw, "unlit", False):
                unlit = unlit or unlit_material()
                m = unlit
            ob = voxmesh.build_swarm(name, sw.col, sw.emit, coll, m, os.path.join(CACHE, name + ".pc2"), fr[0], cen, frm, siz, f_last=last)
            init_glow(ob)
            fg = list(range(fr[0], last + 1))
            g = [sw.glow(C.frame_time(f)) for f in fg]
            set_prop_keys(ob, "glow", fg, [x[0] for x in g])
            set_prop_keys(ob, "tintmix", fg, [x[2] for x in g])
            ob["tint"] = [float(c) for c in g[0][1]]
            if any(not np.allclose(x[1], g[0][1]) for x in g):
                set_prop_keys(ob, "tint", fg, np.array([x[1] for x in g]))
            out.append(ob)
            print(f"swarm {name}: {N} cubes, frames {fr[0]}..{fr[-1]} (shown to {last})")
    return out


def bake_camera(coll, frames, times):
    cd = bpy.data.cameras.new("FilmCam")
    cd.sensor_width = 36
    cd.clip_start, cd.clip_end = 0.008, 40
    cd.dof.use_dof = True
    ob = bpy.data.objects.new("FilmCam", cd)
    ob.rotation_mode = "QUATERNION"
    coll.objects.link(ob)
    bpy.context.scene.camera = ob
    loc, quat, lens, fstop, focus, track = [], [], [], [], [], []
    last = None
    for t in times:
        c = C.camera(t)
        Rm = cam_matrix(c)
        q = RG.quat(Rm)
        if last is not None and float(np.dot(last, q)) < 0:
            q = -q
        last = q
        fp = c["focus"] if c.get("focus") is not None else c["look"]
        loc.append(c["pos"])
        quat.append(q)
        lens.append(c["lens"])
        fstop.append(c["fstop"])
        focus.append(max(0.03, float(np.linalg.norm(np.asarray(fp) - c["pos"]))))
        track.append({"p": [round(float(x), 5) for x in c["pos"]], "r": [round(float(x), 6) for x in Rm.T.ravel()], "lens": round(float(c["lens"]), 3)})
    voxmesh.set_keys(ob, "location", frames, np.array(loc))
    voxmesh.set_keys(ob, "rotation_quaternion", frames, np.array(quat))
    voxmesh.set_keys(cd, "lens", frames, lens)
    voxmesh.set_keys(cd, "dof.aperture_fstop", frames, fstop)
    voxmesh.set_keys(cd, "dof.focus_distance", frames, focus)
    return ob, track


def bake_lights(coll, R, M, cast, frames, times):
    Ls = [C.lights(t) for t in times]
    L = R["lights"]
    for key in ("lamp", "rim", "fill", "front", "moon"):
        voxmesh.set_keys(L[key].data, "energy", frames, [x[key] for x in Ls])
    voxmesh.set_keys(L["screen"].data, "energy", frames, [x["screen"] for x in Ls])
    voxmesh.set_keys(L["screen"].data, "color", frames, np.array([x["screen_color"] for x in Ls]))
    # the bulb dims with the lamp
    for node in M["bulb"].node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            voxmesh.set_keys(M["bulb"].node_tree, f'nodes["{node.name}"].inputs["Emission Strength"].default_value', frames,
                             [38.0 * x["lamp"] / 60.0 for x in Ls])
    lan = bpy.data.objects.get("LanternLight")
    if lan:
        voxmesh.set_keys(lan.data, "energy", frames, [x["lantern"] for x in Ls])
    # the bead carries its own light home
    ld = bpy.data.lights.new("BeadLight", "POINT")
    ld.color, ld.shadow_soft_size, ld.energy = (0.25, 0.8, 1.0), 0.004, 0.0
    bl = bpy.data.objects.new("BeadLight", ld)
    coll.objects.link(bl)
    t_a = C.DREAM["wren"]["go"]
    pos = [C.bead_pos(min(max(t, t_a), C.T_BEAD)) + np.array([0.0, 0.0, 0.0]) for t in times]
    voxmesh.set_keys(bl, "location", frames, np.array(pos))
    voxmesh.set_keys(ld, "energy", frames, [C.bead_light(t) for t in times])
    bead = next((o for o in coll.objects if o.name.split(".")[0].endswith("bead")), None)
    if bead is not None:
        bead.visible_shadow = False          # the lamp sits inside it


def bake_die(R, frames, times):
    d = [C.die(t) for t in times]
    voxmesh.set_keys(R["die"], "location", frames, np.array([x[0] for x in d]))
    voxmesh.set_keys(R["die"], "rotation_euler", frames, np.array([x[1] for x in d]))


def screen_movie(M):
    """The display plays the code-made screen video (screen/make_screen.py)."""
    if not os.path.exists(SCREEN_MOVIE):
        print("no screen movie yet:", SCREEN_MOVIE)
        return False
    for node in M["screen"].node_tree.nodes:
        if node.type == "TEX_IMAGE":
            img = bpy.data.images.load(SCREEN_MOVIE, check_existing=True)
            img.source = "MOVIE"
            node.image = img
            node.image_user.frame_duration = C.F_END
            node.image_user.frame_start = 1
            node.image_user.frame_offset = 0
            node.image_user.use_auto_refresh = True
            node.image_user.use_cyclic = False
    return True


def bake(coll, M, R, cast):
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, C.F_END
    sc.render.fps = FPS
    frames = list(range(1, C.F_END + 1))
    times = [C.frame_time(f) for f in frames]
    bake_cast(cast, frames, times)
    bake_swarms(coll, M["voxel"])
    cam, track = bake_camera(coll, frames, times)
    bake_lights(coll, R, M, cast, frames, times)
    bake_die(R, frames, times)
    screen_movie(M)
    export_tracks.main()
    print("baked", len(frames), "frames")
    return cam
