"""The film as functions of time: where every character is and how it is posed, the camera, the lights
and the events the sound is built from. Pure numpy (no bpy). Times are film seconds; the music is 120 BPM,
so B(bar, beat) puts things on the grid (a beat is 12 frames).

    cast_pose(name, t) -> pose dict for rig.solve, or None while that character is not on stage
    camera(t)          -> dict(pos, look, lens, fstop, focus, roll)
    lights(t)          -> dict of light energies and colours
    EVENTS             -> [(time, name, world position)] for sound and effects
"""
import math

import numpy as np

import stage as S
from anim import (B, FPS, TAU, Path, PoseTrack, Track, angle_track, back_out, biped_bob, biped_walk, blend, breathe, bump, clamp01,
                  ease_in, ease_out, face, lerp, over, quad_trot, smooth, smoother, spring, win)
from rig import I3, heading, lift, quat_to_R, rx, ry, rz, slerp_R, swing
from vox import VOX

DUR = 90.0
F_END = int(DUR * FPS)


def frame_time(f):
    return (f - 1) / FPS


# =====================================================================================================
# the beats of the story
# =====================================================================================================
T_TYPE0, T_ENTER, T_NARR = 9.0, B(8), B(8, 3)            # typing starts, Enter, the narration lands (14.0, 15.5)
T_WAKE = B(10)                                           # 18.0 the names start to glow
T_ORBIT1 = B(13)                                         # 24.0
T_DRAW = B(14)                                           # 26.0 Wren draws her sword
T_MARCH = B(17)                                          # 32.0
T_HALT = B(20)                                           # 38.0
T_WOLF = B(21)                                           # 40.0 the word "wolf" burns
T_SLAM = B(22)                                           # 42.0 the wolf lands on the desk
T_STAND = B(23)                                          # 44.0
T_POUNCE = B(24)                                         # 46.0
T_FLASH = B(24, 2)                                       # 47.0 Hobb's lantern
T_SLASH = B(24, 3)                                       # 47.5
T_PARRY1, T_PARRY2 = B(25, 1), B(25, 3)                  # 48.5, 49.5
T_KNEEL = B(26)                                          # 50.0
T_KICK = B(26, 1)                                        # 50.5 Pebble
T_LEAP = B(27)                                           # 52.0 both leap; time slows
T_SLOW0, T_SLOW1 = 52.5, 55.5
T_CLEAVE = B(29)                                         # 56.0
T_VICTORY = B(30)                                        # 58.0
T_CALM = B(31)                                           # 60.0
T_DREAM = B(34)                                          # 66.0 the Dream button is pressed
T_CURSOR = B(33, 2)                                      # 65.0 cut to the screen: the cursor reaches for Dream
T_BEAD = B(41)                                           # 80.0 the last voxel goes home
T_TITLE = B(43)                                          # 84.0

# the leap: 0 at take-off, 1 at the cleave, crawling through the middle while the camera orbits
LEAP_U = Track([(T_LEAP, 0.0), (T_SLOW0, 0.42, "out"), (T_SLOW1, 0.60, "lin"), (T_CLEAVE, 1.0, "in")])


# =====================================================================================================
# coming out of the screen
# =====================================================================================================
def screen_frame(axis, face_left=False):
    """Root rotation of a character standing flat on the display. axis 'x': front view (its depth is squashed);
    axis 'y': side view (its width is squashed)."""
    _, right, up, n = S.lid_axes()
    if axis == "x":
        return np.stack([n, right, up], 1)
    if face_left:
        return np.stack([-right, n, up], 1)
    return np.stack([right, -n, up], 1)


FLAT = 0.035      # how thin a character is while it is still a sprite on the glass

# src: the name on the captured page (CSS px: x, y, w, h) its pixels lift from; uv: where its feet stand on the screen
EMERGE = {
    "wren": dict(src=(836, 116, 52, 28), uv=(0.715, 0.80), axis="x", t0=T_WAKE, flat=19.25, pop=19.5, jump=20.0, land=20.75,
                 to=(-0.02, -0.17), th=-2.1, arc=0.07, flip=1),
    "pebble": dict(src=(513, 229, 56, 22), uv=(0.33, 0.76), axis="y", t0=19.5, flat=20.75, pop=21.0, jump=21.5, land=22.25,
                   to=(-0.15, -0.125), th=-1.75, arc=0.06, flip=0),
    "hobb": dict(src=(305, 129, 34, 16), uv=(0.20, 0.50), axis="x", t0=20.5, flat=21.75, pop=22.0, jump=22.5, land=23.25,
                 to=(0.085, -0.22), th=-1.9, arc=0.08, flip=1),
    "garra": dict(src=(836, 685, 34, 18), uv=(0.875, 0.93), axis="x", t0=20.75, flat=22.0, pop=22.25, jump=22.75, land=23.5,
                  to=(0.175, -0.15), th=-2.0, arc=0.05, flip=0),
    "wolf": dict(src=(478, 397, 34, 22), uv=(0.46, 0.84), axis="y", left=True, t0=T_WOLF, flat=40.75, pop=41.0, jump=41.25, land=T_SLAM,
                 to=(-0.02, -0.18), th=math.pi, arc=0.11, flip=0),
}


def emerge_root(name, t):
    """Root (loc, rot, scale) from the flat sprite on the glass to the landing, or None when not in that phase."""
    e = EMERGE[name]
    if t < e["flat"] or t > e["land"] + 0.5:
        return None
    Rs = screen_frame(e["axis"], e.get("left", False))
    _, right, up, n = S.lid_axes()
    k = 0 if e["axis"] == "x" else 1
    inflate = back_out(win(t, e["pop"], e["pop"] + 0.28), 2.2)
    thin = lerp(FLAT, 1.0, inflate)
    scale = [1.0, 1.0, 1.0]
    scale[k] = thin
    p_screen = S.screen_point(e["uv"][0], e["uv"][1], lift=0.0016 + 0.022 * clamp01(inflate))
    if t < e["jump"]:
        crouch = bump(t, e["jump"] - 0.22, 0.24) * 0.16            # gather itself before the jump
        scale[2] *= 1.0 - crouch
        return p_screen, Rs, tuple(scale)
    Rt = heading(e["th"])
    u = win(t, e["jump"], e["land"])
    if u < 1.0:
        a = p_screen
        b = np.array([e["to"][0], e["to"][1], 0.0])
        p = lerp(a, b, u ** 0.9)
        p[2] = lerp(a[2], 0.0, u * u) + 4 * e["arc"] * u * (1 - u)
        R = slerp_R(Rs, Rt, smooth(u * 1.15))
        if e["flip"]:
            R = R @ ry(-TAU * smoother(u))                     # a forward somersault on the way down
        st = 1.0 + 0.12 * math.sin(math.pi * u)
        return p, R, (1 / math.sqrt(st), 1 / math.sqrt(st), st)
    x = t - e["land"]
    sq = 0.26 * math.exp(-9 * x) * math.cos(TAU * 3.2 * x)        # squash on landing, then settle
    return np.array([e["to"][0], e["to"][1], 0.0]), Rt, (1 + sq * 0.5, 1 + sq * 0.5, 1 - sq)


GLOW_SPRITE = 0.6          # emission strength of a character while it is still a sprite on the glass
GLOW_FLOAT = 0.3          # ... and once it floats, before it comes apart


def glow(name, t):
    """Extra light in a character's own colours: bright while it is a sprite on the glass, gone after it lands."""
    e = EMERGE[name]
    g = GLOW_SPRITE * (1 - win(t, e["pop"], e["land"])) if t >= e["flat"] - 0.01 else 0.0
    d = DREAM.get(name)
    if d and t > d["lift"]:
        g = max(g, GLOW_FLOAT * win(t, d["lift"], d["go"]))
    return g


# the dream: each character floats up, then comes apart and streams home
DREAM = {
    "garra": dict(lift=66.8, go=69.0),
    "hobb": dict(lift=67.6, go=70.0),
    "pebble": dict(lift=68.4, go=71.0),
    "wren": dict(lift=70.0, go=73.5),
}
DREAM_SPAN = 2.6          # seconds over which a character's cubes peel away
DREAM_FLY = 2.3           # seconds each cube takes to reach the screen
DEBRIS_GO = 67.0          # the wolf's scattered cubes start to rise


def dream_root(name, t, loc, rot):
    d = DREAM[name]
    if t < d["lift"]:
        return loc, rot
    u = smooth(win(t, d["lift"], d["go"]))
    x = t - d["lift"]
    loc = np.array(loc, float) + np.array([0, 0, 0.034 * u + 0.004 * math.sin(1.7 * x) * u])
    return loc, rot @ rz(0.35 * u * math.sin(0.6 * x) + 0.25 * u) @ ry(-0.10 * u)


