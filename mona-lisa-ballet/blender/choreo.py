"""The dance, as key poses on the waltz's bar grid, and pose(t): a pure function of film time.

Music: 3/4 at 120 BPM, so a beat is 0.5 s (12 frames at 24 fps) and a bar 1.5 s. The music starts
at MUSIC_T0; bar b starts at MUSIC_T0 + 1.5 b. Keys are written in bars ("b + beat/3") in a stage
frame (she faces -y, downstage) and turned into the room's frame at the end.

Every channel is interpolated with a monotone cubic through its keys, so a planted foot (two equal
keys) stays planted and nothing overshoots.
"""
import math

import numpy as np

import kin

FPS = 24
BEAT = 0.5
BAR = 1.5
MUSIC_T0 = 4.5
DURATION = 63.0
STAGE_O = (0.15, 0.1)       # stage origin in the room
STAGE_YAW = -32.0           # stage front faces the main camera
FRAME_SPOT = (1.25, 2.15)   # room x, y where she ends, in front of the empty picture frame
FOOT = 0.23                 # heel to toe tip


def T(bar):
    return MUSIC_T0 + BAR * bar


def fwd(yaw):
    a = math.radians(yaw)
    return np.array([math.sin(a), -math.cos(a)])


def to_stage(x, y):
    a = math.radians(-STAGE_YAW)
    dx, dy = x - STAGE_O[0], y - STAGE_O[1]
    return (dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a))


# ---- arm shapes (one side; applied to L, R or both) ---------------------------------------------
def arm(s, e, a, t=0, el=0, tw=0, w=0):
    return {"a%se" % s: e, "a%sa" % s: a, "a%st" % s: t, "e%s" % s: el, "t%s" % s: tw, "w%s" % s: w}


def arms(e, a, t=0, el=0, tw=0, w=0):
    d = arm("L", e, a, t, el, tw, w)
    d.update(arm("R", e, a, t, el, tw, w))
    return d


HANG = (5, 80, 0, 6, 0, 4)
BAS = (20, 38, 15, 30, 0, 12)        # bras bas: a low oval in front of the thighs
FIRST = (58, 22, 5, 58, 0, 12)       # an oval in front of the ribs
SECOND = (80, 76, -8, 20, 0, 6)      # open to the sides
FIFTH = (152, 42, 0, 52, 0, 10)      # an oval above the head
DEMI = (42, 74, -5, 18, 0, 8)        # low second, for the curtsy
MONA_L = (26.5, 55.4, 36.1, 87.7, 6.9, 14.0)     # forearms crossed at the waist, right hand over left wrist
MONA_R = (26.9, 50.9, 29.5, 92.8, 5.6, 8.2)
AKIMBO = (50, 118, 132, 112, 0, 30)  # fists on the hips


class Timeline:
    def __init__(self):
        self.cur = dict(kin.REST)
        self.keys = []

    def k(self, bar, *parts, **kw):
        for p in parts:
            self.cur.update(p)
        self.cur.update(kw)
        self.keys.append((bar, dict(self.cur)))

    # feet ---------------------------------------------------------------------------------------
    def root(self):
        return self.cur["rx"], self.cur["ry"], self.cur["ryaw"]

    def loc(self, lx, ly):
        """Root-local point (x to her left, y behind her is +) -> stage."""
        x, y, yaw = self.root()
        a = math.radians(yaw)
        return (x + lx * math.cos(a) - ly * math.sin(a), y + lx * math.sin(a) + ly * math.cos(a))

    def stand(self, s, lx, ly, lyaw, rel=0.0, knee=None):
        """Foot on the floor: heel at root-local (lx, ly), toes turned lyaw from her facing, `rel` = heel raise."""
        yaw = self.cur["ryaw"] + lyaw
        hx, hy = self.loc(lx, ly)
        t = np.array([hx, hy]) + fwd(yaw) * FOOT
        return {"f%sx" % s: t[0], "f%sy" % s: t[1], "f%sz" % s: 0.0, "f%syaw" % s: yaw, "f%sp" % s: rel,
                "f%spt" % s: 0.0, "k%syaw" % s: self.cur["ryaw"] + (lyaw if knee is None else knee)}

    def point(self, s, lx, ly, z, knee, lyaw=None, pt=1.0, p=0.0):
        """Pointed foot: toe tip at root-local (lx, ly, z), knee facing `knee` from her facing."""
        tx, ty = self.loc(lx, ly)
        return {"f%sx" % s: tx, "f%sy" % s: ty, "f%sz" % s: z, "f%syaw" % s: self.cur["ryaw"] + (knee if lyaw is None else lyaw),
                "f%sp" % s: p, "f%spt" % s: pt, "k%syaw" % s: self.cur["ryaw"] + knee}


