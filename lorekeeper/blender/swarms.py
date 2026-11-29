"""Cubes that fly on their own: the pixels that lift off the screen and gather into each character, the
wolf bursting apart, everything streaming back into the screen when the game dreams, and the small
impact effects. Pure numpy (no bpy); every swarm is a function of time, so the animatic can draw it and
bake_film.py can write it to a point cache.

    all_swarms() -> [Swarm]            active(t) -> the ones on stage at t
    swarm.sample(t) -> centres (N, 3), frames (N, 3, 3), sizes (N,)      (size 0 = hidden)
"""
import math

import numpy as np

import choreo as C
import rig as RG
import stage as S
import vox
from anim import FPS, TAU, bump, clamp01, ease_in, ease_out, lerp, smooth, win
from vox import VOX

GOLD = np.array([1.0, 0.42, 0.03])          # the UI's accent (#d9a54a) pushed hotter, so it stays gold as light
RED = np.array([1.0, 0.13, 0.02])
EMBER = np.array([1.0, 0.24, 0.02])        # pure red at this strength goes salmon under AgX; amber stays fire
CYAN = np.array([0.20, 0.75, 1.0])
DREAM_BLUE = np.array([0.10, 0.40, 1.0])
BEAD_CYAN = np.array([0.0, 0.62, 1.0])
DUST = np.array([0.42, 0.33, 0.24])

_ARR = {}


def arr_of(name):
    if name not in _ARR:
        _ARR[name] = vox.arrays(vox.CAST[name]())
    return _ARR[name]


def posed(name, t, ghost=True):
    a = arr_of(name)
    pose = C.cast_pose(name, t, ghost)
    return RG.voxel_world(a, RG.solve(a, pose))


def _rot(axis, ang):
    """Rodrigues, vectorised: axis (N, 3) unit, ang (N,) -> (N, 3, 3)."""
    x, y, z = axis[:, 0], axis[:, 1], axis[:, 2]
    c, s = np.cos(ang), np.sin(ang)
    C1 = 1 - c
    return np.stack([np.stack([c + x * x * C1, x * y * C1 - z * s, x * z * C1 + y * s], -1),
                     np.stack([y * x * C1 + z * s, c + y * y * C1, y * z * C1 - x * s], -1),
                     np.stack([z * x * C1 - y * s, z * y * C1 + x * s, c + z * z * C1], -1)], -2)


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


class Swarm:
    """name, visible on [t0, t1), static colour and emission per cube; subclasses give sample(t).
    glow(t) -> (strength, tint rgb, tint mix): extra light on the whole swarm."""
    hold_after = None        # film time after which the cache may simply hold its last frame

    def __init__(self, name, t0, t1, col, emit):
        self.name, self.t0, self.t1 = name, t0, t1
        self.col = np.asarray(col, float)
        self.emit = np.asarray(emit, float)
        self.n = len(self.col)

    def glow(self, t):
        return 0.0, GOLD, 0.0

    def points(self, t):
        """For the animatic: centres, sizes and display colours."""
        cen, _, size = self.sample(t)
        g, tint, mix = self.glow(t)
        base = self.col * (1 - mix) + tint * mix
        col = self.col * 0.8 + base * (self.emit[:, None] * 0.12 + g * 0.8)
        return cen, size, col