# =====================================================================================================
# WREN
# =====================================================================================================
WP = {
    "idle": {"arm.R": swing(0.10), "sword": ry(1.95), "arm.L": swing(-0.05)},
    "sprite": {"arm.R": rx(-1.15), "sword": ry(math.pi / 2), "arm.L": rx(0.25)},
    "draw": {"arm.R": swing(2.5) @ rx(-0.2), "sword": ry(1.3), "arm.L": swing(-0.3), "chest": ry(-0.12), "head": ry(-0.3)},
    "ready": {"leg.L": swing(0.50), "leg.R": swing(-0.42), "chest": ry(0.16), "head": ry(-0.10), "arm.R": rx(-0.75) @ swing(0.95),
              "sword": ry(0.25), "arm.L": swing(-0.5) @ rx(0.3), "cape": ry(0.2), "cape2": ry(0.15)},
    "windup": {"leg.L": swing(0.7), "leg.R": swing(-0.6), "chest": rz(0.55) @ ry(-0.15), "head": rz(-0.4), "arm.R": swing(2.7),
               "sword": ry(0.9), "arm.L": swing(0.9), "cape": ry(0.5), "cape2": ry(0.4)},
    "slash": {"leg.L": swing(0.85), "leg.R": swing(-0.75), "chest": rz(-0.65) @ ry(0.38), "head": rz(0.45), "arm.R": rx(0.5) @ swing(0.35),
              "sword": ry(1.2), "arm.L": swing(-1.1), "cape": ry(0.9), "cape2": ry(0.5)},
    "parry": {"leg.L": swing(-0.35), "leg.R": swing(0.55), "chest": ry(-0.14), "arm.R": swing(1.55), "sword": rx(1.25) @ ry(0.2),
              "arm.L": swing(1.35) @ rx(-0.35), "head": ry(0.1), "cape": ry(0.1)},
    "kneel": {"leg.L": swing(1.45), "leg.R": swing(-1.0), "chest": ry(0.42), "head": ry(0.28), "arm.R": swing(0.55), "sword": ry(1.25),
              "arm.L": swing(0.25) @ rx(0.3), "cape": ry(0.05)},
    "run": {"chest": ry(0.30), "head": ry(-0.2), "arm.R": swing(-0.7) @ rx(-0.4), "sword": ry(1.7), "cape": ry(0.95), "cape2": ry(0.5)},
    "leap": {"leg.L": swing(1.15), "leg.R": swing(-0.75), "chest": ry(-0.32), "head": ry(0.12), "arm.R": swing(2.95) @ rx(0.25),
             "arm.L": swing(2.95) @ rx(-0.25), "sword": ry(1.1), "cape": ry(1.0), "cape2": ry(0.45)},
    "cleave": {"leg.L": swing(0.35), "leg.R": swing(-1.05), "chest": ry(0.62), "head": ry(-0.2), "arm.R": swing(0.55) @ rx(0.3),
               "arm.L": swing(0.55) @ rx(-0.3), "sword": ry(1.9), "cape": ry(1.35), "cape2": ry(0.5)},
    "landed": {"leg.L": swing(1.2), "leg.R": swing(-1.1), "chest": ry(0.5), "head": ry(-0.1), "arm.R": rx(-1.15) @ swing(0.2),
               "sword": ry(1.2), "arm.L": swing(0.5) @ rx(0.5), "cape": ry(0.3)},
    "victory": {"leg.L": swing(0.2), "leg.R": swing(-0.2), "chest": ry(-0.16), "head": ry(-0.42), "arm.R": swing(3.02), "sword": ry(1.5),
                "arm.L": swing(-0.25) @ rx(0.35), "cape": ry(0.3), "cape2": ry(0.2)},
    "lookup": {"head": ry(-0.5), "chest": ry(-0.1), "arm.R": swing(0.10), "sword": ry(1.95), "arm.L": swing(-0.05)},
    "float": {"head": ry(-0.55), "chest": ry(-0.2), "arm.R": rx(-0.7), "sword": ry(1.6), "arm.L": rx(0.7), "leg.L": swing(0.18), "leg.R": swing(-0.1),
              "cape": ry(0.6), "cape2": ry(0.4)},
}

_w_land = EMERGE["wren"]["to"]
W_SPOT = dict(stand=(-0.24, -0.18), dodge=(-0.17, -0.075), slash=(-0.215, -0.135), back=(-0.12, -0.10), p1=(-0.06, -0.10),
              knee=(0.02, -0.105), takeoff=(-0.01, -0.13), strike=(-0.115, -0.20), landed=(-0.157, -0.228), halt=(-0.43, -0.18))
F_SPOT = dict(land=(-0.02, -0.18), crouch=(-0.01, -0.19), pounced=(-0.27, -0.20), skid=(-0.31, -0.21), bite1=(-0.25, -0.18),
              bite2=(-0.19, -0.15), rear=(-0.17, -0.145), kicked=(-0.22, -0.27), strike=(-0.135, -0.215))
STRIKE_Z = 0.078          # Wren's height at the cleave

WREN_PATH = Path([
    (20.75, _w_land), (T_MARCH + 1.2, _w_land), (T_HALT + 0.2, W_SPOT["halt"], "lin"),
    (42.4, W_SPOT["halt"]), (43.9, W_SPOT["stand"]), (45.0, (-0.245, -0.14)), (45.8, (-0.24, -0.185)),
    (45.95, (-0.24, -0.185)), (46.4, W_SPOT["dodge"], "out"), (47.15, W_SPOT["dodge"]), (47.5, W_SPOT["slash"], "in"),
    (47.62, W_SPOT["slash"]), (48.0, W_SPOT["back"], "out"), (48.5, W_SPOT["back"]), (48.9, W_SPOT["p1"], "out"),
    (49.5, W_SPOT["p1"]), (49.95, W_SPOT["knee"], "out"), (51.45, W_SPOT["knee"]), (T_LEAP, W_SPOT["takeoff"], "in"),
], hops=[(45.95, 46.4, 0.03), (47.62, 47.8, 0.012), (47.82, 48.0, 0.010)])

WREN_HEAD = angle_track([
    (20.75, EMERGE["wren"]["th"]), (21.6, -2.6), (23.0, -1.2), (T_ORBIT1, -1.6), (27.5, -1.6), (29.5, -2.5), (31.2, -2.9),
    (T_MARCH + 1.0, math.pi), (T_HALT, math.pi), (40.6, math.pi), (41.6, 0.25, "out"), (42.4, 0.0), (45.95, 0.0),
    (46.4, face(W_SPOT["dodge"], F_SPOT["skid"]), "out"), (47.15, face(W_SPOT["dodge"], F_SPOT["skid"])),
    (47.5, face(W_SPOT["slash"], (-0.26, -0.19))), (48.0, face(W_SPOT["back"], F_SPOT["skid"])), (49.5, face(W_SPOT["p1"], F_SPOT["bite2"])),
    (50.0, face(W_SPOT["knee"], F_SPOT["rear"])), (51.0, face(W_SPOT["knee"], F_SPOT["kicked"])), (T_LEAP, face(W_SPOT["takeoff"], W_SPOT["strike"])),
])

WREN_POSE = PoseTrack([
    (20.75, WP["idle"]), (T_DRAW - 0.5, WP["idle"]), (T_DRAW, WP["draw"], "back"), (T_DRAW + 1.3, WP["draw"]), (T_DRAW + 2.0, WP["idle"]),
    (41.3, WP["idle"]), (41.9, WP["ready"], "out"), (45.9, WP["ready"]), (46.15, WP["parry"]), (46.5, WP["ready"]),
    (47.15, WP["ready"]), (47.36, WP["windup"], "out"), (47.5, WP["slash"], "in"), (47.7, WP["slash"]), (48.0, WP["ready"]),
    (48.32, WP["ready"]), (48.5, WP["parry"], "out"), (48.95, WP["ready"]), (49.32, WP["ready"]), (49.5, WP["parry"], "out"),
    (49.75, WP["parry"]), (50.05, WP["kneel"]), (50.9, WP["kneel"]), (51.4, WP["ready"]), (51.6, WP["run"]), (51.9, WP["run"]),
])


