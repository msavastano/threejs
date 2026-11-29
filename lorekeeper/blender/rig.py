"""Forward kinematics for the voxel cast, in numpy (no bpy), shared by the choreography, the animatic
and the Blender bake.

Every bone's rest frame is its pivot with the armature's own axes, so a bone's pose is just its local
rotation (and, for the root, a location and a scale). In Blender the same numbers go straight onto the pose
bones: all edit bones point along +Y with no roll, which makes their rest matrices pure translations.

A pose is {"loc": (x, y, z) metres, "rot": 3x3, "scale": (sx, sy, sz), "bones": {name: 3x3}}.
"""
import math

import numpy as np

from vox import VOX

I3 = np.eye(3)


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def swing(a):
    """Pitch a hanging limb forward (toward +X) by a radians."""
    return ry(-a)


def lift(a, side=1):
    """Raise a hanging arm out to the side: side=+1 for the left arm (+Y), -1 for the right."""
    return rx(a * side)


def heading(a):
    """Root rotation that faces the model's +X along the world direction (cos a, sin a)."""
    return rz(a)


def quat(R):
    """3x3 rotation -> (w, x, y, z)."""
    t = R[0, 0] + R[1, 1] + R[2, 2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        return np.array([0.25 * s, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s])
    i = int(np.argmax([R[0, 0], R[1, 1], R[2, 2]]))
    j, k = (i + 1) % 3, (i + 2) % 3
    s = math.sqrt(max(1e-12, R[i, i] - R[j, j] - R[k, k] + 1.0)) * 2
    q = np.zeros(4)
    q[0] = (R[k, j] - R[j, k]) / s
    q[1 + i] = 0.25 * s
    q[1 + j] = (R[j, i] + R[i, j]) / s
    q[1 + k] = (R[k, i] + R[i, k]) / s
    return q


def slerp_R(A, B, u):
    """Blend two rotations (through quaternions)."""
    qa, qb = quat(A), quat(B)
    d = float(qa @ qb)
    if d < 0:
        qb, d = -qb, -d
    if d > 0.9995:
        q = qa + (qb - qa) * u
    else:
        th = math.acos(d)
        q = (math.sin((1 - u) * th) * qa + math.sin(u * th) * qb) / math.sin(th)
    return quat_to_R(q / np.linalg.norm(q))


def quat_to_R(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def rest_pose():
    return {"loc": (0.0, 0.0, 0.0), "rot": I3, "scale": (1.0, 1.0, 1.0), "bones": {}}


def solve(arr, pose):
    """Per-bone 4x4 world matrices (metres). A voxel of that bone sits at M @ ((cell - pivot) * VOX)."""
    names, parent, pivot = arr["names"], arr["parent"], arr["pivot"]
    out = {}
    for i, n in enumerate(names):
        M = np.eye(4)
        if parent[i] is None:
            M[:3, :3] = np.asarray(pose.get("rot", I3)) @ np.diag(pose.get("scale", (1, 1, 1)))
            M[:3, 3] = pose.get("loc", (0, 0, 0))
        else:
            j = names.index(parent[i])
            L = np.eye(4)
            L[:3, :3] = pose.get("bones", {}).get(n, I3)
            L[:3, 3] = (pivot[i] - pivot[j]) * VOX
            M = out[parent[i]] @ L
        out[n] = M
    return out


def voxel_world(arr, mats):
    """World centres (N, 3) and per-voxel 3x3 frames (N, 3, 3) for a solved pose."""
    names = arr["names"]
    M = np.stack([mats[n] for n in names])              # (B, 4, 4)
    local = (arr["pos"] - arr["pivot"][arr["bone"]]) * VOX
    Mb = M[arr["bone"]]
    centre = np.einsum("nij,nj->ni", Mb[:, :3, :3], local) + Mb[:, :3, 3]
    return centre, Mb[:, :3, :3]