# =====================================================================================================
# gathering out of the screen
# =====================================================================================================
class Gather(Swarm):
    def __init__(self, who, tint=GOLD, fly=0.55, seed=1):
        e = C.EMERGE[who]
        a = arr_of(who)
        cen, frm = posed(who, e["flat"], ghost=False)
        _, right, up, n = S.lid_axes()
        # only the layer of cells that faces the viewer: the sprite
        u = np.round(cen @ right / VOX).astype(int)
        v = np.round(cen @ up / VOX).astype(int)
        d = cen @ n
        best = {}
        for i in range(len(cen)):
            k = (u[i], v[i])
            if k not in best or d[i] > d[best[k]]:
                best[k] = i
        sel = np.array(sorted(best.values()))
        super().__init__("gather_" + who, e["t0"], e["flat"], a["col"][sel], a["emit"][sel])
        self.who, self.tint, self.fly = who, np.asarray(tint), fly
        self.tgt, self.frm = cen[sel], frm[sel]
        r = np.random.RandomState(seed)
        x, y, w, h = e["src"]
        self.src = np.array([S.screen_px(x + r.rand() * w, y + r.rand() * h, 0.0007) for _ in sel])
        height = self.tgt @ up
        hn = (height - height.min()) / max(1e-6, height.max() - height.min())
        order = 0.75 * hn + 0.25 * r.rand(self.n)             # feet first
        span = (e["flat"] - e["t0"]) - fly - 0.30
        self.start = e["t0"] + 0.22 + order / max(order.max(), 1e-6) * max(span, 0.05)
        self.phase = r.rand(self.n) * TAU
        self.side = r.randn(self.n, 2) * 0.004
        self.n_axis, self.right, self.up = n, right, up
        self.flat_t = e["flat"]

    def sample(self, t):
        u = np.clip((t - self.start) / self.fly, 0, 1)
        k = u * u * (3 - 2 * u)
        cen = self.src + (self.tgt - self.src) * k[:, None]
        arc = np.sin(np.pi * u)
        cen = cen + self.n_axis * (0.014 * arc)[:, None] + (self.right * (self.side[:, :1] * arc[:, None]) + self.up * (self.side[:, 1:] * arc[:, None]))
        tw = 0.75 + 0.25 * np.sin(11.0 * t + self.phase)       # pixels shimmering on the name before they lift
        size = VOX * np.where(u <= 0, 0.13 * tw * win(t, self.t0, self.t0 + 0.2), 0.13 + 0.87 * u ** 1.4)
        return cen, self.frm, size

    def glow(self, t):
        k = win(t, self.flat_t - 0.45, self.flat_t)
        return lerp(0.9, C.GLOW_SPRITE, k), self.tint, 1.0 - k


# =====================================================================================================
# streaming back into the screen
# =====================================================================================================
def _stream(p0, q, e, phase, rad, lift):
    """Positions along a lifted, spiralling path from p0 to q; e (N,) in 0..1."""
    ctrl = p0 + np.array([0.0, 0.0, 1.0]) * lift[:, None] + (q - p0) * 0.25
    a = p0 + (ctrl - p0) * e[:, None]
    b = ctrl + (q - ctrl) * e[:, None]
    p = a + (b - a) * e[:, None]
    d = _unit(q - p0)
    side = _unit(np.cross(d, np.array([0.0, 0.0, 1.0])))
    upv = np.cross(side, d)
    ang = phase + 7.5 * e
    r = rad * np.sin(np.pi * e) ** 1.2
    return p + side * (r * np.cos(ang))[:, None] + upv * (r * np.sin(ang))[:, None]


def _screen_targets(r, n, spread=(0.13, 0.10), centre=(0.5, 0.47)):
    uv = np.clip(np.array(centre) + r.randn(n, 2) * np.array(spread), 0.04, 0.96)
    return np.array([S.screen_point(u, v, 0.0005) for u, v in uv])