def wren(t, ghost=False):
    e = emerge_root("wren", t)
    if t < EMERGE["wren"]["flat"]:
        return None
    if t >= DREAM["wren"]["go"] and not ghost:
        return None
    if e is not None and t < EMERGE["wren"]["land"]:
        loc, rot, scale = e
        u = win(t, EMERGE["wren"]["jump"] - 0.2, EMERGE["wren"]["land"])
        tuck = math.sin(math.pi * u)
        bones = blend(WP["sprite"], WP["idle"], smooth(u))
        bones = over(bones, {"leg.L": swing(0.9 * tuck), "leg.R": swing(0.6 * tuck), "cape": ry(0.9 * tuck), "cape2": ry(0.5 * tuck)})
        return {"loc": loc, "rot": rot, "scale": scale, "bones": bones}
    scale = (1.0, 1.0, 1.0)
    if t < T_LEAP:
        p = WREN_PATH.pos(t)
        th = float(WREN_HEAD(t))
        bones = WREN_POSE(t)
        sp = WREN_PATH.speed(t)
        w = clamp01(sp / 0.035) * (0.0 if WREN_PATH.airborne(t) else 1.0)
        back = t > 47.6 and t < 50.0                       # these moves are backward steps: smaller, quicker
        ph = TAU * WREN_PATH.walked(t) / (0.030 if back else 0.050)
        if w > 0:
            bones = over(bones, biped_walk(ph, 0.35 if back else 0.62, arms=0.0 if t > 41 else 0.7), w)
            p[2] += biped_bob(ph) * w
        # the cape trails behind when she moves
        bones = over(bones, {"cape": ry(min(1.1, sp * 9.0)), "cape2": ry(min(0.6, sp * 5.0))})
        if t < 41.0:
            bones = over(bones, breathe(t, 0.45, 0.03))
            # glance about: at Pebble landing, at the others, up at the lamp
            look = 0.5 * bump(t, 21.3, 1.4) - 0.6 * bump(t, 22.9, 1.6) + 0.35 * math.sin(0.9 * t) * win(t, 27.5, 28.5) * (1 - win(t, 31, 32))
            bones = over(bones, {"head": rz(look)})
            if T_HALT < t < 40.6:
                bones = over(bones, {"head": ry(-0.35 * smooth(win(t, 38.2, 39.0)))})        # looking up at the "trees"
        if e is not None:
            scale = e[2]
        if 42.0 < t < 42.4:                                # startled by the slam
            p[2] += 0.012 * bump(t, 42.02, 0.3)
        if 50.0 < t < 51.3:
            p[2] -= 2.4 * VOX * smooth(win(t, 49.9, 50.1)) * (1 - smooth(win(t, 50.95, 51.35)))
        for tc in (T_PARRY1, T_PARRY2):                    # shudder under each blow
            p[0] += 0.0015 * spring(t, tc, 14, 16) * (1 if t >= tc else 0)
        return {"loc": p, "rot": heading(th), "scale": scale, "bones": bones}
    if t < T_CLEAVE:
        u = float(LEAP_U(t))
        a, b = np.array(W_SPOT["takeoff"]), np.array(W_SPOT["strike"])
        xy = lerp(a, b, u)
        z = 4 * 0.105 * u * (1 - u) + STRIKE_Z * u * u
        th = face(W_SPOT["takeoff"], W_SPOT["strike"])
        bones = blend(WP["run"], WP["leap"], smooth(win(u, 0.0, 0.3)))
        bones = blend(bones, WP["cleave"], ease_in(win(u, 0.82, 1.0), 2))
        pitch = -0.35 * math.sin(math.pi * min(1.0, u * 1.15)) + 0.45 * win(u, 0.8, 1.0)
        drift = 0.03 * math.sin(2.1 * (t - T_SLOW0)) * win(t, T_SLOW0, T_SLOW0 + 0.4) * (1 - win(t, T_SLOW1 - 0.3, T_SLOW1))
        bones = over(bones, {"cape2": ry(drift * 4), "cape": ry(drift * 2)})
        return {"loc": (xy[0], xy[1], z), "rot": heading(th) @ ry(pitch), "scale": scale, "bones": bones}
    # after the cleave
    x = t - T_CLEAVE
    th0 = face(W_SPOT["takeoff"], W_SPOT["strike"])
    if x < 0.3:
        u = x / 0.3
        xy = lerp(np.array(W_SPOT["strike"]), np.array(W_SPOT["landed"]), u)
        return {"loc": (xy[0], xy[1], STRIKE_Z * (1 - u * u)), "rot": heading(th0) @ ry(0.45 * (1 - u)), "scale": scale,
                "bones": blend(WP["cleave"], WP["landed"], smooth(u))}
    sq = 0.22 * math.exp(-8 * (x - 0.3)) * math.cos(TAU * 3 * (x - 0.3))
    slide = 0.018 * ease_out(win(x, 0.3, 0.9))
    d = np.array([math.cos(th0), math.sin(th0)])
    xy = np.array(W_SPOT["landed"]) + d * slide
    pose = PoseTrack([(T_CLEAVE + 0.3, WP["landed"]), (57.2, WP["landed"]), (T_VICTORY, WP["victory"], "back"), (61.0, WP["victory"]),
                      (62.0, WP["idle"]), (64.0, WP["idle"]), (65.0, WP["lookup"]), (DREAM["wren"]["lift"], WP["lookup"]),
                      (DREAM["wren"]["lift"] + 2.0, WP["float"])])(t)
    crouch = 2.2 * VOX * (1 - smooth(win(t, 57.2, 57.9)))
    th = float(angle_track([(T_CLEAVE, th0), (57.2, th0), (T_VICTORY, -1.75), (61.0, -1.75), (62.5, -2.6), (64.0, -2.6),
                            (65.2, face(W_SPOT["landed"], (0.11, 0.27)))])(t))
    if 58.0 < t < 66.0:
        pose = over(pose, breathe(t, 0.5, 0.03))
    loc, rot = dream_root("wren", t, (xy[0], xy[1], -crouch), heading(th))
    return {"loc": loc, "rot": rot, "scale": (1 + sq * 0.5, 1 + sq * 0.5, 1 - sq), "bones": pose}


# =====================================================================================================
# THE WOLF
# =====================================================================================================
def _legs(fl, sfl, fr, sfr, bl, sbl, br, sbr):
    return {"leg.FL": swing(fl), "shin.FL": swing(sfl), "leg.FR": swing(fr), "shin.FR": swing(sfr),
            "leg.BL": swing(bl), "shin.BL": swing(sbl), "leg.BR": swing(br), "shin.BR": swing(sbr)}


FP = {
    "stand": {"jaw": ry(0.12), "tail": ry(0.25), "tail2": ry(0.2)},
    "sprite": {"jaw": ry(0.45), "tail": ry(0.5), "tail2": ry(0.35), "head": ry(-0.1), **_legs(0.5, -0.4, 0.2, -0.2, -0.3, 0.4, -0.1, 0.2)},
    "fly": {"jaw": ry(0.6), "head": ry(-0.15), "tail": ry(0.1), "tail2": ry(-0.2), **_legs(1.15, -0.35, 0.95, -0.25, -1.0, 0.45, -0.85, 0.35)},
    "howl": {"chest": ry(-0.22), "head": ry(-0.75), "jaw": ry(0.55), "tail": ry(0.6), "tail2": ry(0.4), **_legs(0.15, -0.1, 0.1, -0.1, -0.2, 0.25, -0.15, 0.2)},
    "prowl": {"chest": ry(0.12), "head": ry(0.20), "jaw": ry(0.32), "tail": ry(0.45), "tail2": ry(0.3), **_legs(0.25, -0.3, 0.1, -0.15, -0.2, 0.3, -0.1, 0.2)},
    "crouch": {"chest": ry(0.2), "head": ry(-0.05), "jaw": ry(0.2), "tail": ry(-0.2), "tail2": ry(-0.3), **_legs(0.75, -1.35, 0.7, -1.3, 0.55, -1.25, 0.6, -1.3)},
    "bite": {"chest": ry(0.18), "head": ry(0.25), "jaw": ry(0.0), "tail": ry(0.5), "tail2": ry(0.2), **_legs(0.7, -0.3, 0.5, -0.2, -0.6, 0.5, -0.45, 0.4)},
    "gape": {"chest": ry(0.05), "head": ry(-0.25), "jaw": ry(0.85), "tail": ry(0.5), "tail2": ry(0.3), **_legs(0.3, -0.5, 0.2, -0.4, -0.3, 0.3, -0.2, 0.3)},
    "recoil": {"chest": ry(-0.25), "head": ry(-0.55) @ rz(0.5), "jaw": ry(0.7), "tail": ry(-0.3), "tail2": ry(-0.4), **_legs(-0.3, -0.2, -0.45, -0.1, 0.35, -0.3, 0.2, -0.2)},
    "flinch": {"chest": ry(-0.1), "head": ry(-0.35) @ rz(-0.8), "jaw": ry(0.25), "tail": ry(0.0), **_legs(-0.15, -0.2, -0.25, -0.1, 0.1, -0.2, 0.05, -0.1)},
    "rear": {"chest": ry(-0.35), "head": ry(-0.2), "jaw": ry(0.8), "tail": ry(0.9), "tail2": ry(0.3), **_legs(1.0, -1.2, 0.7, -1.0, 0.3, 0.2, 0.2, 0.25)},
    "tumble": {"chest": ry(0.2), "head": ry(0.5), "jaw": ry(0.5), "tail": ry(-0.5), **_legs(0.9, -1.2, -0.6, -0.5, 0.8, -1.0, -0.7, -0.3)},
    "dazed": {"chest": ry(0.15), "head": ry(0.35), "jaw": ry(0.3), "tail": ry(-0.4), "tail2": ry(-0.3), **_legs(0.3, -0.5, 0.2, -0.4, 0.2, -0.4, 0.3, -0.5)},
}

WOLF_PATH = Path([
    (T_SLAM, F_SPOT["land"]), (T_STAND, F_SPOT["land"]), (45.0, (0.0, -0.13)), (45.6, F_SPOT["crouch"]), (T_POUNCE, F_SPOT["crouch"]),
    (46.45, F_SPOT["pounced"], "lin"), (46.95, F_SPOT["skid"], "out"), (48.28, F_SPOT["skid"]), (48.5, F_SPOT["bite1"], "in"),
    (48.75, (-0.262, -0.186), "out"), (49.25, (-0.262, -0.186)), (49.5, F_SPOT["bite2"], "in"), (50.0, F_SPOT["rear"]),
    (T_KICK, F_SPOT["rear"]), (51.15, F_SPOT["kicked"], "out"), (T_LEAP, F_SPOT["kicked"]),
], hops=[(T_POUNCE, 46.45, 0.07), (T_KICK, 50.95, 0.035)])

_f_turn = face(F_SPOT["skid"], W_SPOT["back"])
WOLF_HEAD = angle_track([
    (T_SLAM, math.pi), (T_STAND, math.pi), (45.0, math.pi - 0.2), (45.6, math.pi + 0.05), (46.95, math.pi + 0.08), (47.52, math.pi + 0.08),
    (47.98, _f_turn, "out"), (49.5, face(F_SPOT["bite2"], W_SPOT["knee"])), (T_KICK, face(F_SPOT["rear"], W_SPOT["knee"])),
    (51.15, face(F_SPOT["rear"], W_SPOT["knee"]) - 0.7), (51.6, face(F_SPOT["rear"], W_SPOT["knee"]) - 0.7),
    (T_LEAP, face(F_SPOT["kicked"], F_SPOT["strike"])),
])

WOLF_POSE = PoseTrack([
    (T_SLAM, FP["crouch"]), (42.25, FP["crouch"]), (42.7, FP["howl"], "back"), (43.5, FP["howl"]), (T_STAND, FP["prowl"]), (45.45, FP["prowl"]),
    (45.85, FP["crouch"]), (T_POUNCE, FP["crouch"]), (46.12, FP["fly"], "out"), (46.4, FP["fly"]), (46.55, FP["crouch"]), (46.95, FP["prowl"]),
    (47.0, FP["prowl"]), (47.12, FP["flinch"], "out"), (47.45, FP["flinch"]), (47.56, FP["recoil"], "out"), (47.95, FP["prowl"]),
    (48.25, FP["gape"]), (48.5, FP["bite"], "in"), (48.7, FP["bite"]), (49.0, FP["prowl"]), (49.25, FP["gape"]), (49.5, FP["bite"], "in"),
    (49.7, FP["bite"]), (50.1, FP["rear"], "out"), (T_KICK, FP["rear"]), (50.62, FP["tumble"], "out"), (51.05, FP["tumble"]),
    (51.3, FP["dazed"]), (51.7, FP["dazed"]), (51.95, FP["crouch"]),
])


