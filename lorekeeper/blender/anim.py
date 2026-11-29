"""Animation helpers for the choreography: easing, keyed tracks, timed paths, pose blending and the walk
cycles. Pure numpy, every value a function of time, so any frame can be evaluated on its own.
"""
import bisect
import math

import numpy as np

import rig as RG
from rig import I3, rx, ry, rz, swing
from vox import VOX

FPS = 24
TAU = 2 * math.pi


def B(bar, beat=0.0):
    """Film time of a bar (1-based) and beat at 120 BPM in 4/4: a beat is 12 frames, a bar is 2 s."""
    return (bar - 1) * 2.0 + beat * 0.5


def clamp01(u):
    return 0.0 if u < 0 else 1.0 if u > 1 else u


def smooth(u):
    u = clamp01(u)
    return u * u * (3 - 2 * u)


def smoother(u):
    u = clamp01(u)
    return u * u * u * (u * (u * 6 - 15) + 10)


def ease_out(u, p=3):
    u = clamp01(u)
    return 1 - (1 - u) ** p


def ease_in(u, p=3):
    return clamp01(u) ** p


def back_out(u, s=1.7):
    u = clamp01(u) - 1
    return u * u * ((s + 1) * u + s) + 1


def win(t, a, b):
    return clamp01((t - a) / (b - a)) if b > a else float(t >= b)


def lerp(a, b, u):
    return a + (b - a) * u


def bump(t, t0, dur):
    """0 -> 1 -> 0 over dur, peaking in the middle."""
    u = (t - t0) / dur
    return math.sin(math.pi * u) if 0 < u < 1 else 0.0


def spring(t, t0, freq=5.0, damp=6.0):
    """A decaying wobble that starts at 1 at t0 (use as 1 - spring for a settle)."""
    if t < t0:
        return 0.0
    x = t - t0
    return math.exp(-damp * x) * math.cos(TAU * freq * x)


EASES = {"lin": lambda u: clamp01(u), "smooth": smooth, "smoother": smoother, "out": ease_out, "in": ease_in, "back": back_out,
         "hold": lambda u: 0.0 if u < 1 else 1.0}


class Track:
    """Keyed values: [(t, value[, ease])]. The ease names how to arrive at that key from the one before."""

    def __init__(self, keys, default_ease="smooth"):
        self.t = [k[0] for k in keys]
        self.v = [np.asarray(k[1], np.float64) for k in keys]
        self.e = [k[2] if len(k) > 2 else default_ease for k in keys]
        assert all(b >= a for a, b in zip(self.t, self.t[1:])), "track keys out of order"

    def __call__(self, t):
        i = bisect.bisect_right(self.t, t)
        if i == 0:
            return self.v[0]
        if i == len(self.t):
            return self.v[-1]
        t0, t1 = self.t[i - 1], self.t[i]
        u = EASES[self.e[i]]((t - t0) / (t1 - t0)) if t1 > t0 else 1.0
        return self.v[i - 1] + (self.v[i] - self.v[i - 1]) * u


def angle_track(keys, default_ease="smooth"):
    """A Track of angles that always turns the short way between keys."""
    out, prev = [], None
    for k in keys:
        a = k[1]
        if prev is not None:
            while a - prev > math.pi:
                a -= TAU
            while a - prev < -math.pi:
                a += TAU
        prev = a
        out.append((k[0], a) + tuple(k[2:]))
    return Track(out, default_ease)


def face(a, b):
    """Heading (radians) from point a toward point b."""
    return math.atan2(b[1] - a[1], b[0] - a[0])


class Path:
    """A ground position keyed in time, with the distance walked (for foot phase) and optional hops.
    keys: [(t, (x, y)[, ease])]; hops: [(t0, t1, height)] add a parabola in z."""

    def __init__(self, keys, hops=(), z=0.0, default_ease="smooth"):
        self.track = Track([(k[0], (k[1][0], k[1][1])) + tuple(k[2:]) for k in keys], default_ease)
        self.hops = list(hops)
        self.z = z if callable(z) else (lambda t, z=z: z)
        self.t0, self.t1 = keys[0][0], keys[-1][0]
        n = max(2, int((self.t1 - self.t0) * 240) + 1)
        self.ts = np.linspace(self.t0, self.t1, n)
        p = np.array([self.track(t) for t in self.ts])
        self.dist = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])

    def xy(self, t):
        return self.track(t)

    def pos(self, t):
        x, y = self.track(t)
        z = self.z(t)
        for t0, t1, h in self.hops:
            if t0 < t < t1:
                u = (t - t0) / (t1 - t0)
                z += 4 * h * u * (1 - u)
        return np.array([x, y, z])

    def walked(self, t):
        return float(np.interp(t, self.ts, self.dist))

    def speed(self, t, dt=1 / 48):
        return (self.walked(t + dt) - self.walked(t - dt)) / (2 * dt)

    def vel(self, t, dt=1 / 48):
        return (self.pos(t + dt) - self.pos(t - dt)) / (2 * dt)

    def airborne(self, t):
        return any(t0 < t < t1 for t0, t1, _ in self.hops)


