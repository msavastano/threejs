"""The skirt and the strings, simulated outside Blender's own physics so every run is identical.

The skirt is a lattice of particles hung from the pelvis (position-based dynamics: gravity, drag,
inextensible warp and weft, a soft memory of its bell shape, collisions with the leg capsules and
the floor). The strings are straight lines from the control cross to the puppet. Both are written
as PC2 point caches that Mesh Cache modifiers play back, so nothing depends on bake state.
"""
import math
import struct

import numpy as np

import choreo
import kin

NC, NR = 40, 10                 # columns round the skirt, rows waist to hem
WAIST = (0.112, 0.090)          # waist ellipse radii (x, y)
HEM = (0.34, 0.32)
Z_TOP, Z_HEM = 0.10, -0.50     # relative to the pelvis origin
SUB = 8
ITER = 5


def rest_lattice():
    P = np.zeros((NR, NC, 3))
    for r in range(NR):
        v = r / (NR - 1)
        s = v ** 0.72
        rx = WAIST[0] + (HEM[0] - WAIST[0]) * s
        ry = WAIST[1] + (HEM[1] - WAIST[1]) * s
        for c in range(NC):
            a = 2 * math.pi * c / NC
            P[r, c] = (rx * math.sin(a), -ry * math.cos(a), Z_TOP + (Z_HEM - Z_TOP) * v)
    return P


def frames_of(f0, f1, fps):
    out = []
    for f in range(f0, f1 + 1):
        M = kin.solve(choreo.pose((f - 1) / fps))
        out.append((M, kin.joints(M)))
    return out