def wolf(t, ghost=False):
    e = emerge_root("wolf", t)
    if t < EMERGE["wolf"]["flat"] or (t >= T_CLEAVE and not ghost):
        return None
    if t < T_SLAM:
        loc, rot, scale = e
        u = win(t, EMERGE["wolf"]["jump"] - 0.15, T_SLAM)
        bones = blend(FP["sprite"], FP["fly"], smooth(u * 2.5))
        bones = blend(bones, FP["crouch"], ease_in(win(u, 0.82, 1.0)))
        if t >= EMERGE["wolf"]["jump"]:
            rot = rot @ ry(-0.35 * math.sin(math.pi * win(t, EMERGE["wolf"]["jump"], T_SLAM)))
        return {"loc": loc, "rot": rot, "scale": scale, "bones": bones}
    if t < T_LEAP:
        p = WOLF_PATH.pos(t)
        th = float(WOLF_HEAD(t))
        bones = WOLF_POSE(t)
        sp = WOLF_PATH.speed(t)
        pace = T_STAND < t < 45.45 or 47.56 < t < 47.98
        if pace:
            ph = TAU * WOLF_PATH.walked(t) / 0.085 + (9.0 * (t - 47.56) if t > 47 else 0.0)
            bones = over(bones, quad_trot(ph, 0.4), 0.9)
            p[2] += abs(math.sin(ph)) * 0.6 * VOX
        scale = e[2] if e is not None else (1.0, 1.0, 1.0)
        rot = heading(th)
        drop = 0.0
        if t < 42.3 or 45.45 < t < T_POUNCE or 46.45 < t < 46.8 or t > 51.75:
            drop = 3.2 * VOX                                   # crouched low
            if t < 42.3:
                drop *= 1 - smooth(win(t, 42.1, 42.3))
            elif t < T_POUNCE:
                drop *= smooth(win(t, 45.45, 45.85))
            elif t < 46.8:
                drop *= 1 - smooth(win(t, 46.5, 46.8))
            else:
                drop *= smooth(win(t, 51.75, 51.95))
        if T_POUNCE < t < 46.45:
            rot = rot @ ry(-0.30 * math.cos(math.pi * win(t, T_POUNCE, 46.45)))
        if 49.9 < t <= T_KICK:
            up = smooth(win(t, 49.95, 50.25))
            rot = rot @ ry(-0.55 * up)
            p[2] += 0.02 * up
        if T_KICK < t < 51.15:                                # bowled over by the mule
            u = ease_out(win(t, T_KICK, 51.1), 2)
            rot = rot @ rx(-TAU * u)
            p[2] += 0.028 * math.sin(math.pi * u)
        if 51.15 < t < 51.75:
            bones = over(bones, {"head": rz(0.45 * math.sin(26 * (t - 51.15)) * (1 - win(t, 51.15, 51.75)))})   # shaking it off
        if 42.3 < t < T_STAND:
            bones = over(bones, {"jaw": ry(0.08 * math.sin(40 * t) * win(t, 42.5, 42.7) * (1 - win(t, 43.3, 43.6)))})  # the howl trembles
        bones = over(bones, {"tail2": rz(0.25 * math.sin(3.1 * t))})
        p[2] -= drop
        return {"loc": p, "rot": rot, "scale": scale, "bones": bones}
    u = float(LEAP_U(t))
    a, b = np.array(F_SPOT["kicked"]), np.array(F_SPOT["strike"])
    xy = lerp(a, b, u)
    z = 4 * 0.072 * u * (1 - u) + 0.040 * u * u
    th = face(F_SPOT["kicked"], F_SPOT["strike"])
    bones = blend(FP["crouch"], FP["fly"], smooth(win(u, 0.0, 0.25)))
    bones = over(bones, {"jaw": ry(0.25 * win(u, 0.3, 0.9)), "head": ry(-0.35 * win(u, 0.3, 0.9)), "tail2": rz(0.2 * math.sin(2.3 * t))})
    return {"loc": (xy[0], xy[1], z), "rot": heading(th) @ ry(-0.55 * math.sin(math.pi * min(1.0, u * 1.1)) - 0.12),
            "scale": (1.0, 1.0, 1.0), "bones": bones}


# =====================================================================================================
# PEBBLE
# =====================================================================================================
PP = {
    "idle": {},
    "sprite": {"neck": ry(-0.15), "ears": ry(0.2), "leg.FL": swing(0.3), "leg.BR": swing(-0.25)},
    "rear": {"body": ry(-0.62), "leg.BL": swing(-0.6), "leg.BR": swing(-0.6), "leg.FL": swing(1.1), "leg.FR": swing(0.7), "neck": ry(-0.3),
             "head": ry(0.3), "ears": ry(1.1), "tail": ry(-0.6)},
    "kick": {"body": ry(0.50), "leg.BL": swing(-1.55), "leg.BR": swing(-1.45), "leg.FL": swing(0.5), "leg.FR": swing(0.45), "neck": ry(0.5),
             "head": ry(-0.3), "ears": ry(1.2), "tail": ry(-1.2)},
    "kick_in": {"body": ry(0.25), "leg.BL": swing(0.9), "leg.BR": swing(0.85), "leg.FL": swing(0.3), "leg.FR": swing(0.25), "neck": ry(0.35),
                "ears": ry(1.0), "tail": ry(-0.3)},
    "nuzzle": {"neck": ry(0.55), "head": ry(0.25), "ears": ry(-0.2)},
    "float": {"neck": ry(-0.35), "head": ry(-0.2), "ears": ry(0.4), "leg.FL": swing(0.35), "leg.FR": swing(0.15), "leg.BL": swing(-0.25),
              "leg.BR": swing(-0.1), "tail": ry(-0.5)},
}
_p_land = EMERGE["pebble"]["to"]
P_SPOT = dict(halt=(-0.345, -0.12), flee=(-0.47, -0.095), kick=(-0.135, -0.05), watch=(-0.31, -0.065), cheer=(-0.225, -0.155))
PEBBLE_PATH = Path([
    (22.25, _p_land), (T_MARCH + 3.0, _p_land), (T_HALT + 0.6, P_SPOT["halt"], "lin"), (42.8, P_SPOT["halt"]), (44.4, P_SPOT["flee"]),
    (49.35, P_SPOT["flee"]), (50.22, P_SPOT["kick"]), (50.75, P_SPOT["kick"]), (51.9, P_SPOT["watch"]), (56.9, P_SPOT["watch"]),
    (59.4, P_SPOT["cheer"]),
])
PEBBLE_HEAD = angle_track([
    (22.25, EMERGE["pebble"]["th"]), (T_ORBIT1, -1.75), (27.0, -1.3), (30.5, -0.9), (T_MARCH + 2.6, math.pi), (41.0, math.pi), (42.3, 0.5, "out"),
    (42.9, 0.5), (43.4, math.pi), (44.4, math.pi), (45.2, 0.15), (49.35, 0.15), (49.6, face(P_SPOT["flee"], P_SPOT["kick"])),
    (50.1, face(P_SPOT["flee"], P_SPOT["kick"])), (50.42, face(F_SPOT["rear"], P_SPOT["kick"]), "out"), (50.8, face(F_SPOT["rear"], P_SPOT["kick"])),
    (51.2, math.pi), (51.9, math.pi), (52.6, face(P_SPOT["watch"], F_SPOT["strike"])), (56.9, face(P_SPOT["watch"], F_SPOT["strike"])),
    (57.3, face(P_SPOT["watch"], P_SPOT["cheer"])), (59.4, face(P_SPOT["watch"], P_SPOT["cheer"])), (60.5, face(P_SPOT["cheer"], W_SPOT["landed"])),
])
PEBBLE_POSE = PoseTrack([
    (22.25, PP["idle"]), (28.0, PP["idle"]), (28.7, PP["nuzzle"]), (30.0, PP["nuzzle"]), (30.8, PP["idle"]), (42.05, PP["idle"]),
    (42.3, PP["rear"], "out"), (42.75, PP["rear"]), (43.0, PP["idle"]), (50.3, PP["idle"]), (50.42, PP["kick_in"]), (T_KICK, PP["kick"], "in"),
    (50.62, PP["kick"]), (50.85, PP["idle"]), (61.0, PP["idle"]), (61.8, PP["nuzzle"]), (63.5, PP["nuzzle"]), (64.3, PP["idle"]),
    (DREAM["pebble"]["lift"], PP["idle"]), (DREAM["pebble"]["lift"] + 1.5, PP["float"]),
])