# ---- poses ----------------------------------------------------------------------------------------------
def blend(A, B_, u):
    """Blend two bone dicts {name: 3x3}."""
    if u <= 0:
        return dict(A)
    if u >= 1:
        return dict(B_)
    out = {}
    for n in set(A) | set(B_):
        out[n] = RG.slerp_R(A.get(n, I3), B_.get(n, I3), u)
    return out


def over(base, layer, w=1.0):
    """Apply `layer` rotations on top of `base` with weight w."""
    out = dict(base)
    for n, R in layer.items():
        R = RG.slerp_R(I3, R, w) if w < 1 else R
        out[n] = R @ out.get(n, I3)
    return out


class PoseTrack:
    """Key poses in time: [(t, bones dict[, ease])], blended bone by bone."""

    def __init__(self, keys, default_ease="smooth"):
        self.t = [k[0] for k in keys]
        self.p = [k[1] for k in keys]
        self.e = [k[2] if len(k) > 2 else default_ease for k in keys]
        assert all(b >= a for a, b in zip(self.t, self.t[1:])), "pose keys out of order"

    def __call__(self, t):
        i = bisect.bisect_right(self.t, t)
        if i == 0:
            return dict(self.p[0])
        if i == len(self.t):
            return dict(self.p[-1])
        t0, t1 = self.t[i - 1], self.t[i]
        u = EASES[self.e[i]]((t - t0) / (t1 - t0)) if t1 > t0 else 1.0
        if self.e[i] == "back":
            u = min(u, 1.25)
            return blend_extrap(self.p[i - 1], self.p[i], u)
        return blend(self.p[i - 1], self.p[i], u)


def blend_extrap(A, B_, u):
    if u <= 1:
        return blend(A, B_, u)
    out = {}
    for n in set(A) | set(B_):
        a, b = A.get(n, I3), B_.get(n, I3)
        d = RG.slerp_R(I3, b @ a.T, u - 1.0)       # a little past the target
        out[n] = d @ b
    return out


# ---- cycles ---------------------------------------------------------------------------------------------
def biped_walk(phase, amp=0.6, arms=0.7, twist=0.08):
    s = math.sin(phase)
    return {"leg.L": swing(amp * s), "leg.R": swing(-amp * s), "arm.L": swing(-amp * arms * s), "arm.R": swing(amp * arms * s),
            "chest": rz(twist * s), "head": rz(-twist * s)}


def biped_bob(phase, height=0.5):
    """Root lift in metres for a walk: up at mid-stance, twice per cycle."""
    return abs(math.sin(phase)) * height * VOX


def quad_trot(phase, amp=0.45, shin=True, gallop=0.0):
    """Diagonal pairs for a walk or trot; gallop (0..1) brings the front pair and the back pair together."""
    out = {}
    for name, off in (("FL", 0.0), ("BR", 0.0 + gallop * 1.9), ("FR", math.pi * (1 - gallop)), ("BL", math.pi * (1 - gallop) + gallop * 1.9)):
        a = amp * math.sin(phase + off)
        out["leg." + name] = swing(a)
        if shin:
            lift = max(0.0, math.cos(phase + off))
            out["shin." + name] = swing(-0.9 * amp * lift - 0.25 * a)
    out["tail"] = rz(0.18 * math.sin(phase * 0.5))
    out["head"] = ry(0.05 * math.sin(phase * 2))
    return out


def breathe(t, rate=0.5, amp=0.035, seed=0.0):
    return {"chest": ry(amp * math.sin(TAU * rate * t + seed)), "head": ry(-amp * 0.6 * math.sin(TAU * rate * t + seed + 0.6))}
