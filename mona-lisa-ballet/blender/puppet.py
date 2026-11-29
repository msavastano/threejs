"""Blender side of the marionette: load the carved parts, build the armature from kin.REST, skin
each part rigidly to its bone, and bake choreo.pose(t) onto the bones frame by frame."""
import os

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

import choreo
import kin

HERE = os.path.dirname(os.path.abspath(__file__))


def mat(m):
    return Matrix([list(map(float, r)) for r in m])


def build_armature(coll):
    rest = kin.solve(kin.REST)
    arm = bpy.data.armatures.new("MonaRig")
    ob = bpy.data.objects.new("MonaRig", arm)
    coll.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    for b in kin.BONES:
        eb = arm.edit_bones.new(b)
        m = rest[b]
        o, y, z = Vector(m[:3, 3]), Vector(m[:3, 1]), Vector(m[:3, 2])
        eb.head = o
        eb.tail = o + y * kin.LENGTH[b]
        eb.align_roll(z)
        if kin.PARENT[b]:
            eb.parent = arm.edit_bones[kin.PARENT[b]]
        eb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    for b in kin.BONES:
        err = np.abs(np.array(arm.bones[b].matrix_local) - rest[b]).max()
        assert err < 1e-4, (b, err)
        ob.pose.bones[b].rotation_mode = "QUATERNION"
    arm.display_type = "STICK"
    return ob


def build_mesh(coll, rig, material):
    d = np.load(os.path.join(HERE, "..", "assets", "puppet_parts.npz"))
    names = sorted({k.split("|")[0] for k in d.files})
    vs, fs, cs, groups, n = [], [], [], [], 0
    uvs, masks = [], []
    for nm in names:
        nv = len(d[nm + "|v"])
        uvs.append(d[nm + "|uv"] if nm + "|uv" in d.files else np.zeros((nv, 2), np.float32))
        masks.append(d[nm + "|mask"] if nm + "|mask" in d.files else np.zeros(nv, np.float32))
        v, f, c = d[nm + "|v"], d[nm + "|f"], d[nm + "|c"]
        vs.append(v)
        fs.append(f + n)
        cs.append(c.astype(np.float32) / 255.0)
        groups.append((str(d[nm + "|bone"]), n, n + len(v)))
        n += len(v)
    v, f, c = np.concatenate(vs), np.concatenate(fs), np.concatenate(cs)
    me = bpy.data.meshes.new("Mona")
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    me.loops.add(len(f) * 3)
    me.loops.foreach_set("vertex_index", f.ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start", np.arange(0, len(f) * 3, 3))
    me.polygons.foreach_set("loop_total", np.full(len(f), 3))
    me.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
    me.update()
    me.validate()
    col = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    col.data.foreach_set("color", np.concatenate([c, np.concatenate(masks)[:, None]], 1).ravel())   # alpha = face-paint mask
    uv = me.uv_layers.new(name="face")
    uv.data.foreach_set("uv", np.concatenate(uvs)[f.ravel()].ravel())
    ob = bpy.data.objects.new("Mona", me)
    coll.objects.link(ob)
    for bone, a, b in groups:
        vg = ob.vertex_groups.get(bone) or ob.vertex_groups.new(name=bone)
        vg.add(list(range(a, b)), 1.0, "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    ob.parent = rig
    me.materials.append(material)
    return ob


def bake(rig, f0, f1, fps=choreo.FPS):
    """Key every bone on every frame from the choreography. Frame f shows film time (f - 1) / fps."""
    rest = kin.solve(kin.REST)
    rest_inv = {b: np.linalg.inv(rest[b]) for b in rest}
    last = {}
    for f in range(f0, f1 + 1):
        M = kin.solve(choreo.pose((f - 1) / fps))
        for b in kin.BONES:
            p = kin.PARENT[b]
            if p:
                basis = np.linalg.inv(M[p] @ rest_inv[p] @ rest[b]) @ M[b]
            else:
                basis = rest_inv[b] @ M[b]
            pb = rig.pose.bones[b]
            q = mat(basis[:3, :3]).to_quaternion()
            if b in last and last[b].dot(q) < 0:
                q.negate()
            last[b] = q.copy()
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f)
            if b in ("root", "hips"):
                pb.location = Vector(basis[:3, 3])
                pb.keyframe_insert("location", frame=f)
    return rest


def pose_now(rig, t):
    """Set (not key) the pose at film time t, for stills."""
    rest = kin.solve(kin.REST)
    rest_inv = {b: np.linalg.inv(rest[b]) for b in rest}
    M = kin.solve(choreo.pose(t))
    for b in kin.BONES:
        p = kin.PARENT[b]
        basis = (np.linalg.inv(M[p] @ rest_inv[p] @ rest[b]) @ M[b]) if p else rest_inv[b] @ M[b]
        pb = rig.pose.bones[b]
        pb.rotation_quaternion = mat(basis[:3, :3]).to_quaternion()
        pb.location = Vector(basis[:3, 3])
    return M