def _leg(self, s, elev, heading, knee=None, ext=0.985, **body):
    """A straight, pointed leg: `elev` degrees up from hanging, toward `heading` from her facing
    (0 front, 180 behind). `body` = the pelvis values this key will also set, so the hip is where it will be."""
    P = dict(self.cur)
    P.update(body)
    hip = kin.solve(P)["thigh." + s][:3, 3]
    yaw, el = math.radians(P["ryaw"] + heading), math.radians(elev)
    d = np.array([math.sin(yaw) * math.sin(el), -math.cos(yaw) * math.sin(el), -math.cos(el)])
    toe = hip + d * (2 * kin.LEG + 0.17) * ext
    kn = P["ryaw"] + (heading if knee is None else knee)
    out = {"f%sx" % s: toe[0], "f%sy" % s: toe[1], "f%sz" % s: max(toe[2], 0.0), "f%syaw" % s: kn, "f%sp" % s: 0.0, "f%spt" % s: 1.0, "k%syaw" % s: kn}
    out.update(body)
    return out


Timeline.leg = _leg


def build():
    tl = Timeline()
    k, stand, point, leg = tl.k, tl.stand, tl.point, tl.leg
    ev = []      # sound events: (bar, kind, strength)

    # ---- pre-roll: she hangs limp in her strings -------------------------------------------------
    limp = dict(hz=-0.085, hy=0.02, hp=6, sp=24, sr=3, np=52, nr=9, ny=-6)
    k(-3.2, limp, arm("L", 4, 70, 0, 10, 0, 18), arm("R", 6, 75, 0, 14, 0, 22),
      stand("L", 0.075, -0.04, 6, rel=14), stand("R", -0.09, 0.0, -4, rel=5))
    k(0.0)
    # ---- bars 0-3: the music box wakes her -------------------------------------------------------
    k(0.33, np=34, nr=4)                       # the first note tugs her head string
    k(0.75, np=44, nr=7)
    k(1.0, np=40)
    k(1.5, np=-6, nr=0, ny=0, sp=12)           # head comes up
    k(1.9, np=-4, ny=4)
    k(2.33, ny=34, np=-2, nr=-4, sy=6)         # looks toward the window light
    k(2.66, ny=30)
    k(3.0, arm("R", 62, 28, 0, 72, 30, -20), ny=-30, np=14, nr=3, sy=-4, sp=8)   # her right hand rises on its string; she looks at it
    ev.append((2.8, "creak", 0.6))
    k(3.33, arm("R", 66, 26, 0, 64, -40, 10), np=12)     # turns the hand over
    k(3.66, arm("R", 60, 28, 0, 70, 20, -10))
    # stands up straight: knees lock, feet close to first position
    k(4.0, arms(*BAS), stand("L", 0.035, 0.0, 42), stand("R", -0.035, 0.0, -42),
      hz=0, hy=0, hp=0, sp=0, sr=0, sy=0, np=0, nr=0, ny=0)
    ev += [(3.8, "step", 0.5), (3.95, "step", 0.6)]
    # ---- bars 4-7: the portrait pose, then a curtsy ----------------------------------------------
    k(4.66, arm("L", *MONA_L), arm("R", *MONA_R), sy=-14, ny=16, nr=-3, np=2)
    k(5.66)                                               # holds it: the painting, for a bar
    k(6.0, arms(*DEMI), sy=0, ny=0, nr=0, np=0)
    k(6.33, point("R", 0.10, 0.34, 0.0, -50, p=0), hz=-0.02)     # right toe crosses behind
    ev.append((6.33, "tap", 0.5))
    k(7.0, arms(46, 80, -5, 24, 0, -8), hz=-0.20, hp=5, sp=6, np=18, nr=4)    # sinks, head bows
    k(7.3)
    k(7.66, arms(*BAS), stand("R", -0.035, 0.0, -42), hz=0, hp=0, sp=0, np=0, nr=0)
    ev.append((7.66, "step", 0.5))
    # ---- bars 8-11: plie, tendu, releve -----------------------------------------------------------
    k(8.0)
    k(8.66, arms(*FIRST), np=6)
    k(9.33, arms(54, 34, 5, 48, 0, 12), hz=-0.17, np=4)          # demi-plie, knees over the toes
    k(10.0, arms(*FIRST), np=0, hz=0)
    k(10.4, arms(*SECOND), point("R", -0.56, 0.02, 0.0, -78), ny=-22, nr=-4, sr=-3)   # tendu to the side
    ev.append((10.36, "slide", 0.5))
    k(10.9)
    k(11.0, stand("R", -0.035, 0.0, -42), ny=0, nr=0, sr=0)
    ev.append((11.0, "step", 0.35))
    k(11.4, arms(*FIFTH), stand("L", 0.035, 0.0, 42, rel=68), stand("R", -0.035, 0.0, -42, rel=68), np=-12)   # rises on pointe
    ev.append((11.36, "tap", 0.45))
    k(11.85)
    # ---- bars 12-15: arabesque -------------------------------------------------------------------
    k(12.2, stand("L", 0.035, 0.0, 30), point("R", -0.06, 0.46, 0.0, -55), arm("L", 70, 14, 0, 30, 0, 8), arm("R", 70, 80, 0, 18, 0, 6),
      np=-4, hx=0.03)
    ev.append((12.15, "step", 0.5))
    k(13.2, leg("R", 96, 180, knee=-110, hp=30, hy=-0.07, hx=0.045, hyw=-6), arm("L", 98, 8, 0, 6, 60, -6), arm("R", 84, 122, 0, 6, 60, -6),
      sp=-22, np=-16, sy=4, ny=6)
    ev.append((12.5, "creak", 0.5))
    k(13.9)
    k(14.2, stand("L", 0.035, 0.0, 30, rel=66), sp=-24)    # up on pointe, held
    k(14.2001, leg("R", 104, 180, knee=-110, hp=32))
    ev.append((14.15, "tap", 0.4))
    k(14.8)
    # down into fourth position, the wind-up
    k(15.3, stand("L", 0.035, 0.0, 38), stand("R", -0.10, 0.36, -48), arm("L", *SECOND), arm("R", 60, 20, 5, 56, 0, 12),
      hp=4, sp=2, np=0, hy=0.10, hx=0.0, hyw=0, sy=10, ny=-6, hz=-0.15)
    ev.append((15.2, "step", 0.7))
    k(15.8, sy=16, hz=-0.17)
    # ---- bars 16-17: pirouette, three turns to her right on the left pointe -----------------------
    turns, b0, b1 = 3, 16.0, 17.45
    n = turns * 12
    lx0, ly0 = tl.cur["fLx"], tl.cur["fLy"]           # the supporting toe never moves
    for i in range(n + 1):
        u = i / n
        f = u + 0.55 * (u * (1 - u)) * (0.5 - u) * 1.2          # leans in and out of the spin a little
        f = min(max(f, 0.0), 1.0)
        yaw = -360.0 * turns * f
        bar = b0 + (b1 - b0) * u
        tl.cur.update(ryaw=yaw)
        up = min(1.0, u / 0.12)
        # body stands over the supporting toe: flat, the toe is a foot length ahead; on pointe, under her
        off = FOOT * (1 - up) + 0.05 * up
        ya = math.radians(yaw)
        f2 = fwd(yaw + 38) * off
        tl.cur.update(rx=lx0 - 0.035 * math.cos(ya) - f2[0], ry=ly0 - 0.035 * math.sin(ya) - f2[1])
        spot = ((yaw + 180.0) % 360.0) - 180.0               # head spots the front, then whips round
        ny = max(-78.0, min(78.0, -spot))
        k(bar, {"fLx": lx0, "fLy": ly0, "fLz": 0.0, "fLyaw": yaw + 38, "fLp": 72 * up, "fLpt": 0.0, "kLyaw": yaw + 38},
          point("R", 0.02, -0.11, 0.47, -84, lyaw=-30, pt=0.0, p=74), arms(60, 20, 5, 62, 0, 14),
          hz=0, hy=0, hx=0, hp=0, sp=-3, sy=0, np=-4, ny=ny, hyw=0)
    base = tl.cur["ryaw"]                               # -1080: every later facing is relative to it
    ev.append((16.0, "whoosh", 0.8))
    # lands in a lunge, arms flung open
    f2 = fwd(base + 38) * FOOT
    tl.cur.update(rx=lx0 - 0.035 - f2[0], ry=ly0 - f2[1])
    k(17.75, stand("L", 0.035, 0.0, 38), stand("R", -0.16, 0.50, -46), arm("L", 86, 70, -10, 14, 0, -8), arm("R", 74, 96, -10, 16, 0, -8),
      hz=-0.13, hy=0.16, sp=-8, np=-12, ny=0, sy=-6, ryaw=base)
    ev.append((17.6, "step", 0.9))
    k(18.0)
    # ---- bars 18-19: balance, the waltz step, right then left -------------------------------------
    def balance(b, side, dist):
        s, o = ("R", "L") if side < 0 else ("L", "R")
        x0, y0, _ = tl.root()
        # 1: step to the side and sink
        tl.cur.update(rx=x0 + side * dist * 0.75)
        k(b + 0.30, stand(s, side * 0.04, 0.0, side * 40), point(o, -side * 0.30, 0.10, 0.0, -side * 50),
          arm(s, 78, 84, -8, 16, 0, 0), arm(o, 62, 8, 5, 50, 0, 10), hz=-0.10, sr=side * 9, hr=side * 4, ny=side * 24, nr=side * 8, sp=2, np=-4,
          hy=0, hp=0, sy=side * 8)
        ev.append((b + 0.24, "step", 0.6))
        # 2: the other toe behind, rise
        tl.cur.update(rx=x0 + side * dist)
        k(b + 0.62, stand(s, side * 0.02, 0.0, side * 40, rel=40), point(o, side * 0.10, 0.20, 0.0, -side * 50, p=0), hz=0.0, sr=side * 12)
        ev.append((b + 0.60, "tap", 0.4))
        # 3: down again
        k(b + 0.92, stand(s, side * 0.02, 0.0, side * 40), hz=-0.05, sr=side * 6)
        ev.append((b + 0.92, "step", 0.35))
    balance(18.0, -1, 0.42)
    balance(19.0, +1, 0.95)
    # ---- bars 20-22: run, and a leap the strings carry across the room -----------------------------
    x0, y0, _ = tl.root()
    face = base - 90                                    # she turns to run toward stage -x
    tl.cur.update(ryaw=face, rx=x0 - 0.05)
    k(20.28, stand("L", 0.09, 0.0, 8), stand("R", -0.09, 0.30, -8), arm("L", 40, 150, 0, 20), arm("R", 50, 20, 0, 40),
      hz=-0.16, hp=12, sp=6, sr=0, hr=0, ny=0, nr=0, np=-8, sy=0)
    ev.append((20.2, "step", 0.6))
    tl.cur.update(rx=x0 - 0.45)
    k(20.62, stand("R", -0.09, -0.22, -6), point("L", 0.09, 0.45, 0.16, 6, p=30, pt=0.6), arm("R", 40, 150, 0, 20), arm("L", 50, 20, 0, 40), hz=-0.07)
    ev.append((20.6, "step", 0.7))
    tl.cur.update(rx=x0 - 0.90)
    k(20.95, stand("L", 0.09, -0.26, 6), point("R", -0.09, 0.50, 0.20, -6, p=30, pt=0.6), arm("L", 30, 150, 0, 20), arm("R", 60, 20, 0, 40), hz=-0.14, hp=8)
    ev.append((20.93, "step", 0.9))
    # flight: 1.1 bars in the air, legs in a split, floating like only a marionette can
    fl0, fl1 = 21.0, 22.1
    xa, xb = x0 - 0.95, x0 - 2.45
    for i in range(1, 8):
        u = i / 8
        tl.cur.update(rx=xa + (xb - xa) * u, rz=0.50 * math.sin(math.pi * u) ** 0.8)
        sp = math.sin(math.pi * u) ** 0.6
        body = dict(hz=0.0, hp=6 + 6 * sp, hy=0)
        k(fl0 + (fl1 - fl0) * u, leg("R", 18 + 66 * sp, 0, knee=-10, **body), leg("L", 14 + 68 * sp, 180, knee=120, **body),
          arm("L", 96, 12, 0, 8, 60, -8), arm("R", 86, 100, 0, 8, 60, -8), sp=-12 * sp, np=-14)
    ev.append((21.0, "whoosh", 0.7))
    ev.append((21.05, "creak", 0.8))
    tl.cur.update(rx=xb, rz=0)
    k(22.1, stand("R", -0.06, -0.30, -10), point("L", 0.06, 0.62, 0.30, 40), hz=-0.16, hp=16, sp=-4, np=-6)
    ev.append((22.1, "step", 1.0))
    # ---- bars 22-23: she overbalances, windmills, and the strings catch her ------------------------
    tl.cur.update(rx=xb - 0.22)
    k(22.42, stand("R", -0.06, -0.34, -10), point("L", 0.08, 0.66, 0.46, 30), arm("L", 150, 60, 0, 10), arm("R", 30, 120, 0, 10),
      hp=30, sp=22, np=-20, hz=-0.12)
    tl.cur.update(rx=xb - 0.40)
    k(22.70, stand("R", -0.06, -0.40, -10, rel=40), point("L", 0.10, 0.60, 0.62, 30), arm("L", 40, 130, 0, 10), arm("R", 150, 60, 0, 10),
      hp=40, sp=30, np=-26, hz=-0.10)
    ev.append((22.70, "tap", 0.8))
    tl.cur.update(rx=xb - 0.55)
    k(22.98, stand("R", -0.06, -0.42, -10, rel=55), point("L", 0.10, 0.50, 0.74, 30), arm("L", 160, 50, 0, 10), arm("R", 50, 130, 0, 10),
      hp=48, sp=34, np=-30, hz=-0.10)
    ev.append((22.98, "tap", 0.8))
    ev.append((23.1, "twang", 1.0))
    # caught: hoisted by the strings, limbs dangling
    tl.cur.update(rx=xb - 0.52, rz=0.20, ryaw=base - 62)
    k(23.33, point("R", -0.10, -0.10, 0.34, -14, pt=0.7, p=40), point("L", 0.10, 0.05, 0.30, 14, pt=0.7, p=40),
      arm("L", 118, 62, 0, 96, 0, 50), arm("R", 124, 66, 0, 100, 0, 50), hp=4, sp=10, np=30, nr=10, hz=0.0, hy=0)
    tl.cur.update(ryaw=base - 12, rz=0.18)
    k(23.62, np=20, nr=-8)
    # set down, facing front again
    tl.cur.update(ryaw=base + 48, rz=0.0)          # turned toward the low camera for the clog dance
    k(23.95, stand("L", 0.035, 0.0, 30), stand("R", -0.035, 0.0, -30), arms(*HANG), hz=-0.05, sp=4, np=6, nr=0)
    ev += [(23.9, "step", 0.8), (23.97, "step", 0.6)]
    # ---- bars 24-25: a clog dance, heels and toes on every beat ------------------------------------
    x0, y0, _ = tl.root()
    jig_dx = 0.95 / 6
    k(24.0, arms(*AKIMBO), hz=0, sp=0, np=0)
    for i in range(6):
        b = 24.0 + i / 3 + 1 / 3
        s, o, sd = ("R", "L", -1) if i % 2 == 0 else ("L", "R", 1)
        tl.cur.update(rx=x0 + jig_dx * (i + 1))
        # hop on o; s digs its heel out front (even) or taps its toe behind (odd pair)
        if i in (0, 1, 4, 5):
            dig = point(s, sd * 0.20, -0.42, 0.0, sd * 20, lyaw=sd * 20, pt=0.0, p=-34)
            dig["f%sz" % s] = 0.075                      # heel on the floor, toes in the air
            body = dict(hp=-3, sp=-6)
        else:
            dig = point(s, sd * 0.12, 0.40, 0.0, sd * 30, pt=1.0)
            body = dict(hp=6, sp=4)
        k(b - 0.17, stand(o, -sd * 0.05, 0.0, -sd * 18), point(s, sd * 0.12, -0.05, 0.16, sd * 20, pt=0.5, p=20), hz=0.035, nr=0, sr=0)
        k(b, stand(o, -sd * 0.05, 0.0, -sd * 18), dig, body, hz=-0.075, nr=sd * 9, sr=sd * 5, ny=sd * 8, hr=sd * 3)
        ev += [(b, "clog", 1.0), (b, "tap", 0.6)]
    # stamp, stamp, ta-da
    x0 = tl.cur["rx"]
    k(26.17, stand("L", 0.10, 0.0, 26), point("R", -0.12, -0.04, 0.20, -24, pt=0.3, p=10), hz=0.0, hp=0, sp=0, nr=0, sr=0, ny=0, hr=0)
    k(26.33, stand("R", -0.12, 0.0, -26), hz=-0.07)
    ev.append((26.33, "clog", 1.0))
    k(26.50, point("L", 0.12, -0.04, 0.18, 24, pt=0.3, p=10), hz=0.0)
    k(26.66, stand("L", 0.13, 0.0, 26), arms(128, 74, -10, 12, 0, -14), hz=-0.04, sp=-10, np=-14)
    ev.append((26.66, "clog", 1.0))
    k(27.0, hz=0)
    # ---- bar 27: a wave to the portraits -----------------------------------------------------------
    k(27.33, arm("L", 14, 70, 0, 12, 0, 6), arm("R", 132, 64, 0, 62, -30, 0), sp=0, np=-4, ny=-14, nr=-8, sr=-3)
    k(27.50, tR=34)
    k(27.66, tR=-30)
    k(27.83, tR=34)
    k(28.0, tR=-20)
    # ---- bars 28-31: she walks upstage to the empty frame, a bobbing puppet walk ------------------
    x0, y0, _ = tl.root()
    gx, gy = to_stage(*FRAME_SPOT)
    heading = math.degrees(math.atan2(gx - x0, -(gy - y0)))      # facing so that fwd(yaw) points at the goal
    walk_yaw = base + ((heading - (base % 360.0) + 180.0) % 360.0 - 180.0)
    dist = math.hypot(gx - x0, gy - y0)
    steps = 8
    tl.cur.update(ryaw=walk_yaw)
    k(28.4, stand("L", 0.07, 0.0, 6), stand("R", -0.07, 0.0, -6), arms(*HANG), np=0, ny=0, nr=0, sr=0, sp=2)
    ev += [(28.3, "step", 0.5), (28.4, "step", 0.5)]
    w0, w1 = 28.5, 31.3
    stride = dist / steps
    for i in range(steps):
        b = w0 + (w1 - w0) * (i + 1) / steps
        bm = b - (w1 - w0) / steps * 0.5
        s, o, sd = ("R", "L", -1) if i % 2 == 0 else ("L", "R", 1)
        u_m, u_e = (i + 0.5) / steps, (i + 1) / steps
        # passing position: knee high, the body bobs up, the arms swing wide
        tl.cur.update(rx=x0 + (gx - x0) * u_m, ry=y0 + (gy - y0) * u_m)
        k(bm, point(s, sd * 0.08, -0.16, 0.30, sd * 4, pt=0.5, p=30), hz=0.02, sr=-sd * 4, nr=sd * 5, sy=sd * 7,
          **{"a%se" % s: 12, "a%sa" % s: 150, "e%s" % s: 10, "a%se" % o: 30, "a%sa" % o: 12, "e%s" % o: 30})
        tl.cur.update(rx=x0 + (gx - x0) * u_e, ry=y0 + (gy - y0) * u_e)
        last = i == steps - 1
        k(b, stand(s, sd * 0.07, (-stride * 0.5) if not last else 0.0, sd * 6), hz=-0.045, sr=0, nr=0, sy=0)
        ev.append((b, "step", 0.75))
    # turn to face the room (the final camera looks along the room's -y)
    final_yaw_stage = 0.0 - STAGE_YAW
    fy = walk_yaw + ((final_yaw_stage - (walk_yaw % 360.0) + 180.0) % 360.0 - 180.0)
    mid = (walk_yaw + fy) / 2
    tl.cur.update(ryaw=mid)
    k(31.66, stand("R", -0.06, 0.0, -14), arms(*HANG), hz=-0.02)
    ev.append((31.66, "step", 0.5))
    k(31.83, point("L", 0.08, 0.0, 0.10, 14, pt=0.3), hz=0.0)
    tl.cur.update(ryaw=fy)
    k(32.0, stand("L", 0.05, 0.0, 16), hz=-0.02)
    ev.append((32.0, "step", 0.5))
    k(32.2, point("R", -0.06, 0.02, 0.08, -14, pt=0.3), hz=0)
    k(32.4, stand("R", -0.05, 0.03, -16), arms(*BAS), hz=0)
    ev.append((32.4, "step", 0.45))
    # ---- bars 32-35: she becomes the painting ------------------------------------------------------
    k(33.0, arms(34, 30, 20, 60, 0, 10), np=4, hyw=-20)             # body turns three-quarter
    k(33.9, arm("L", *MONA_L), arm("R", *MONA_R), sy=-6, ny=24, nr=-3, np=3)      # hands fold, eyes back to us
    ev.append((33.85, "tap", 0.3))
    k(34.6, ny=26, np=2)
    k(40.0)
    return tl, ev, base