class Dissolve(Swarm):
    """A character floats, then comes apart from the top down and its cubes fly home."""

    def __init__(self, who, seed=3):
        d = C.DREAM[who]
        a = arr_of(who)
        sel = np.nonzero(a["shell"] & ~((a["emit"] > 5.0) & (who == "wren")))[0]       # Wren's bead leaves on its own, last
        super().__init__("dream_" + who, d["go"], d["go"] + C.DREAM_SPAN + C.DREAM_FLY + 0.05, a["col"][sel], a["emit"][sel])
        self.who, self.sel, self.go = who, sel, d["go"]
        r = np.random.RandomState(seed)
        cen0, _ = posed(who, d["go"])
        h = cen0[sel][:, 2]
        hn = (h - h.min()) / max(1e-6, h.max() - h.min())
        order = 0.65 * (1 - hn) + 0.35 * r.rand(self.n)
        self.release = d["go"] + 0.05 + order / order.max() * C.DREAM_SPAN
        self.q = _screen_targets(r, self.n)
        self.phase = r.rand(self.n) * TAU
        self.rad = 0.006 + 0.016 * r.rand(self.n)
        self.lift = 0.03 + 0.06 * r.rand(self.n)
        self.axis = _unit(r.randn(self.n, 3))
        self.spin = 3.0 + 5.0 * r.rand(self.n)
        # where each cube was when it let go
        self.p0 = np.zeros((self.n, 3))
        self.f0 = np.zeros((self.n, 3, 3))
        f_a, f_b = int(math.floor(d["go"] * FPS)), int(math.ceil((d["go"] + C.DREAM_SPAN + 0.1) * FPS))
        for f in range(f_a, f_b + 1):
            tt = f / FPS
            m = np.abs(self.release - tt) <= 0.5 / FPS + 1e-9
            if m.any():
                cen, frm = posed(who, tt)
                self.p0[m], self.f0[m] = cen[sel][m], frm[sel][m]

    def sample(self, t):
        cen, frm = posed(self.who, t)
        cen, frm = cen[self.sel].copy(), frm[self.sel].copy()
        u = (t - self.release) / C.DREAM_FLY
        fly = u > 0
        size = np.full(self.n, VOX)
        if fly.any():
            uu = np.clip(u[fly], 0, 1)
            e = uu ** 1.7
            cen[fly] = _stream(self.p0[fly], self.q[fly], e, self.phase[fly], self.rad[fly], self.lift[fly])
            frm[fly] = np.einsum("nij,njk->nik", _rot(self.axis[fly], self.spin[fly] * e), self.f0[fly])
            size[fly] = VOX * np.where(uu >= 1, 0.0, 1.0 - 0.8 * e ** 1.3)
        return cen, frm, size

    def glow(self, t):
        k = win(t, self.go, self.go + C.DREAM_SPAN)
        return lerp(C.GLOW_FLOAT, 0.8, k), DREAM_BLUE, lerp(0.0, 0.9, smooth(k * 3))


class Bead(Swarm):
    """The cyan bead on Wren's chest: the last thing left, hanging in the air, then home on the downbeat,
    drawing a short tail of smaller cubes behind it as it flies."""
    TAIL = 16
    unlit = True             # drawn as pure light (see bake_film.unlit_material)

    def __init__(self):
        a = arr_of("wren")
        sel = np.nonzero(a["emit"] > 5.0)[0]
        nb = len(sel)
        # dark cubes that only glow: a light body next to the bead's own lamp burns out to white
        col = np.tile(CYAN * 0.12, (nb + self.TAIL, 1))
        # no emission of its own here: at the strength it has on her chest it burns out to a white sugar cube
        super().__init__("bead", C.DREAM["wren"]["go"], C.T_BEAD + 0.02, col, np.zeros(nb + self.TAIL))
        self.sel, self.nb = sel, nb
        cen, frm = posed("wren", C.BEAD_HOLD)
        self.off, self.f_hold = cen[sel] - cen[sel].mean(0), frm[sel]
        r = np.random.RandomState(31)
        self.jit = r.randn(self.TAIL, 3) * 0.0016
        self.tail_R = np.stack([RG.rz(a1) @ RG.ry(a2) for a1, a2 in r.rand(self.TAIL, 2) * 6.283])

    def sample(self, t):
        I = np.tile(np.eye(3), (self.TAIL, 1, 1))
        if t < C.BEAD_HOLD:
            cen, frm = posed("wren", t)
            c = cen[self.sel]
            return np.vstack([c, np.tile(c.mean(0), (self.TAIL, 1))]), np.concatenate([frm[self.sel], I]), np.concatenate([np.full(self.nb, VOX), np.zeros(self.TAIL)])
        x = t - C.BEAD_HOLD
        R = RG.rz(0.9 * x)
        grow = 1.0 + 0.5 * smooth(win(t, C.BEAD_HOLD, C.BEAD_GO))
        shrink = 1.0 - 0.55 * win(t, C.BEAD_GO, C.T_BEAD) ** 3
        cen = C.bead_pos(t) + (self.off @ R.T) * grow * shrink
        fly = smooth(win(t, C.BEAD_GO + 0.05, C.BEAD_GO + 0.5))
        k = (np.arange(self.TAIL) + 1.0) / self.TAIL
        tail = np.array([C.bead_pos(max(C.BEAD_GO, t - 0.035 - 0.30 * ki)) for ki in k]) + self.jit * (0.4 + k[:, None])
        tsize = VOX * 0.85 * (1.0 - k) ** 0.8 * fly * shrink
        return (np.vstack([cen, tail]), np.concatenate([np.einsum("ij,njk->nik", R, self.f_hold), self.tail_R]),
                np.concatenate([np.full(self.nb, VOX * grow * shrink), tsize]))

    def glow(self, t):
        return 0.30 + 0.15 * win(t, C.BEAD_HOLD, C.T_BEAD), BEAD_CYAN, 1.0        # much brighter than this and AgX takes it to white


