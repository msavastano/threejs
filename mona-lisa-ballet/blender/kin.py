"""The marionette's skeleton as pure maths (numpy only, so it runs in Blender and outside it).

solve(P) turns a pose dict P (plain floats, angles in degrees) into one 4x4 world matrix per bone,
origin at the joint, Y axis along the bone, exactly what a Blender pose bone wants. The rest pose
is solve(REST); the armature is built from it, so pose_bone.matrix == solve(P)[bone].

Dancer frame: left = +x, forward = -y, up = +z. Positive pitch bends forward, positive roll leans
to her left, positive yaw turns her to her left.
"""
import math

import numpy as np

# ---- proportions (metres, a life-size puppet 1.62 m tall) ---------------------------------------
LEG = 0.405            # thigh and shin length
ANKLE_H = 0.08         # ankle above the sole
TOE = (0.0, -0.17, -0.08)   # toe tip from the ankle, in the foot's frame (the pointe pivot)
PELVIS_Z = 0.935       # pelvis origin above the floor when standing
HIP = (0.085, 0.0, -0.05)   # left hip joint from the pelvis origin
WAIST = 0.12           # chest bone origin above the pelvis origin
SHOULDER = (0.172, 0.0, 0.265)  # left shoulder from the chest origin
NECK = 0.355           # head pivot above the chest origin
HEAD_LEN = 0.21
UPPER = 0.27
FORE = 0.235
HAND = 0.15

BONES = ["root", "hips", "chest", "head",
         "upper_arm.L", "forearm.L", "hand.L", "upper_arm.R", "forearm.R", "hand.R",
         "thigh.L", "shin.L", "foot.L", "thigh.R", "shin.R", "foot.R"]
PARENT = {"root": None, "hips": "root", "chest": "hips", "head": "chest",
          "upper_arm.L": "chest", "forearm.L": "upper_arm.L", "hand.L": "forearm.L",
          "upper_arm.R": "chest", "forearm.R": "upper_arm.R", "hand.R": "forearm.R",
          "thigh.L": "hips", "shin.L": "thigh.L", "foot.L": "shin.L",
          "thigh.R": "hips", "shin.R": "thigh.R", "foot.R": "shin.R"}
LENGTH = {"root": 0.25, "hips": WAIST, "chest": NECK, "head": HEAD_LEN,
          "upper_arm.L": UPPER, "forearm.L": FORE, "hand.L": HAND,
          "upper_arm.R": UPPER, "forearm.R": FORE, "hand.R": HAND,
          "thigh.L": LEG, "shin.L": LEG, "foot.L": 0.17, "thigh.R": LEG, "shin.R": LEG, "foot.R": 0.17}

# ---- the rest pose: standing, arms straight down, feet flat and parallel ------------------------
REST = dict(
    rx=0, ry=0, rz=0, ryaw=0,                # root on the floor, lift, facing
    hx=0, hy=0, hz=0, hp=0, hr=0, hyw=0,     # pelvis offset (root frame) and pitch / roll / yaw
    sp=0, sr=0, sy=0,                        # chest relative to pelvis
    np=0, nr=0, ny=0,                        # head relative to chest
    aLe=0, aLa=90, aLt=0, eL=0, tL=0, wL=0,  # arm: elevation, azimuth (90 side, 0 front), twist, elbow, forearm twist, wrist
    aRe=0, aRa=90, aRt=0, eR=0, tR=0, wR=0,
    fLx=HIP[0], fLy=0, fLz=0, fLyaw=0, fLp=0, fLpt=0, kLyaw=0,   # foot: toe tip (world), heading, pitch, pointe blend, knee heading
    fRx=-HIP[0], fRy=0, fRz=0, fRyaw=0, fRp=0, fRpt=0, kRyaw=0,
)
REST["fLy"] = REST["fRy"] = TOE[1]


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else np.array([0.0, 0.0, 1.0])


