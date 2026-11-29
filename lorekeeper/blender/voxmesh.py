"""Turns the voxel models (vox.py) into Blender objects: one mesh of small cubes per character, rigidly
weighted to a real armature, plus `swarm` meshes whose cubes fly on their own from a point cache.
"""
import struct

import bpy
import numpy as np

import rig as RG
from vox import VOX

GAP = 0.0           # cubes fill their cells (real gaps let light and the background leak through); the grid lines are drawn by the material
_C = np.array([[x, y, z] for x in (-0.5, 0.5) for y in (-0.5, 0.5) for z in (-0.5, 0.5)])
_F = np.array([[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]])


def cube_verts(centres, frames=None, size=None):
    """(N, 8, 3) corner positions for cubes at `centres` (metres), with optional per-cube 3x3 frames and edge sizes."""
    n = len(centres)
    size = np.full(n, VOX * (1 - GAP)) if size is None else np.asarray(size)
    c = _C[None, :, :] * size[:, None, None]
    if frames is not None:
        c = np.einsum("nij,nkj->nki", frames, c)
    return centres[:, None, :] + c


def mesh_from_cubes(name, centres, col, emit, coll, mat, frames=None, size=None):
    n = len(centres)
    v = cube_verts(np.asarray(centres, np.float64), frames, size).reshape(-1, 3)
    faces = (_F[None, :, :] + (np.arange(n) * 8)[:, None, None]).reshape(-1, 4)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.astype(np.float32).ravel())
    me.loops.add(len(faces) * 4)
    me.loops.foreach_set("vertex_index", faces.ravel().astype(np.int32))
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.arange(0, len(faces) * 4, 4, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(faces), 4, np.int32))
    me.update()
    me.validate()
    me.polygons.foreach_set("use_smooth", np.zeros(len(faces), bool))       # flat faces: these are cubes
    uv = me.uv_layers.new(name="UVMap")                                      # every face spans 0..1, for the grid lines
    uv.data.foreach_set("uv", np.tile(np.array([0, 0, 1, 0, 1, 1, 0, 1], np.float32), len(faces)))
    ca = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    rgba = np.concatenate([np.repeat(col, 8, 0), np.ones((n * 8, 1))], 1)
    ca.data.foreach_set("color", rgba.astype(np.float32).ravel())
    ea = me.attributes.new("emit", "FLOAT", "POINT")
    ea.data.foreach_set("value", np.repeat(emit, 8).astype(np.float32))
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def build_armature(name, arr, coll):
    ad = bpy.data.armatures.new(name + "Rig")
    ob = bpy.data.objects.new(name + "Rig", ad)
    coll.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    made = {}
    for i, n in enumerate(arr["names"]):
        eb = ad.edit_bones.new(n)
        h = arr["pivot"][i] * VOX
        eb.head = h
        eb.tail = (h[0], h[1] + 2.5 * VOX, h[2])        # along +Y with no roll: the rest matrix is a pure translation
        eb.roll = 0.0
        if arr["parent"][i]:
            eb.parent = made[arr["parent"][i]]
        made[n] = eb
    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in ob.pose.bones:
        pb.rotation_mode = "QUATERNION"
    ad.display_type = "STICK"
    return ob