def pebble(t, ghost=False):
    e = emerge_root("pebble", t)
    if t < EMERGE["pebble"]["flat"] or (t >= DREAM["pebble"]["go"] and not ghost):
        return None
    if t < EMERGE["pebble"]["land"]:
        loc, rot, scale = e
        u = win(t, EMERGE["pebble"]["jump"], EMERGE["pebble"]["land"])
        k = math.sin(math.pi * u)
        bones = over(PP["sprite"], {"leg.FL": swing(0.8 * k), "leg.FR": swing(0.9 * k), "leg.BL": swing(-0.8 * k), "leg.BR": swing(-0.7 * k),
                                    "ears": ry(0.9 * k)})
        return {"loc": loc, "rot": rot @ ry(-0.25 * k), "scale": scale, "bones": bones}
    p = PEBBLE_PATH.pos(min(t, 59.4))
    th = float(PEBBLE_HEAD(t))
    bones = PEBBLE_POSE(t)
    sp = PEBBLE_PATH.speed(t) if t < 59.4 else 0.0
    w = clamp01(sp / 0.03)
    fast = 49.35 < t < 50.3
    ph = TAU * PEBBLE_PATH.walked(min(t, 59.4)) / (0.085 if fast else 0.062)
    if w > 0:
        bones = over(bones, quad_trot(ph, 0.55 if fast else 0.42, shin=False, gallop=0.8 if fast else 0.0), w)
        p[2] += abs(math.sin(ph)) * 0.5 * VOX * w
        bones = over(bones, {"neck": ry(0.06 * math.sin(ph * 2) * w), "pack": ry(0.03 * math.sin(ph * 2))})
    # ears flick now and then, the tail swishes
    flick = sum(bump(t, tf, 0.35) for tf in (23.4, 25.2, 27.9, 31.1, 39.2, 45.6, 47.3, 53.5, 58.5, 62.8, 65.5))
    bones = over(bones, {"ears": ry(0.6 * flick), "tail": rz(0.3 * math.sin(2.2 * t))})
    if 42.9 < t < 49.3:
        bones = over(bones, {"neck": ry(0.04 * math.sin(11 * t)), "ears": ry(0.8)})          # trembling, ears back
    scale = e[2] if e is not None else (1.0, 1.0, 1.0)
    loc, rot = dream_root("pebble", t, p, heading(th))
    return {"loc": loc, "rot": rot, "scale": scale, "bones": bones}


# =====================================================================================================
# HOBB and GARRA
# =====================================================================================================
HP = {
    "idle": {"arm.L": swing(0.25), "lantern": swing(-0.25), "arm.R": swing(-0.05)},
    "sprite": {"arm.L": rx(1.3), "lantern": rx(-1.3), "arm.R": rx(-0.3)},
    "raise": {"arm.L": swing(2.2), "lantern": swing(-2.2), "arm.R": swing(-0.4), "head": ry(-0.3), "chest": ry(-0.08)},
    "carry": {"arm.L": swing(1.25), "lantern": swing(-1.25), "arm.R": swing(-0.2), "chest": ry(0.12)},
    "scared": {"arm.L": swing(2.6), "lantern": swing(-2.6), "arm.R": swing(2.5), "head": ry(0.3), "chest": ry(-0.25)},
    "cheer": {"arm.L": swing(2.9), "lantern": swing(-2.9), "arm.R": swing(2.9) @ rx(-0.3), "head": ry(-0.45), "chest": ry(-0.15)},
    "float": {"arm.L": rx(1.0), "lantern": rx(-1.0), "arm.R": rx(-0.9), "head": ry(-0.5), "leg.L": swing(0.3), "leg.R": swing(-0.15)},
}
_h_land = EMERGE["hobb"]["to"]
H_SPOT = dict(halt=(-0.50, -0.21), flee=(-0.57, -0.195), cheer=(-0.245, -0.292))
HOBB_PATH = Path([
    (23.25, _h_land), (T_MARCH, _h_land), (37.4, H_SPOT["halt"], "lin"), (42.5, H_SPOT["halt"]), (43.6, H_SPOT["flee"]),
    (56.6, H_SPOT["flee"]), (59.6, H_SPOT["cheer"], "lin"),
], hops=[(42.05, 42.4, 0.02), (50.55, 50.85, 0.015), (T_CALM, 60.3, 0.014), (60.5, 60.8, 0.014), (61.0, 61.3, 0.014)])
HOBB_HEAD = angle_track([
    (23.25, EMERGE["hobb"]["th"]), (T_ORBIT1 + 1, -1.5), (29.0, -2.2), (T_MARCH + 0.4, math.pi), (41.0, math.pi), (42.3, 0.1, "out"), (42.5, 0.1),
    (42.9, math.pi), (43.6, math.pi), (44.3, 0.1), (56.6, 0.05), (59.6, face(H_SPOT["flee"], H_SPOT["cheer"])),
    (60.2, face(H_SPOT["cheer"], W_SPOT["landed"])),
])
HOBB_POSE = PoseTrack([
    (23.25, HP["idle"]), (24.6, HP["idle"]), (25.0, HP["raise"], "back"), (27.5, HP["raise"]), (28.5, HP["idle"]), (T_MARCH, HP["idle"]),
    (T_MARCH + 0.5, HP["carry"]), (37.4, HP["carry"]), (T_HALT, HP["raise"]), (41.8, HP["raise"]), (42.1, HP["scared"], "out"), (43.6, HP["scared"]),
    (44.5, HP["carry"]), (46.8, HP["carry"]), (T_FLASH, HP["raise"], "back"), (48.2, HP["raise"]), (49.0, HP["carry"]), (50.5, HP["carry"]),
    (50.65, HP["cheer"]), (51.3, HP["cheer"]), (52.0, HP["carry"]), (56.3, HP["carry"]), (56.6, HP["cheer"]), (57.2, HP["carry"]),
    (59.6, HP["carry"]), (T_CALM, HP["cheer"]), (61.6, HP["cheer"]), (62.5, HP["idle"]), (DREAM["hobb"]["lift"], HP["idle"]),
    (DREAM["hobb"]["lift"] + 1.5, HP["float"]),
])


def hobb(t, ghost=False):
    e = emerge_root("hobb", t)
    if t < EMERGE["hobb"]["flat"] or (t >= DREAM["hobb"]["go"] and not ghost):
        return None
    if t < EMERGE["hobb"]["land"]:
        loc, rot, scale = e
        u = win(t, EMERGE["hobb"]["jump"] - 0.2, EMERGE["hobb"]["land"])
        k = math.sin(math.pi * u)
        bones = over(blend(HP["sprite"], HP["idle"], smooth(u)), {"leg.L": swing(0.9 * k), "leg.R": swing(0.7 * k)})
        return {"loc": loc, "rot": rot, "scale": scale, "bones": bones}
    tt = min(t, 59.6)
    p = HOBB_PATH.pos(t if t > 59.6 else tt)
    p[:2] = HOBB_PATH.xy(tt)
    th = float(HOBB_HEAD(t))
    bones = HOBB_POSE(t)
    sp = HOBB_PATH.speed(tt) if t < 59.6 else 0.0
    w = clamp01(sp / 0.03) * (0.0 if HOBB_PATH.airborne(t) else 1.0)
    ph = TAU * HOBB_PATH.walked(tt) / 0.021
    if w > 0:
        bones = over(bones, {k: v for k, v in biped_walk(ph, 0.75, arms=0.0).items() if k.startswith("leg")}, w)
        bones = over(bones, {"arm.R": swing(0.6 * math.sin(ph)), "chest": rz(0.1 * math.sin(ph))}, w)
        p[2] += biped_bob(ph, 0.4) * w
    bones = over(bones, breathe(t, 0.6, 0.03, 1.0))
    if 43.6 < t < 46.8 or 48.2 < t < 50.4:
        bones = over(bones, {"chest": rz(0.05 * math.sin(17 * t))})                         # knees knocking
    scale = e[2] if e is not None else (1.0, 1.0, 1.0)
    loc, rot = dream_root("hobb", t, p, heading(th))
    return {"loc": loc, "rot": rot, "scale": scale, "bones": bones}


GP = {
    "idle": {"arm.R": swing(0.05), "arm.L": swing(-0.05)},
    "sprite": {"arm.R": rx(-0.35), "arm.L": rx(0.3)},
    "nod": {"head": ry(0.35), "arm.R": swing(0.3)},
    "shoulder": {"arm.R": swing(0.45) @ rx(0.1), "hammer": ry(0.55), "arm.L": swing(-0.1)},
    "guard": {"arm.R": swing(1.3), "hammer": ry(-0.3), "arm.L": swing(1.0) @ rx(-0.5), "chest": ry(0.1), "leg.L": swing(0.3), "leg.R": swing(-0.3)},
    "cheer": {"arm.R": swing(2.85), "hammer": ry(-0.1), "arm.L": swing(2.7) @ rx(0.3), "head": ry(-0.4), "chest": ry(-0.12)},
    "float": {"arm.R": rx(-0.8), "arm.L": rx(0.8), "head": ry(-0.45), "leg.L": swing(0.25), "leg.R": swing(-0.1)},
}
_g_land = EMERGE["garra"]["to"]
G_SPOT = dict(halt=(-0.31, -0.225), flee=(-0.555, -0.295), cheer=(-0.275, -0.245))
GARRA_PATH = Path([
    (23.5, _g_land), (T_MARCH + 0.5, _g_land), (38.6, G_SPOT["halt"], "lin"), (42.6, G_SPOT["halt"]), (44.3, G_SPOT["flee"]),
    (56.8, G_SPOT["flee"]), (59.9, G_SPOT["cheer"], "lin"),
], hops=[(50.6, 50.9, 0.01), (T_CALM + 0.25, 60.55, 0.01), (61.25, 61.55, 0.01)])
GARRA_HEAD = angle_track([
    (23.5, EMERGE["garra"]["th"]), (T_ORBIT1 + 2, -2.5), (30.0, -2.0), (T_MARCH + 0.9, math.pi), (41.2, math.pi), (42.4, 0.05, "out"), (44.3, 0.1),
    (56.8, 0.05), (57.2, face(G_SPOT["flee"], G_SPOT["cheer"])), (59.9, face(G_SPOT["flee"], G_SPOT["cheer"])),
    (60.4, face(G_SPOT["cheer"], W_SPOT["landed"])),
])
GARRA_POSE = PoseTrack([
    (23.5, GP["idle"]), (T_DRAW + 0.6, GP["idle"]), (T_DRAW + 0.9, GP["nod"]), (T_DRAW + 1.4, GP["idle"]), (T_MARCH + 0.5, GP["idle"]),
    (T_MARCH + 1.0, GP["shoulder"]), (41.8, GP["shoulder"]), (42.3, GP["guard"], "out"), (50.5, GP["guard"]), (50.7, GP["cheer"]), (51.4, GP["cheer"]),
    (52.0, GP["guard"]), (56.2, GP["guard"]), (56.6, GP["cheer"], "back"), (57.3, GP["shoulder"]), (59.9, GP["shoulder"]), (T_CALM + 0.25, GP["cheer"]),
    (61.9, GP["cheer"]), (62.8, GP["idle"]), (DREAM["garra"]["lift"], GP["idle"]), (DREAM["garra"]["lift"] + 1.5, GP["float"]),
])