# ---- build once -------------------------------------------------------------------------------
CHAN = sorted(kin.REST)
_TL, EVENTS_BARS, _BASE = build()
_T = np.array([T(b) for b, _ in _TL.keys])
assert np.all(np.diff(_T) > 0), [(_TL.keys[i][0], _TL.keys[i + 1][0]) for i in np.where(np.diff(_T) <= 0)[0]]
_V = np.array([[p[c] for c in CHAN] for _, p in _TL.keys], float)
# stage -> room
_a = math.radians(STAGE_YAW)
for cx, cy in (("rx", "ry"), ("fLx", "fLy"), ("fRx", "fRy")):
    ix, iy = CHAN.index(cx), CHAN.index(cy)
    x, y = _V[:, ix].copy(), _V[:, iy].copy()
    _V[:, ix] = STAGE_O[0] + x * math.cos(_a) - y * math.sin(_a)
    _V[:, iy] = STAGE_O[1] + x * math.sin(_a) + y * math.cos(_a)
for c in ("ryaw", "fLyaw", "fRyaw", "kLyaw", "kRyaw"):
    _V[:, CHAN.index(c)] += STAGE_YAW
# monotone cubic tangents
_h = np.diff(_T)[:, None]
_d = np.diff(_V, axis=0) / _h
_M = np.zeros_like(_V)
_same = (_d[:-1] * _d[1:]) > 0
_w1 = 2 * _h[1:] + _h[:-1]
_w2 = _h[1:] + 2 * _h[:-1]
with np.errstate(divide="ignore", invalid="ignore"):
    _hm = (_w1 + _w2) / (_w1 / _d[:-1] + _w2 / _d[1:])