def build_character(name, arr, coll, mat):
    centres = arr["pos"] * VOX
    ob = mesh_from_cubes(name, centres, arr["col"], arr["emit"], coll, mat)
    rig = build_armature(name, arr, coll)
    for bi, bn in enumerate(arr["names"]):
        ids = np.nonzero(arr["bone"] == bi)[0]
        if len(ids):
            vg = ob.vertex_groups.new(name=bn)
            vg.add((ids[:, None] * 8 + np.arange(8)[None, :]).ravel().tolist(), 1.0, "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    ob.parent = rig
    return ob, rig


def pose_now(rig_ob, arr, pose):
    for n in arr["names"]:
        pb = rig_ob.pose.bones[n]
        if n == "root":
            pb.location = pose.get("loc", (0, 0, 0))
            pb.scale = pose.get("scale", (1, 1, 1))
            R = np.asarray(pose.get("rot", RG.I3))
        else:
            R = np.asarray(pose.get("bones", {}).get(n, RG.I3))
        pb.rotation_quaternion = RG.quat(R)


def _fcurve(ob, action, path, index):
    try:
        return action.fcurve_ensure_for_datablock(ob, path, index=index)
    except AttributeError:
        return action.fcurves.find(path, index=index) or action.fcurves.new(path, index=index)


def set_keys(ob, path, frames, values):
    """Key ob.<path> on every frame in bulk. values: (F,) or (F, channels)."""
    values = np.asarray(values, np.float64)
    if values.ndim == 1:
        values = values[:, None]
    if not ob.animation_data:
        ob.animation_data_create()
    if not ob.animation_data.action:
        ob.animation_data.action = bpy.data.actions.new(ob.name + "Action")
    act = ob.animation_data.action
    for ch in range(values.shape[1]):
        fc = _fcurve(ob, act, path, ch)
        fc.keyframe_points.clear()
        fc.keyframe_points.add(len(frames))
        co = np.empty((len(frames), 2), np.float32)
        co[:, 0], co[:, 1] = frames, values[:, ch]
        fc.keyframe_points.foreach_set("co", co.ravel())
        fc.keyframe_points.foreach_set("handle_left", (co - np.array([0.3, 0], np.float32)).ravel())
        fc.keyframe_points.foreach_set("handle_right", (co + np.array([0.3, 0], np.float32)).ravel())
        fc.keyframe_points.foreach_set("interpolation", np.full(len(frames), 1, np.int32))      # LINEAR: every frame is keyed
        fc.update()


def bake(rig_ob, arr, frames, poses):
    """poses: one pose dict per frame (None = hidden: the root shrinks to nothing)."""
    names = arr["names"]
    F = len(frames)
    loc = np.zeros((F, 3))
    scl = np.ones((F, 3))
    quats = {n: np.zeros((F, 4)) for n in names}
    last = {}
    for fi, pose in enumerate(poses):
        if pose is None:
            scl[fi] = 0.0001
            loc[fi] = loc[fi - 1] if fi else (0, 0, -5)
            for n in names:
                quats[n][fi] = last.get(n, np.array([1.0, 0, 0, 0]))
            continue
        loc[fi] = pose.get("loc", (0, 0, 0))
        scl[fi] = pose.get("scale", (1, 1, 1))
        for n in names:
            R = pose.get("rot", RG.I3) if n == "root" else pose.get("bones", {}).get(n, RG.I3)
            q = RG.quat(np.asarray(R))
            if n in last and float(last[n] @ q) < 0:
                q = -q
            last[n] = q
            quats[n][fi] = q
    set_keys(rig_ob, 'pose.bones["root"].location', frames, loc)
    set_keys(rig_ob, 'pose.bones["root"].scale', frames, scl)
    for n in names:
        set_keys(rig_ob, f'pose.bones["{n}"].rotation_quaternion', frames, quats[n])


# ---- swarms: cubes that fly on their own ----------------------------------------------------------------
def write_pc2(path, frames, start=1):
    frames = np.asarray(frames, np.float32).reshape(len(frames), -1, 3)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<12siiffi", b"POINTCACHE2\0", 1, frames.shape[1], float(start), 1.0, frames.shape[0]))
        fh.write(frames.tobytes())


def build_swarm(name, col, emit, coll, mat, cache_path, f0, centres, frames=None, sizes=None, f_last=None):
    """A mesh of N cubes animated by a point cache.
    centres (F, N, 3); frames (F, N, 3, 3) or None; sizes (F, N) edge lengths or None. Shown only on f0 .. f0+F-1."""
    F, N = centres.shape[:2]
    seq = np.empty((F, N * 8, 3), np.float32)
    for fi in range(F):
        seq[fi] = cube_verts(centres[fi], None if frames is None else frames[fi], None if sizes is None else sizes[fi]).reshape(-1, 3)
    write_pc2(cache_path, seq, start=f0)
    ob = mesh_from_cubes(name, centres[0], col, emit, coll, mat, None if frames is None else frames[0], None if sizes is None else sizes[0])
    mc = ob.modifiers.new("Cache", "MESH_CACHE")
    mc.cache_format = "PC2"
    mc.filepath = cache_path
    mc.frame_start = f0
    mc.interpolation = "NONE"
    show_between(ob, f0, f_last if f_last is not None else f0 + F - 1)      # past its last frame the cache holds
    return ob


def show_between(ob, f0, f1, first=1):
    """Hide an object outside frames f0 .. f1."""
    for f, hide in ((first, f0 > first), (f0, False), (f1 + 1, True)):
        if f < first:
            continue
        ob.hide_render = ob.hide_viewport = hide
        ob.keyframe_insert("hide_render", frame=f)
        ob.keyframe_insert("hide_viewport", frame=f)