def m4(r, o):
    m = np.eye(4)
    m[:3, :3] = r
    m[:3, 3] = o
    return m


def frame(y, zhint):
    """Rotation with Y along `y` and Z as close to `zhint` as it can be."""
    y = unit(np.asarray(y, float))
    z = np.asarray(zhint, float)
    z = z - y * float(z @ y)
    if np.linalg.norm(z) < 1e-6:
        z = np.array([0.0, -1.0, 0.0]) - y * float(np.array([0.0, -1.0, 0.0]) @ y)
        if np.linalg.norm(z) < 1e-6:
            z = np.array([1.0, 0.0, 0.0])
    z = unit(z)
    x = np.cross(y, z)
    return np.column_stack([x, y, z])


def q_from_m(m):
    t = np.trace(m)
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = [0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s]
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = [(m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s]
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = [(m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s]
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = [(m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s]
    return np.array(q)


def m_from_q(q):
    w, x, y, z = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def slerp_m(a, b, t):
    if t <= 0:
        return a
    if t >= 1:
        return b
    qa, qb = q_from_m(a), q_from_m(b)
    d = float(qa @ qb)
    if d < 0:
        qb, d = -qb, -d
    if d > 0.9995:
        return m_from_q(qa + (qb - qa) * t)
    th = math.acos(d)
    return m_from_q((math.sin((1 - t) * th) * qa + math.sin(t * th) * qb) / math.sin(th))


D = math.radians
# bone frames at rest, in the frames the pose maths uses
B_UP = np.column_stack([[1, 0, 0], [0, 0, 1], [0, -1, 0]])      # Y up, Z forward (spine bones)
B_DOWN = np.column_stack([[1, 0, 0], [0, 0, -1], [0, 1, 0]])    # Y down (hanging arm)
B_FWD = np.column_stack([[1, 0, 0], [0, -1, 0], [0, 0, -1]])    # Y forward (foot, root)
MIRROR = np.diag([-1.0, 1.0, 1.0])


def _arm(P, s, rc, sh):
    """Shoulder, elbow, wrist rotations for the LEFT arm maths; the right arm is its mirror."""
    e, a, t = D(P["a%se" % s]), D(P["a%sa" % s]), D(P["a%st" % s])
    r_up = rz(-(math.pi / 2 - a)) @ ry(-e) @ rz(-t)
    r_fo = r_up @ rx(-D(P["e%s" % s])) @ rz(-D(P["t%s" % s]))
    r_ha = r_fo @ rx(-D(P["w%s" % s]))
    if s == "R":
        r_up, r_fo, r_ha = (MIRROR @ r @ MIRROR for r in (r_up, r_fo, r_ha))
    r_up, r_fo, r_ha = rc @ r_up, rc @ r_fo, rc @ r_ha
    down = np.array([0, 0, -1.0])
    el = sh + r_up @ down * UPPER
    wr = el + r_fo @ down * FORE
    return (m4(r_up @ B_DOWN, sh), m4(r_fo @ B_DOWN, el), m4(r_ha @ B_DOWN, wr))


def _leg(P, s, hip, warn):
    toe = np.array([P["f%sx" % s], P["f%sy" % s], P["f%sz" % s]])
    r_spec = rz(D(P["f%syaw" % s])) @ rx(D(P["f%sp" % s]))
    pt = P["f%spt" % s]
    tl = np.array(TOE)
    r = r_spec
    ankle = toe - r @ tl
    ky = D(P["k%syaw" % s])
    kh = np.array([math.sin(ky), -math.cos(ky), 0.0])
    if pt > 1e-4:
        for _ in range(4):
            # pointed foot: it continues the leg line, its instep facing where the knee faces
            d = unit(ankle - hip)
            up = kh - d * float(kh @ d)
            if np.linalg.norm(up) < 0.2:
                up = np.array([0, 0, 1.0]) - d * d[2]
            r_al = frame(d, -unit(up)) @ B_FWD.T
            r = slerp_m(r_spec, r_al, pt)
            ankle = toe - r @ tl
    v = ankle - hip
    dist = float(np.linalg.norm(v))
    dmax = 2 * LEG * 0.9995
    if dist > dmax:
        warn.append((s, dist - dmax))
        ankle = hip + v / dist * dmax
        dist = dmax
    u = v / max(dist, 1e-9)
    n = kh - u * float(kh @ u)
    if np.linalg.norm(n) < 1e-5:
        n = r @ np.array([0, -1.0, 0]) - u * float((r @ np.array([0, -1.0, 0])) @ u)
    n = unit(n)
    a = dist / 2
    h = math.sqrt(max(LEG * LEG - a * a, 0.0))
    knee = hip + u * a + n * h
    return (m4(frame(knee - hip, n), hip), m4(frame(ankle - knee, n), knee), m4(r @ B_FWD, ankle), dist)


def solve(P, info=None):
    """Pose dict -> {bone: 4x4}. `info`, if given, receives 'overreach' (planted leg past its reach)."""
    warn = []
    yaw = D(P["ryaw"])
    r_root = rz(yaw)
    o_root = np.array([P["rx"], P["ry"], P["rz"]])
    r_p = rz(yaw + D(P["hyw"])) @ ry(D(P["hr"])) @ rx(D(P["hp"]))
    drop = 0.0
    for _ in range(10):
        o_p = o_root + r_root @ np.array([P["hx"], P["hy"], P["hz"]]) + np.array([0, 0, PELVIS_Z - drop])
        need = 0.0
        for s, sx in (("L", 1), ("R", -1)):
            if P["f%sz" % s] < 0.03 and P["f%spt" % s] < 0.5:      # a planted foot: lower the hips instead of lifting it
                hip = o_p + r_p @ np.array([HIP[0] * sx, HIP[1], HIP[2]])
                w = []
                _leg(P, s, hip, w)
                if w:
                    need = max(need, w[0][1])
        if need < 1e-4:
            break
        drop += need * 1.5 + 0.002
    out = {"root": m4(r_root @ B_FWD, o_root), "hips": m4(r_p @ B_UP, o_p)}
    r_c = r_p @ rz(D(P["sy"])) @ ry(D(P["sr"])) @ rx(D(P["sp"]))
    o_c = o_p + r_p @ np.array([0, 0, WAIST])
    out["chest"] = m4(r_c @ B_UP, o_c)
    r_h = r_c @ rz(D(P["ny"])) @ ry(D(P["nr"])) @ rx(D(P["np"]))
    out["head"] = m4(r_h @ B_UP, o_c + r_c @ np.array([0, 0, NECK]))
    for s, sx in (("L", 1), ("R", -1)):
        sh = o_c + r_c @ np.array([SHOULDER[0] * sx, SHOULDER[1], SHOULDER[2]])
        out["upper_arm." + s], out["forearm." + s], out["hand." + s] = _arm(P, s, r_c, sh)
        hip = o_p + r_p @ np.array([HIP[0] * sx, HIP[1], HIP[2]])
        out["thigh." + s], out["shin." + s], out["foot." + s], _ = _leg(P, s, hip, warn)
    if info is not None:
        info["overreach"] = warn
        info["drop"] = drop
    return out


def joints(M):
    """Named points for stick figures, strings and collisions."""
    p = {b: M[b][:3, 3].copy() for b in M}
    for s in "LR":
        p["hand_tip." + s] = M["hand." + s][:3, 3] + M["hand." + s][:3, 1] * HAND
        p["toe." + s] = M["foot." + s][:3, 3] + M["foot." + s][:3, :3] @ (B_FWD.T @ np.array(TOE))
    p["crown"] = M["head"][:3, 3] + M["head"][:3, 1] * HEAD_LEN
    return p