_M[1:-1] = np.where(_same, _hm, 0.0)
EVENTS = sorted((T(b), kind, g) for b, kind, g in EVENTS_BARS)


def raw(t):
    t = min(max(t, _T[0]), _T[-1])
    i = int(min(max(np.searchsorted(_T, t, side="right") - 1, 0), len(_T) - 2))
    h = _T[i + 1] - _T[i]
    u = (t - _T[i]) / h
    h00 = 2 * u ** 3 - 3 * u ** 2 + 1
    h10 = u ** 3 - 2 * u ** 2 + u
    h01 = -2 * u ** 3 + 3 * u ** 2
    h11 = u ** 3 - u ** 2
    v = h00 * _V[i] + h10 * h * _M[i] + h01 * _V[i + 1] + h11 * h * _M[i + 1]
    return dict(zip(CHAN, v))


def _n(t, seed):
    """Smooth seeded wobble in -1..1."""
    return (math.sin(t * 1.31 + seed * 2.1) + 0.6 * math.sin(t * 2.17 + seed * 5.3) + 0.4 * math.sin(t * 0.53 + seed * 9.7)) / 2.0


def pose(t):
    """The pose at film time t (seconds): keys plus the little life a hanging puppet has."""
    P = raw(t)
    limp = 1.0 - min(1.0, max(0.0, (t - T(1.0)) / (T(4.0) - T(1.0))))        # the pre-roll sway fades as she wakes
    still = 0.35 + 0.65 * limp
    P["sr"] += 1.6 * still * _n(t, 1)
    P["sp"] += 1.2 * still * _n(t, 2)
    P["nr"] += 1.5 * still * _n(t * 1.3, 3)
    P["ny"] += 1.2 * still * _n(t * 0.9, 4)
    P["hx"] += 0.012 * limp * math.sin(t * 1.9)
    P["hy"] += 0.008 * limp * math.sin(t * 1.4 + 1.0)
    for s, sd in (("L", 5), ("R", 6)):
        P["a%se" % s] += 1.6 * still * _n(t * 1.1, sd)
        P["e%s" % s] += 2.0 * still * _n(t * 1.2, sd + 3)
    return P


def control(t, J=None):
    """The floating control cross: centre, yaw (deg) and a small tilt (pitch, roll in deg)."""
    P = raw(t)
    pts = [raw(t - d) for d in (0.10, 0.22)]
    x = (P["rx"] + pts[0]["rx"] + pts[1]["rx"]) / 3
    y = (P["ry"] + pts[0]["ry"] + pts[1]["ry"]) / 3
    lift = P["rz"]
    z = 2.38 + 0.25 * lift + 0.25 * P["hz"]
    roll = 0.10 * (P["aLe"] - P["aRe"]) + 2.0 * _n(t, 11)
    pitch = 0.25 * P["sp"] + 0.12 * P["hp"] + 2.0 * _n(t, 12)
    return (x, y, z), P["ryaw"], pitch, roll