def garra(t, ghost=False):
    e = emerge_root("garra", t)
    if t < EMERGE["garra"]["flat"] or (t >= DREAM["garra"]["go"] and not ghost):
        return None
    if t < EMERGE["garra"]["land"]:
        loc, rot, scale = e
        u = win(t, EMERGE["garra"]["jump"] - 0.2, EMERGE["garra"]["land"])
        k = math.sin(math.pi * u)
        bones = over(blend(GP["sprite"], GP["idle"], smooth(u)), {"leg.L": swing(0.5 * k), "leg.R": swing(0.4 * k), "arm.R": swing(1.2 * k)})
        return {"loc": loc, "rot": rot, "scale": scale, "bones": bones}
    tt = min(t, 59.9)
    p = GARRA_PATH.pos(t if t > 59.9 else tt)
    p[:2] = GARRA_PATH.xy(tt)
    th = float(GARRA_HEAD(t))
    bones = GARRA_POSE(t)
    sp = GARRA_PATH.speed(tt) if t < 59.9 else 0.0
    w = clamp01(sp / 0.03) * (0.0 if GARRA_PATH.airborne(t) else 1.0)
    ph = TAU * GARRA_PATH.walked(tt) / 0.062
    back = 42.6 < t < 44.3
    if w > 0:
        bones = over(bones, {k: v for k, v in biped_walk(ph, 0.5, arms=0.0).items() if k.startswith("leg") or k in ("chest", "head")}, w)
        bones = over(bones, {"arm.L": swing(-0.4 * math.sin(ph))}, w)
        p[2] += biped_bob(ph, 0.5) * w
    if back:
        th = float(angle_track([(42.4, 0.05), (43.9, 0.05), (44.3, 0.1)])(t))               # backing away, eyes on the wolf
    bones = over(bones, breathe(t, 0.4, 0.03, 2.0))
    if 44.3 < t < 50.4 or 52.0 < t < 56.0:
        bones = over(bones, {"arm.R": swing(0.12 * math.sin(TAU * 2 * t))})                   # shaking the hammer at it
    scale = e[2] if e is not None else (1.0, 1.0, 1.0)
    loc, rot = dream_root("garra", t, p, heading(th))
    return {"loc": loc, "rot": rot, "scale": scale, "bones": bones}


# ---- the bead: the last voxel to go home ------------------------------------------------------------------
BEAD_HOLD = DREAM["wren"]["go"] + DREAM_SPAN        # everything else has let go by now
BEAD_GO = T_BEAD - 1.6
BEAD_CELL = (2.5, 0.0, 10.5)                        # the middle of the cyan bead on Wren's chest, in her voxel grid
_bead = {}


def _bead_on_wren(t):
    import vox
    from rig import solve
    if "arr" not in _bead:
        _bead["arr"] = vox.arrays(vox.wren())
    a = _bead["arr"]
    M = solve(a, wren(t, True))["chest"]
    return M[:3, :3] @ ((np.array(BEAD_CELL) - a["pivot"][a["names"].index("chest")]) * VOX) + M[:3, 3]


def bead_pos(t):
    """Where the bead is from the moment Wren starts to come apart until it reaches the screen."""
    if t < BEAD_HOLD:
        return _bead_on_wren(t)
    if "hold" not in _bead:
        _bead["hold"] = _bead_on_wren(BEAD_HOLD)
    x = t - BEAD_HOLD
    p0 = _bead["hold"] + np.array([0.0, 0.0, 0.035])
    if t < BEAD_GO:
        return _bead["hold"] + np.array([0.0, 0.0, 0.035 * smooth(win(t, BEAD_HOLD, BEAD_GO)) + 0.003 * math.sin(2.6 * x)])
    u = win(t, BEAD_GO, T_BEAD)
    e = u ** 2.0
    q = S.screen_point(0.5, 0.44, 0.0005)
    ctrl = p0 + np.array([0.0, 0.0, 0.075]) + (q - p0) * 0.25
    a, b = lerp(p0, ctrl, e), lerp(ctrl, q, e)
    p = lerp(a, b, e)
    d = (q - p0) / np.linalg.norm(q - p0)
    side = np.cross(d, [0.0, 0.0, 1.0])
    side /= np.linalg.norm(side)
    upv = np.cross(side, d)
    r = 0.03 * math.sin(math.pi * e) ** 1.2
    return p + side * (r * math.cos(7.0 * e)) + upv * (r * math.sin(7.0 * e))


def bead_light(t):
    """Energy of the small cyan light that travels with the bead."""
    if t < DREAM["wren"]["go"] or t > T_BEAD + 0.05:
        return 0.0
    return 0.4 + 1.6 * smooth(win(t, BEAD_HOLD - 1.0, BEAD_GO)) + 2.0 * win(t, BEAD_GO, T_BEAD)


CAST_FN = {"wren": wren, "pebble": pebble, "hobb": hobb, "garra": garra, "wolf": wolf}


def cast_pose(name, t, ghost=False):
    """ghost=True keeps posing a character after it has turned into a swarm (the swarm needs to know where it was)."""
    return CAST_FN[name](t, ghost)


# =====================================================================================================
# props and lights
# =====================================================================================================
DIE_REST = np.array([S.DIE["c"][0], S.DIE["c"][1], S.DIE["size"] * 0.475])
DIE_END = np.array([-0.475, -0.335, S.DIE["size"] * 0.475])
T_DIE = 46.62


def die(t):
    """(location, euler xyz): the d20 hops at the slam and is batted away when the wolf skids into it."""
    rest_rot = np.array([0.553574, 0.0, 0.4])
    if t < T_DIE:
        z = 0.006 * bump(t, T_SLAM + 0.02, 0.22)
        return DIE_REST + np.array([0, 0, z]), rest_rot + np.array([0.0, 0.0, 0.5 * ease_out(win(t, T_SLAM, T_SLAM + 0.3))])
    u = win(t, T_DIE, T_DIE + 1.25)
    k = ease_out(u, 2.2)
    p = lerp(DIE_REST, DIE_END, k)
    for a, b, h in ((0.0, 0.34, 0.035), (0.34, 0.58, 0.016), (0.58, 0.74, 0.006)):
        if a < u < b:
            v = (u - a) / (b - a)
            p[2] += 4 * h * v * (1 - v)
    spin = k * 1.0
    return p, rest_rot + np.array([TAU * 2 * spin, TAU * 1.0 * spin, 0.5 + 2.6 * spin])


def flicker(t, seed=0.0):
    return 0.5 + 0.5 * math.sin(37.0 * t + seed) * math.sin(23.3 * t + 1.7 * seed) * math.sin(61.1 * t + 0.3)


T_LAMP = 2.0              # the desk lamp clicks on


def lights(t):
    lamp = 60.0
    if t < T_LAMP + 0.5:      # off, then a tungsten stutter as it comes on
        k = win(t, T_LAMP, T_LAMP + 0.5)
        lamp *= 0.0 if t < T_LAMP else (0.35 + 0.65 * k) * (0.55 + 0.45 * flicker(t * 1.7, 2.0) if k < 0.6 else 1.0)
    if T_WOLF - 0.5 < t < T_SLAM + 0.6:                  # the lamp gutters as the wolf comes through
        k = win(t, T_WOLF - 0.5, T_WOLF + 0.4) * (1 - win(t, T_SLAM, T_SLAM + 0.6))
        lamp *= 1 - k * (0.45 + 0.4 * flicker(t))
    if T_SLOW0 < t < T_CLEAVE:
        lamp *= 1 - 0.25 * win(t, T_SLOW0, T_SLOW0 + 0.5)
    if T_CLEAVE <= t < T_CLEAVE + 0.5:
        lamp *= 1.0 + 0.8 * (1 - win(t, T_CLEAVE, T_CLEAVE + 0.5))
    dream = smooth(win(t, T_DREAM, T_DREAM + 2.5)) * (1 - smooth(win(t, T_BEAD + 0.5, T_BEAD + 3.0)))
    lamp *= 1 - 0.78 * dream
    # the display: gold when names wake, red for the wolf, blue while it dreams
    scr_e, scr_c = 0.55, np.array([1.0, 0.86, 0.66])
    wake = max(bump(t, e["t0"], e["pop"] - e["t0"] + 0.4) for n, e in EMERGE.items() if n != "wolf")
    scr_e += 1.6 * wake
    scr_c = lerp(scr_c, np.array([1.0, 0.70, 0.25]), wake)
    red = bump(t, T_WOLF - 0.1, 1.6)
    scr_e += 4.0 * red
    scr_c = lerp(scr_c, np.array([1.0, 0.12, 0.10]), min(1.0, red * 1.5))
    scr_e += 1.8 * dream * (0.8 + 0.2 * math.sin(2.4 * t))
    scr_c = lerp(scr_c, np.array([0.45, 0.70, 1.0]), dream)
    flash = math.exp(-5 * (t - T_BEAD)) if t >= T_BEAD else 0.0
    scr_e += 6.0 * flash
    lantern = 0.55
    if t >= T_FLASH:
        lantern += 7.0 * math.exp(-4.5 * (t - T_FLASH))
    lantern *= 1 - win(t, DREAM["hobb"]["go"] - 0.3, DREAM["hobb"]["go"] + 1.2)
    if t < EMERGE["hobb"]["pop"]:
        lantern = 0.0
    hit = math.exp(-7 * (t - T_CLEAVE)) if t >= T_CLEAVE else 0.0
    return {"lamp": lamp, "screen": scr_e, "screen_color": tuple(scr_c), "lantern": lantern, "rim": 3.2 + 5.0 * dream + 10.0 * hit,
            "fill": 26.0 * (1 + 0.5 * dream), "front": 5.0 * (1 - 0.5 * dream) + 14.0 * hit, "moon": 520.0 * (1 + 0.6 * dream)}