# =====================================================================================================
# the wolf bursts
# =====================================================================================================
G_FILM = 2.6             # gravity at desk scale: these are toys, they fall slowly
SIM_DT = 1.0 / 240
SETTLE = 3.0             # seconds of simulation after the cleave


def _laptop_local(p):
    o, R = S.laptop_frame()
    return (p - o) @ R


class Debris(Swarm):
    def __init__(self, seed=11):
        a = arr_of("wolf")
        sel = np.nonzero(a["shell"])[0]
        t_end = C.DEBRIS_GO + 4.2 + C.DREAM_FLY + 0.05
        super().__init__("debris", C.T_CLEAVE, t_end, a["col"][sel], a["emit"][sel] * 0.15)
        self.sel = sel
        r = np.random.RandomState(seed)
        cen, frm = posed("wolf", C.T_CLEAVE - 1e-3)
        p, R0 = cen[sel].copy(), frm[sel].copy()
        n = self.n
        centre = p.mean(0)
        # the cut: a vertical plane along Wren's dive
        dive = np.array(C.W_SPOT["strike"]) - np.array(C.W_SPOT["takeoff"])
        dive = np.append(dive / np.linalg.norm(dive), 0.0)
        cut_n = np.array([-dive[1], dive[0], 0.0])
        side = np.sign((p - centre) @ cut_n + 1e-9)
        radial = _unit(p - centre + np.array([0, 0, 0.02]))
        v = (cut_n[None, :] * (side * (0.08 + 0.06 * r.rand(n)))[:, None] + radial * (0.05 + 0.20 * r.rand(n) ** 1.5)[:, None]
             + dive[None, :] * (0.02 + 0.03 * r.rand(n))[:, None] + r.randn(n, 3) * 0.02)
        v[:, 2] = np.abs(v[:, 2]) * 0.6 + 0.08 + 0.34 * r.rand(n) ** 2
        axis = _unit(r.randn(n, 3))
        omega = 6.0 + 16.0 * r.rand(n)
        ang = np.zeros(n)
        yaw = r.rand(n) * TAU
        rest = np.zeros(n, bool)
        half = VOX / 2
        D = S.DESK
        L = S.LAPTOP
        o, right, up, nrm = S.lid_axes()
        posts = [np.array(C.W_SPOT["landed"]), np.array(C.H_SPOT["cheer"]), np.array(C.G_SPOT["cheer"]), np.array(C.P_SPOT["cheer"])]
        steps = int(SETTLE / SIM_DT)
        per = int(round(1 / (FPS * SIM_DT)))
        self.P, self.A = [p.copy()], [ang.copy()]
        for s in range(1, steps + 1):
            mv = ~rest
            v[mv, 2] -= G_FILM * SIM_DT
            prev = p.copy()
            p[mv] += v[mv] * SIM_DT
            ang[mv] += omega[mv] * SIM_DT
            # the floor each cube is over: the desk, the laptop's base, or the room floor past the desk edge
            on_desk = (p[:, 0] > D["x0"]) & (p[:, 0] < D["x1"]) & (p[:, 1] > D["y0"]) & (p[:, 1] < D["y1"])
            lp = _laptop_local(p)
            in_base = (np.abs(lp[:, 0]) < L["w"] / 2) & (lp[:, 1] < 0) & (lp[:, 1] > -L["d"])
            lp_prev = _laptop_local(prev)
            was_in = (np.abs(lp_prev[:, 0]) < L["w"] / 2) & (lp_prev[:, 1] < 0) & (lp_prev[:, 1] > -L["d"])
            hit_side = in_base & ~was_in & (p[:, 2] < L["base_h"] + half * 0.5) & mv
            if hit_side.any():                                    # bounced off the laptop's edge
                p[hit_side, :2] = prev[hit_side, :2]
                v[hit_side, :2] *= -0.35
                in_base = in_base & ~hit_side
            floor = np.where(on_desk, np.where(in_base, L["base_h"], 0.0), S.FLOOR) + half
            hit = (p[:, 2] < floor) & mv
            if hit.any():
                p[hit, 2] = floor[hit]
                slow = np.abs(v[hit, 2]) < 0.10
                v[hit, 2] = np.where(slow, 0.0, -v[hit, 2] * 0.36)
                v[hit, :2] *= 0.62
                omega[hit] *= 0.6
                idx = np.nonzero(hit)[0]
                done = slow & (np.linalg.norm(v[hit, :2], axis=1) < 0.03)
                rest[idx[done]] = True
            # the open lid
            rel = p - o
            dist = rel @ nrm
            along, upc = rel @ right, rel @ up
            lid = (np.abs(dist) < half + 0.004) & (np.abs(along) < L["w"] / 2) & (upc > 0) & (upc < L["lid_h"]) & mv
            if lid.any():
                sgn = np.sign(dist[lid] + 1e-9)
                vn = v[lid] @ nrm
                back = (vn * sgn) < 0
                v[lid] = np.where(back[:, None], v[lid] - (1.4 * vn)[:, None] * nrm[None, :], v[lid])
                p[lid] += nrm[None, :] * ((half + 0.004 - np.abs(dist[lid])) * sgn)[:, None]
            # keep the spots where the heroes will stand clear
            for c in posts:
                dxy = p[:, :2] - c
                dd = np.linalg.norm(dxy, axis=1)
                inside = (dd < 0.030) & (p[:, 2] < 0.08)
                if inside.any():
                    nx = dxy[inside] / np.maximum(dd[inside], 1e-6)[:, None]
                    p[inside, :2] = c + nx * 0.030
                    v[inside, :2] = nx * np.abs(np.sum(v[inside, :2] * nx, 1))[:, None] * 0.4 + v[inside, :2] * 0.3
                    rest[inside] = False
            if s % per == 0:
                self.P.append(p.copy())
                self.A.append(ang.copy())
        self.P, self.A = np.array(self.P), np.array(self.A)
        # at rest every cube lies flat again: its tumble eases to a whole number of quarter turns
        self.final_ang = np.round(self.A[-1] / (math.pi / 2)) * (math.pi / 2)
        self.axis_snap = np.eye(3)[np.argmax(np.abs(axis), 1)] * np.sign(axis[np.arange(n), np.argmax(np.abs(axis), 1)])[:, None]
        self.axis, self.R0, self.yaw = axis, R0, yaw
        self.t_rest = np.array([np.argmax(np.linalg.norm(self.P - self.P[-1], axis=2) < 1e-5, axis=0)]).ravel() / FPS
        self.segments = [(C.T_CLEAVE, C.T_CLEAVE + SETTLE + 0.1), (C.DEBRIS_GO - 0.05, t_end)]     # still in between: no cache needed
        # the dream: nearest the screen goes first
        self.p_rest = self.P[-1]
        d = np.linalg.norm(self.p_rest - C.SC, axis=1)
        order = 0.6 * (d - d.min()) / max(1e-6, d.max() - d.min()) + 0.4 * r.rand(n)
        self.release = C.DEBRIS_GO + order / order.max() * 4.2
        self.q = _screen_targets(r, n)
        self.phase = r.rand(n) * TAU
        self.rad = 0.008 + 0.020 * r.rand(n)
        self.lift = 0.05 + 0.08 * r.rand(n)
        self.spin = 3.0 + 5.0 * r.rand(n)
        self.gone = p[:, 2] < -0.3                       # fell off the desk: these just stay on the floor
        self.release[self.gone] = 1e9
        # half of it burns away like embers in the first second, so the desk is strewn, not carpeted
        self.ember = np.where(r.rand(n) < 0.5, 0.45 + 0.9 * r.rand(n), 1e9)
        self.emit = np.where(self.ember < 1e8, 0.3 + 0.5 * np.random.RandomState(seed + 1).rand(n), self.emit)          # the ones that burn are the ones that glow

    def _frames(self, ang, settle):
        """Tumble about a random axis in the air, easing onto the nearest axis-aligned rest."""
        R_air = _rot(self.axis, ang)
        R = np.einsum("nij,njk->nik", R_air, self.R0)
        if np.any(settle > 0):
            # blend toward upright (identity up to yaw): simple and stable for cubes
            Rz = _rot(np.tile([0.0, 0.0, 1.0], (self.n, 1)), self.yaw)
            k = settle[:, None, None]
            M = R * (1 - k) + Rz * k
            U, _, Vt = np.linalg.svd(M)
            R = U @ Vt
        return R

    def sample(self, t):
        x = t - C.T_CLEAVE
        fi = min(len(self.P) - 1, max(0.0, x * FPS))
        i0 = int(math.floor(fi))
        i1 = min(len(self.P) - 1, i0 + 1)
        k = fi - i0
        cen = self.P[i0] * (1 - k) + self.P[i1] * k
        ang = self.A[i0] * (1 - k) + self.A[i1] * k
        settle = np.clip((x - self.t_rest + 0.12) / 0.25, 0, 1)
        frm = self._frames(ang, settle)
        size = VOX * (1.0 - np.clip((x - self.ember) / 0.5, 0, 1))
        u = (t - self.release) / C.DREAM_FLY
        fly = u > 0
        if fly.any():
            uu = np.clip(u[fly], 0, 1)
            e = uu ** 2.0
            cen = cen.copy()
            cen[fly] = _stream(self.p_rest[fly], self.q[fly], e, self.phase[fly], self.rad[fly], self.lift[fly])
            spin = _rot(self.axis[fly], self.spin[fly] * e)
            frm[fly] = np.einsum("nij,njk->nik", spin, frm[fly])
            size[fly] = size[fly] * np.where(uu >= 1, 0.0, 1.0 - 0.8 * e ** 1.3)
        return cen, frm, size

    def glow(self, t):
        x = t - C.T_CLEAVE
        hot = 0.14 * math.exp(-2.0 * x) + 2.5 * math.exp(-28.0 * x)          # two frames of white heat, then embers
        dream = win(t, C.DEBRIS_GO - 0.6, C.DEBRIS_GO + 2.5)
        if dream > 0:
            return max(hot, 0.7 * dream), DREAM_BLUE, 0.9 * dream
        return hot, EMBER, 0.95