def capsule_push(X, a, b, rad):
    ab = b - a
    t = np.clip(((X - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
    c = a + t[..., None] * ab
    d = X - c
    n = np.linalg.norm(d, axis=-1)
    hit = n < rad
    if hit.any():
        X[hit] = c[hit] + d[hit] / np.maximum(n[hit], 1e-6)[:, None] * rad
    return hit


def simulate(f0, f1, fps=choreo.FPS, warm=48):
    R0 = rest_lattice()
    seq = frames_of(f0, f1, fps)
    def pelvis(M):
        m = M["hips"]
        rot = m[:3, :3] @ kin.B_UP.T              # pelvis rotation in the pose maths' frame
        return rot, m[:3, 3]
    def soft_frame(rot):
        """Yaw of the pelvis with only part of its tilt: the frame the bell shape remembers."""
        fwd = rot @ np.array([0, -1.0, 0])
        yaw = math.atan2(fwd[0], -fwd[1])
        ry = kin.rz(yaw)
        return kin.slerp_m(ry, rot, 0.35)
    rot, org = pelvis(seq[0][0])
    X = org + R0 @ rot.T
    V = np.zeros_like(X)
    lv = np.linalg.norm(R0[1:] - R0[:-1], axis=-1)                     # warp rest lengths
    lh = np.linalg.norm(np.roll(R0, -1, 1) - R0, axis=-1)              # weft rest lengths
    ld = np.linalg.norm(np.roll(R0[1:], -1, 1) - R0[:-1], axis=-1)     # shear
    ld2 = np.linalg.norm(np.roll(R0[1:], 1, 1) - R0[:-1], axis=-1)
    out = np.zeros((len(seq), NR, NC, 3), np.float32)
    dt = 1.0 / fps / SUB
    prev = seq[0]
    state = {"yaw": 0.0, "flare": 0.0}
    fw0 = rot @ np.array([0, -1.0, 0])
    state["yaw"] = math.atan2(fw0[0], -fw0[1])
    order = [(-1, None)] * warm + list(enumerate(seq))
    for idx, item in order:
        cur = seq[0] if item is None else item
        for s in range(SUB):
            u = (s + 1) / SUB
            # interpolate the body between frames for the pins and the colliders
            J = {k: prev[1][k] * (1 - u) + cur[1][k] * u for k in cur[1]}
            rot_a, org_a = pelvis(prev[0])
            rot_b, org_b = pelvis(cur[0])
            rot = kin.slerp_m(rot_a, rot_b, u)
            org = org_a * (1 - u) + org_b * u
            V[:, :, 2] -= 9.81 * dt * 0.9
            V *= 0.945
            Xp = X.copy()
            X = X + V * dt
            pin = org + R0[:2] @ rot.T
            # spin makes the bell fly out: the remembered shape opens with the centrifugal pull
            fw = rot @ np.array([0, -1.0, 0])
            yaw_now = math.atan2(fw[0], -fw[1])
            dy = (yaw_now - state["yaw"] + math.pi) % (2 * math.pi) - math.pi
            state["yaw"] = yaw_now
            want = min(1.0, (dy / dt) ** 2 * 0.33 / 9.81 / 2.6)
            state["flare"] += (want - state["flare"]) * min(1.0, dt / 0.16)
            fl = state["flare"]
            Rf = R0.copy()
            vv = (np.linspace(0, 1, NR) ** 1.3)[:, None, None]
            Rf[:, :, :2] *= 1 + 0.85 * fl * vv
            Rf[:, :, 2] += 0.30 * fl * vv[:, :, 0]
            mem = org + Rf @ soft_frame(rot).T
            stiff = np.linspace(0.16, 0.035, NR)[:, None, None]
            X += (mem - X) * stiff
            for _ in range(ITER):
                X[:2] = pin
                # warp: rows keep their spacing
                d = X[1:] - X[:-1]
                n = np.linalg.norm(d, axis=-1, keepdims=True)
                corr = d * (1 - lv[..., None] / np.maximum(n, 1e-9)) * 0.5
                X[:-1] += corr
                X[1:] -= corr
                # weft: columns may gather but not stretch
                d = np.roll(X, -1, 1) - X
                n = np.linalg.norm(d, axis=-1, keepdims=True)
                over = np.maximum(n - lh[..., None], 0.0) + np.minimum(n - 0.55 * lh[..., None], 0.0)
                corr = d / np.maximum(n, 1e-9) * over * 0.5
                X += corr
                X -= np.roll(corr, 1, 1)
                # shear, softly, both diagonals
                for sh in (-1, 1):
                    d = np.roll(X[1:], sh, 1) - X[:-1]
                    n = np.linalg.norm(d, axis=-1, keepdims=True)
                    rest = ld if sh == -1 else ld2
                    corr = d * (1 - rest[..., None] / np.maximum(n, 1e-9)) * 0.10
                    X[:-1] += corr
                    X[1:] -= np.roll(corr, -sh, 1)
                for sd in "LR":
                    capsule_push(X, J["thigh." + sd], J["shin." + sd], 0.082)
                    capsule_push(X, J["shin." + sd], J["foot." + sd], 0.066)
                    capsule_push(X, J["foot." + sd], J["toe." + sd], 0.05)
                    capsule_push(X[2:], J["forearm." + sd], J["hand_tip." + sd], 0.042)
                X[:, :, 2] = np.maximum(X[:, :, 2], 0.012)
            X[:2] = pin
            V = (X - Xp) / dt
        prev = cur
        if idx >= 0:
            out[idx] = X
    return out


def with_pleats(seq, amp=0.016):
    """Add the pressed pleats: alternate columns pushed out and in along the surface normal."""
    out = seq.copy()
    T = seq.shape[0]
    for i in range(T):
        X = seq[i].astype(float)
        du = np.roll(X, -1, 1) - np.roll(X, 1, 1)
        dv = np.gradient(X, axis=0)
        n = np.cross(du, dv)
        n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
        sign = np.where(np.arange(NC) % 2 == 0, 1.0, -1.0)[None, :, None]
        depth = (amp * np.linspace(0.0, 1.0, NR) ** 0.8)[:, None, None]
        out[i] = X + n * sign * depth
    return out


def skirt_faces():
    f = []
    for r in range(NR - 1):
        for c in range(NC):
            c2 = (c + 1) % NC
            f.append((r * NC + c, r * NC + c2, (r + 1) * NC + c2, (r + 1) * NC + c))
    return f


# ---- strings -------------------------------------------------------------------------------------
# (name, point on the control cross in its own frame, how to find the point on the puppet)
STRINGS = [
    ("head.L", (0.085, 0.0, 0.0), ("head", (0.066, 0.175, 0.0))),
    ("head.R", (-0.085, 0.0, 0.0), ("head", (-0.066, 0.175, 0.0))),
    ("back", (0.0, 0.24, 0.0), ("chest", (0.0, 0.24, -0.10))),
    ("hand.L", (0.34, -0.22, 0.0), ("hand.L", (0.0, 0.03, 0.0))),
    ("hand.R", (-0.34, -0.22, 0.0), ("hand.R", (0.0, 0.03, 0.0))),
    ("knee.L", (0.21, -0.10, -0.03), ("shin.L", (0.0, 0.0, 0.052))),
    ("knee.R", (-0.21, -0.10, -0.03), ("shin.R", (0.0, 0.0, 0.052))),
]
STRING_R = 0.0011


def control_matrix(t):
    (x, y, z), yaw, pitch, roll = choreo.control(t)
    r = kin.rz(math.radians(yaw)) @ kin.ry(math.radians(roll)) @ kin.rx(math.radians(pitch))
    return kin.m4(r, np.array([x, y, z]))


def string_points(t, M):
    C = control_matrix(t)
    out = []
    for _, cp, (bone, off) in STRINGS:
        a = C[:3, 3] + C[:3, :3] @ np.array(cp)
        b = M[bone][:3, 3] + M[bone][:3, :3] @ np.array(off)
        out.append((a, b))
    return out


def string_verts(pairs):
    """Each string is a thin square prism: 8 vertices."""
    v = []
    for a, b in pairs:
        d = kin.unit(b - a)
        x = kin.unit(np.cross(d, [0.3, 0.9, 0.1]))
        y = np.cross(d, x)
        for p in (a, b):
            for sx, sy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                v.append(p + (x * sx + y * sy) * STRING_R)
    return np.array(v, np.float32)


def string_faces():
    f = []
    for i in range(len(STRINGS)):
        o = i * 8
        for k in range(4):
            f.append((o + k, o + (k + 1) % 4, o + 4 + (k + 1) % 4, o + 4 + k))
    return f


def strings(f0, f1, fps=choreo.FPS):
    out = []
    for f in range(f0, f1 + 1):
        t = (f - 1) / fps
        out.append(string_verts(string_points(t, kin.solve(choreo.pose(t)))))
    return np.array(out, np.float32)


def write_pc2(path, frames, start=1):
    """frames: (T, N, 3) float32."""
    frames = np.asarray(frames, np.float32).reshape(len(frames), -1, 3)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<12siiffi", b"POINTCACHE2\0", 1, frames.shape[1], float(start), 1.0, frames.shape[0]))
        fh.write(frames.tobytes())