# =====================================================================================================
# camera
# =====================================================================================================
def orbit(c, r, az, h):
    return np.array([c[0] + r * math.cos(az), c[1] + r * math.sin(az), c[2] + h])


def _wren_at(t, z=0.05):
    p = wren(t)
    return np.array(p["loc"]) + np.array([0, 0, z]) if p else np.array([0, 0, z])


def _wolf_at(t, z=0.07):
    p = wolf(t)
    return np.array(p["loc"]) + np.array([0, 0, z]) if p else np.array([0, 0, z])


SC = S.screen_point(0.5, 0.5)
_, _R, _U, _N = S.lid_axes()
SCREEN_CAM = SC + _N * 0.405 + _U * 0.022 + _R * 0.030
WIDE_CAM = np.array([2.05, -2.75, 0.62])

T_END_CAM = np.array([-0.31, -0.46, 0.15])

SHAKES = [(T_SLAM, 0.010, 0.55), (46.45, 0.004, 0.3), (T_SLASH, 0.004, 0.25), (T_PARRY1, 0.005, 0.3), (T_PARRY2, 0.005, 0.3),
          (T_KICK, 0.006, 0.35), (T_CLEAVE, 0.014, 0.7), (EMERGE["wren"]["land"], 0.002, 0.2)]


def shake(t):
    o = np.zeros(3)
    for t0, amp, dur in SHAKES:
        if t0 <= t < t0 + dur:
            x = t - t0
            k = amp * (1 - x / dur) ** 2
            o += k * np.array([math.sin(71 * x + t0), math.sin(53 * x + 2 * t0), math.sin(89 * x + 3 * t0)])
    return o


def _camera(t):
    """One shot per stretch of time; cuts sit on bar lines."""
    roll = 0.0
    if t < 13.5:                                                     # A: across the room and in to the screen
        k1 = smoother(win(t, 0.0, 10.4))
        k2 = smoother(win(t, 8.6, 13.5))
        mid = np.array([0.42, -0.86, 0.36])
        pos = lerp(lerp(WIDE_CAM, mid, k1), SCREEN_CAM, k2)
        pos[0] += 0.10 * math.sin(math.pi * k1) * (1 - k2)
        look = lerp(np.array([0.0, -0.05, 0.10]), SC - _U * 0.004, smoother(win(t, 5.0, 13.0)))
        lens = lerp(30, 40, smoother(win(t, 6.0, 13.5)))
        return dict(pos=pos, look=look, lens=lens, fstop=4.0, focus=None, roll=0.0)
    if t < 18.6:                                                     # B: reading the page
        k = win(t, 13.5, 18.6)
        pos = SCREEN_CAM + _N * (-0.02 * smooth(k)) + _R * (0.004 * k)
        return dict(pos=pos, look=SC - _U * (0.004 + 0.006 * k), lens=40, fstop=5.6, focus=None, roll=0.0)
    if t < T_ORBIT1:                                                 # C: back and down as they come out of the glass
        k = smoother(win(t, 18.6, 21.2))
        a = SCREEN_CAM + _N * -0.02 + _R * 0.004
        b = np.array([-0.32, -0.60, 0.150])
        pos = lerp(a, b, k) + np.array([0, 0, 0.05 * math.sin(math.pi * k)])
        pos = pos + np.array([0.05, -0.01, -0.03]) * smooth(win(t, 21.2, T_ORBIT1))
        look = lerp(SC - _U * 0.01, np.array([0.03, -0.09, 0.075]), k)
        return dict(pos=pos + shake(t), look=look, lens=lerp(40, 28, k), fstop=6.3, focus=lerp(SC, np.array([0.0, -0.12, 0.06]), k), roll=0.0)
    if t < T_MARCH:                                                  # D: the first slow turn around them
        k = smoother(win(t, T_ORBIT1, T_MARCH))
        c = np.array([0.0, -0.165, 0.045])
        az = lerp(math.radians(-128), math.radians(-44), k)
        pos = orbit(c, lerp(0.42, 0.36, math.sin(math.pi * k)), az, lerp(0.085, 0.055, k))
        return dict(pos=pos, look=c + np.array([0, 0, 0.012]), lens=32, fstop=4.0, focus=c, roll=0.0)
    if t < T_WOLF:                                                   # E: marching beside them toward the plant
        k = win(t, T_MARCH, T_WOLF)
        w = _wren_at(t)
        gx = np.mean([cast_pose(n, t)["loc"][0] for n in ("wren", "pebble", "hobb", "garra")])
        x = lerp(0.10, -0.40, smooth(win(t, T_MARCH, T_HALT + 0.8)))
        pos = np.array([x, lerp(-0.54, -0.48, smooth(k)), lerp(0.05, 0.036, k)])
        look = np.array([gx - 0.02, -0.17, lerp(0.05, 0.062, smooth(win(t, T_HALT, T_WOLF)))])
        return dict(pos=pos, look=look, lens=28, fstop=5.6, focus=w, roll=0.0)
    if t < T_SLAM:                                                   # F: over their shoulders: the screen turns red
        k = win(t, T_WOLF, T_SLAM)
        pos = np.array([-0.64, -0.41, 0.092]) + np.array([0.03, 0.0, 0.0]) * k
        wf = _wolf_at(t) if t >= EMERGE["wolf"]["flat"] else S.screen_point(0.46, 0.5)
        look = lerp(S.screen_point(0.46, 0.55), wf, smooth(win(t, 41.2, 41.8)))
        return dict(pos=pos, look=look, lens=lerp(38, 30, smooth(win(t, 41.0, T_SLAM))), fstop=5.6, focus=look, roll=0.0)
    if t < 43.0:                                                     # G: under its jaws
        k = win(t, T_SLAM, 43.0)
        pos = np.array([-0.235, -0.238, 0.022]) + np.array([-0.012, -0.004, 0.004]) * k + shake(t) * 0.5
        return dict(pos=pos, look=np.array([-0.04, -0.18, 0.088]), lens=20, fstop=5.6, focus=np.array([-0.10, -0.18, 0.09]), roll=0.06 * (1 - k))
    if t < T_STAND:                                                  # H: Wren steps up; the others run
        k = win(t, 43.0, T_STAND)
        w = _wren_at(t, 0.055)
        pos = np.array([-0.075, -0.275, 0.03]) + np.array([0.012, -0.004, 0.0]) * k
        return dict(pos=pos, look=lerp(np.array([-0.36, -0.18, 0.05]), w + np.array([0, 0, 0.012]), 0.7), lens=32, fstop=4.0, focus=w, roll=0.0)
    if t < T_POUNCE - 0.1:                                           # I: the stand-off, the screen behind them
        k = win(t, T_STAND, T_POUNCE)
        pos = np.array([lerp(-0.165, -0.12, k), -0.60, 0.058])
        look = np.array([-0.125, -0.17, 0.058])
        return dict(pos=pos, look=look, lens=lerp(32, 36, k), fstop=8.0, focus=look, roll=0.0)
    if t < 47.15:                                                    # J: the pounce comes straight down the lens
        k = win(t, T_POUNCE - 0.1, 47.15)
        pos = np.array([-0.525, -0.385, 0.03]) + shake(t)
        look = lerp(np.array([-0.16, -0.17, 0.07]), np.array([-0.30, -0.20, 0.055]), smooth(k))
        return dict(pos=pos, look=look, lens=22, fstop=6.3, focus=np.array([-0.33, -0.22, 0.05]), roll=0.0)
    if t < T_PARRY1 - 0.5:                                           # K: the dash and the cut
        k = win(t, 47.15, 48.0)
        w = _wren_at(t)
        pos = np.array([-0.15, -0.43, 0.048]) + np.array([-0.03, 0.02, 0.0]) * k + shake(t)
        look = lerp(w, np.array([-0.25, -0.17, 0.055]), 0.5)
        return dict(pos=pos, look=look, lens=lerp(35, 42, ease_out(win(t, 47.4, 47.6))), fstop=5.6, focus=w, roll=0.0)
    if t < T_KNEEL:                                                  # L: past the wolf's shoulder, Wren against the screen
        k = win(t, 48.0, T_KNEEL)
        w = _wren_at(t)
        pos = np.array([-0.33, -0.52, 0.042]) + np.array([0.17, 0.03, 0.006]) * smooth(k) + shake(t)
        mid = lerp(w, _wolf_at(t, 0.06), 0.56)
        return dict(pos=pos, look=np.array([mid[0], mid[1], 0.06]), lens=34, fstop=5.6, focus=w, roll=0.0)
    if t < T_LEAP:                                                   # M: the mule
        k = win(t, T_KNEEL, T_LEAP)
        pos = np.array([0.20, -0.44, 0.045]) + np.array([-0.05, 0.03, 0.0]) * smooth(k) + shake(t)
        look = lerp(np.array([-0.16, -0.13, 0.065]), _wren_at(t, 0.05), smooth(win(t, 51.2, 51.8)) * 0.6)
        return dict(pos=pos, look=look, lens=lerp(32, 36, smooth(win(t, 51.0, T_LEAP))), fstop=5.6, focus=look, roll=0.0)
    if t < T_CLEAVE:                                                 # N: the leap, time almost stopped, all the way round
        k = smoother(win(t, T_LEAP, T_CLEAVE - 0.15))
        u = float(LEAP_U(t))
        c = np.array([-0.12, -0.205, 0.085 + 0.035 * math.sin(math.pi * min(1, u * 1.2))])
        az = lerp(math.radians(-126), math.radians(8), k)
        pos = orbit(c, lerp(0.44, 0.40, math.sin(math.pi * k) ** 0.7), az, lerp(-0.05, -0.02, k))
        pos[2] = max(pos[2], 0.024)
        return dict(pos=pos, look=c, lens=lerp(28, 32, k), fstop=3.2, focus=c, roll=0.08 * math.sin(math.pi * k))
    if t < 57.2:                                                     # O: the cleave
        k = win(t, T_CLEAVE, 57.2)
        pos = np.array([-0.13, -0.58, 0.07]) + np.array([0.0, 0.03, 0.0]) * ease_out(k) + shake(t)
        return dict(pos=pos, look=np.array([-0.135, -0.205, 0.065]), lens=30, fstop=8.0, focus=np.array([-0.13, -0.2, 0.06]), roll=0.0)
    if t < T_CALM:                                                   # P: she stands
        k = smooth(win(t, 57.2, T_CALM))
        w = np.array([W_SPOT["landed"][0], W_SPOT["landed"][1], 0.0])
        pos = np.array([-0.035, -0.425, 0.02]) + np.array([-0.035, 0.065, 0.006]) * k
        return dict(pos=pos, look=w + np.array([0.0, 0.0, lerp(0.045, 0.085, smooth(win(t, 57.4, 58.1)))]), lens=30, fstop=4.0,
                    focus=w + np.array([0, 0, 0.06]), roll=0.0)
    if t < T_CURSOR:                                                 # Q: a second slow turn; the screen comes into view
        k = smoother(win(t, T_CALM, T_CURSOR))
        c = np.array([-0.19, -0.215, 0.05])
        az = lerp(math.radians(-60), math.radians(-150), k)
        pos = orbit(c, lerp(0.34, 0.42, k), az, lerp(0.06, 0.13, k))
        look = lerp(c, np.array([-0.06, -0.06, 0.09]), smooth(win(t, 63.0, T_CURSOR)))
        return dict(pos=pos, look=look, lens=32, fstop=5.6, focus=lerp(c, SC, smooth(win(t, 63.6, 65.0)) * 0.55), roll=0.0)
    if t < 68.0:                                                     # R: the Dream button
        k = win(t, T_CURSOR, 68.0)
        pos = SCREEN_CAM + _N * (-0.03 + 0.06 * smooth(k)) + _R * 0.02 + _U * 0.03
        return dict(pos=pos, look=SC - _U * 0.0, lens=40, fstop=5.6, focus=None, roll=0.0)
    if t < 76.5:                                                     # S: high and wide: they rise and stream home
        k = smoother(win(t, 68.0, 76.5))
        pos = lerp(np.array([-0.50, -0.56, 0.19]), np.array([-0.36, -0.72, 0.33]), k)
        look = lerp(np.array([-0.14, -0.13, 0.06]), np.array([-0.04, -0.03, 0.10]), k)
        return dict(pos=pos, look=look, lens=30, fstop=6.3, focus=np.array([-0.16, -0.16, 0.08]), roll=0.0)
    if t < T_BEAD:                                                   # T: the last cube
        k = smoother(win(t, 76.5, T_BEAD))
        w = np.array([W_SPOT["landed"][0], W_SPOT["landed"][1], 0.10])
        pos = lerp(np.array([-0.40, -0.50, 0.11]), T_END_CAM, k)
        bp = bead_pos(t)
        look = lerp(lerp(w, SC, 0.35), lerp(w, SC, 0.62), k)
        look = lerp(look, bp, 0.55)
        return dict(pos=pos, look=look, lens=30, fstop=4.0, focus=bp, roll=0.0)
    k1 = smoother(win(t, T_BEAD, 81.5))                              # U: the dream report, then back out across the room
    k2 = smoother(win(t, 83.0, 87.6))
    a = T_END_CAM
    pos = lerp(lerp(a, SCREEN_CAM + _N * 0.06, k1), np.array([1.55, -2.55, 0.66]), k2)
    look = lerp(SC, np.array([0.78, 0.0, 0.30]), k2)        # the desk sits left, the bare wall is left free for the title
    return dict(pos=pos, look=look, lens=lerp(40, 30, k2), fstop=4.0, focus=None, roll=0.0)