# =====================================================================================================
# small effects
# =====================================================================================================
class FX(Swarm):
    """Short-lived cubes: landing dust, sword trails, the ward ring, impact stars. Each item is
    (birth, life, p(u) -> (m, 3), size(u) -> scalar factor, colour, emission, count)."""

    def __init__(self, seed=21):
        self.items = []
        r = np.random.RandomState(seed)
        col, emit, slices = [], [], []
        n = 0

        def add(t0, life, fn, m, c, e, size):
            nonlocal n
            self.items.append((t0, life, fn, slice(n, n + m), size))
            col.extend([c] * m)
            emit.extend([e] * m)
            n += m

        def ring(t0, centre, m, reach, life, c=DUST, e=0.0, size=0.5, hop=0.006, r0=0.012, normal=None):
            ang = np.linspace(0, TAU, m, endpoint=False) + r.rand() * TAU
            jit = 0.7 + 0.6 * r.rand(m)
            centre = np.asarray(centre, float)
            if normal is None:
                ax, ay = np.array([1.0, 0, 0]), np.array([0, 1.0, 0])
            else:
                nn = np.asarray(normal, float) / np.linalg.norm(normal)
                ax = _unit(np.cross(nn, [0, 0, 1.0]))
                ay = np.cross(nn, ax)
            dirs = np.cos(ang)[:, None] * ax + np.sin(ang)[:, None] * ay

            def fn(u, centre=centre, dirs=dirs, jit=jit, reach=reach, hop=hop, r0=r0):
                rr = r0 + reach * (1 - (1 - u) ** 2.5) * jit
                p = centre + dirs * rr[:, None]
                p[:, 2] += 4 * hop * u * (1 - u) * jit
                return p
            add(t0, life, fn, m, c, e, size)

        def trail(t_a, t_b, who, bone, cell, m, life, c, e, size):
            a = arr_of(who)
            names = a["names"]
            piv = a["pivot"][names.index(bone)]
            pts = []
            for j in range(m):
                tt = t_a + (t_b - t_a) * j / (m - 1)
                mats = RG.solve(a, C.cast_pose(who, tt, True))
                M = mats[bone]
                pts.append(M[:3, :3] @ ((np.array(cell) + 0.5 - piv) * VOX) + M[:3, 3])
            pts = np.array(pts)
            for j in range(m):
                add(t_a + (t_b - t_a) * j / (m - 1), life, (lambda u, p=pts[j]: p[None, :].copy()), 1, c, e, size)

        # landings
        for who, m, reach in (("wren", 10, 0.035), ("pebble", 12, 0.04), ("hobb", 8, 0.03), ("garra", 12, 0.04)):
            e = C.EMERGE[who]
            ring(e["land"], (e["to"][0], e["to"][1], VOX * 0.3), m, reach, 0.5)
        ring(C.T_SLAM, C.F_SPOT["land"] + (VOX * 0.3,), 40, 0.16, 0.85, size=0.7, hop=0.014, r0=0.05)
        ring(46.45, C.F_SPOT["pounced"] + (VOX * 0.3,), 20, 0.08, 0.5, size=0.55, r0=0.04)
        ring(51.1, C.F_SPOT["kicked"] + (VOX * 0.3,), 18, 0.07, 0.5, size=0.55, r0=0.04)
        ring(C.T_CLEAVE + 0.3, C.W_SPOT["landed"] + (VOX * 0.3,), 14, 0.05, 0.5)
        # sword light
        trail(47.36, 47.56, "wren", "sword", (10, -6, 6), 12, 0.30, GOLD, 9.0, 0.8)
        trail(47.36, 47.56, "wren", "sword", (6, -6, 6), 8, 0.22, GOLD, 6.0, 0.6)
        trail(55.72, 56.0, "wren", "sword", (10, -6, 6), 14, 0.40, GOLD, 12.0, 1.0)
        # the ward: a ring of cyan each time the wolf's jaws meet her guard
        for tp, spot, toward in ((C.T_PARRY1, C.W_SPOT["back"], C.F_SPOT["bite1"]), (C.T_PARRY2, C.W_SPOT["p1"], C.F_SPOT["bite2"])):
            d = np.array([toward[0] - spot[0], toward[1] - spot[1], 0.0])
            d /= np.linalg.norm(d)
            c = np.array([spot[0], spot[1], 0.06]) + d * 0.03
            ring(tp, c, 16, 0.05, 0.42, c=CYAN, e=11.0, size=0.6, hop=0.0, r0=0.012, normal=d)
        # the mule's kick and the cleave
        kp = np.array([-0.165, -0.115, 0.065])
        ring(C.T_KICK, kp, 10, 0.05, 0.3, c=np.array([1.0, 0.9, 0.6]), e=8.0, size=0.6, hop=0.0, normal=(0.4, -0.9, 0.0))
        cp = np.array([C.F_SPOT["strike"][0], C.F_SPOT["strike"][1], 0.075])
        ring(C.T_CLEAVE, cp, 28, 0.17, 0.6, c=GOLD, e=12.0, size=0.8, hop=0.0, r0=0.02, normal=(0.0, 0.0, 1.0))
        t0 = min(i[0] for i in self.items)
        t1 = max(i[0] + i[1] for i in self.items) + 0.05
        super().__init__("fx", t0, t1, np.array(col), np.array(emit))

    def sample(self, t):
        cen = np.zeros((self.n, 3))
        cen[:, 2] = -5.0
        size = np.zeros(self.n)
        for t0, life, fn, sl, sz in self.items:
            if t0 <= t < t0 + life:
                u = (t - t0) / life
                cen[sl] = fn(u)
                size[sl] = VOX * sz * (1 - u) ** 0.8 * min(1.0, u * 12 + 0.3)
        return cen, np.tile(np.eye(3), (self.n, 1, 1)), size


_ALL = None


def all_swarms():
    global _ALL
    if _ALL is None:
        _ALL = [Gather("wren", seed=1), Gather("pebble", seed=2), Gather("hobb", seed=3), Gather("garra", seed=4),
                Gather("wolf", tint=RED, fly=0.34, seed=5), Debris(), FX(),
                Dissolve("garra", 31), Dissolve("hobb", 32), Dissolve("pebble", 33), Dissolve("wren", 34), Bead()]
    return _ALL


def active(t):
    return [s for s in all_swarms() if s.t0 <= t < s.t1]


if __name__ == "__main__":
    for s in all_swarms():
        print(f"{s.name:14s} {s.n:5d} cubes  {s.t0:6.2f} .. {s.t1:6.2f}")