def camera(t):
    c = _camera(t)
    p = np.array(c["pos"], float)
    if S.DESK["x0"] - 0.05 < p[0] < S.DESK["x1"] + 0.05 and S.DESK["y0"] - 0.3 < p[1] < S.DESK["y1"]:
        p[2] = max(p[2], 0.016)                       # never through the desk top
    c["pos"] = p
    c["look"] = np.array(c["look"], float)
    return c


CUTS = [13.5, 18.6, T_ORBIT1, T_MARCH, T_WOLF, T_SLAM, 43.0, T_STAND, T_POUNCE - 0.1, 47.15, T_PARRY1 - 0.5, T_KNEEL, T_LEAP, T_CLEAVE,
        57.2, T_CALM, T_CURSOR, 68.0, 76.5]


# =====================================================================================================
# floating lettering (drawn by the code film, anchored in this world)
# =====================================================================================================
TEXTS = [
    dict(id="l1", text="A STORY MADE OF TEXT", t0=26.6, t1=31.2, at=(0.0, -0.165, 0.133), yaw=math.radians(-86), size=0.016),
    dict(id="l2", text="EVERY TURN IS REMEMBERED", t0=60.0, t1=63.4, at=(-0.19, -0.215, 0.132), yaw=math.radians(-105), size=0.013),
    dict(id="l3", text="AFTER PLAY, IT DREAMS", t0=69.2, t1=75.8, at=(-0.10, -0.14, 0.222), yaw=math.radians(-112), size=0.020),
    dict(id="title", text="LOREKEEPER", t0=86.0, t1=91.0, at=(1.54, 0.26, 0.50), yaw=math.radians(-80), size=0.130),
]


# =====================================================================================================
# events for sound and effects
# =====================================================================================================
def _events():
    ev = [(0.0, "room_tone", (0, 0, 0)), (T_LAMP, "lamp_on", S.LAMP["head"]), (T_TYPE0, "typing_start", tuple(SC)), (T_ENTER, "enter_key", tuple(SC)), (T_NARR, "narration", tuple(SC))]
    for n, e in EMERGE.items():
        sp = tuple(S.screen_point(e["uv"][0], e["uv"][1] - 0.2))
        ev += [(e["t0"], f"gather_{n}", sp), (e["flat"], f"sprite_{n}", sp), (e["pop"], f"pop_{n}", sp), (e["jump"], f"jump_{n}", sp),
               (e["land"], f"land_{n}", (e["to"][0], e["to"][1], 0.0))]
    ev += [
        (T_DRAW, "sword_draw", _w_land + (0.08,)), (25.0, "lantern_up", _h_land + (0.08,)), (28.7, "mule_snort", _p_land + (0.08,)),
        (T_MARCH, "march_start", _w_land + (0.0,)), (T_HALT, "march_halt", W_SPOT["halt"] + (0.0,)), (T_WOLF - 0.5, "lamp_flicker", S.LAMP["head"]),
        (42.5, "howl", F_SPOT["land"] + (0.1,)), (42.2, "mule_bray", P_SPOT["halt"] + (0.08,)), (45.5, "growl", F_SPOT["crouch"] + (0.06,)),
        (T_POUNCE, "pounce", F_SPOT["crouch"] + (0.06,)), (46.0, "dodge", W_SPOT["stand"] + (0.03,)), (46.45, "wolf_land", F_SPOT["pounced"] + (0.0,)),
        (T_DIE, "die_hit", tuple(DIE_REST)), (T_DIE + 0.43, "die_bounce", tuple(lerp(DIE_REST, DIE_END, 0.6))), (T_DIE + 0.73, "die_bounce2", tuple(DIE_END)),
        (T_FLASH, "lantern_flash", H_SPOT["flee"] + (0.07,)), (T_SLASH, "slash", (-0.25, -0.18, 0.06)), (T_SLASH + 0.05, "yelp", (-0.27, -0.2, 0.08)),
        (T_PARRY1, "clash", (-0.14, -0.12, 0.07)), (T_PARRY2, "clash", (-0.08, -0.11, 0.07)), (T_KNEEL, "kneel", W_SPOT["knee"] + (0.0,)),
        (49.4, "gallop", P_SPOT["flee"] + (0.0,)), (T_KICK, "kick", (-0.15, -0.10, 0.06)), (51.1, "wolf_tumble", F_SPOT["kicked"] + (0.0,)),
        (T_LEAP, "leap", W_SPOT["takeoff"] + (0.0,)), (T_SLOW0, "slow_in", (-0.06, -0.17, 0.12)), (T_SLOW1, "slow_out", (-0.06, -0.17, 0.12)),
        (T_CLEAVE, "cleave", (-0.125, -0.21, 0.06)), (T_CLEAVE + 0.3, "wren_land", W_SPOT["landed"] + (0.0,)), (T_VICTORY, "victory", W_SPOT["landed"] + (0.12,)),
        (T_CALM, "cheer", H_SPOT["cheer"] + (0.05,)), (65.6, "cursor_hover", tuple(SC)), (T_DREAM, "dream_click", tuple(SC)), (DEBRIS_GO, "debris_rise", (-0.1, -0.2, 0.0)),
    ]
    for n, d in DREAM.items():
        ev += [(d["lift"], f"float_{n}", (0, 0, 0.05)), (d["go"], f"dissolve_{n}", (0, 0, 0.08))]
    ev += [(T_BEAD, "bead_home", tuple(SC)), (82.6, "wiki", tuple(SC)), (86.0, "title", (1.54, 0.26, 0.50))]
    return sorted(ev, key=lambda e: e[0])


EVENTS = _events()

if __name__ == "__main__":
    for t, n, p in EVENTS:
        print(f"{t:6.2f}  {n}")
