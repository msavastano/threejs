"""Where everything stands, in metres. No bpy: the room builder, the choreography and the animatic all
read these numbers, so a prop moved here moves everywhere.

World frame: the DESK TOP is z = 0, its middle is the origin. +X runs along the desk to the right (as seen
from the chair), +Y toward the back wall, +Z up. The desk sits in the room's back-left corner.
"""
import math

import numpy as np

# ---- room ------------------------------------------------------------------------------------------------
DESK_H = 0.75                       # floor is z = -DESK_H
FLOOR = -DESK_H
CEIL = 1.72
DESK = dict(x0=-0.80, x1=0.80, y0=-0.36, y1=0.36, thick=0.035)
WALL_BACK = 0.40                    # y of the back wall
WALL_LEFT = -0.86                   # x of the left wall (the window wall)
ROOM_X1, ROOM_Y0 = 3.30, -3.60      # the far side of the room
WINDOW = dict(y0=-1.25, y1=-0.25, z0=0.10, z1=1.20)     # in the left wall, toward the chair side

# ---- laptop ----------------------------------------------------------------------------------------------
LAPTOP = dict(c=(0.10, 0.12), yaw=math.radians(-7.0), w=0.340, d=0.235, base_h=0.015,
              lid_angle=math.radians(108.0), lid_h=0.226, lid_t=0.006,
              screen_w=0.310, screen_h=0.19375, screen_drop=0.012)   # 16:10 panel, its top edge 12 mm below the lid's


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def laptop_frame():
    """(origin, R): the laptop's own frame. Origin is the middle of the hinge line on top of the base;
    its +x runs along the hinge to the right, +y to the back, +z up."""
    L = LAPTOP
    R = _rz(L["yaw"])
    o = np.array([L["c"][0], L["c"][1], L["base_h"]]) + R @ np.array([0.0, L["d"] / 2, 0.0])
    return o, R


def lid_axes():
    """Unit vectors of the open lid in world space: right, up the lid, and the screen's outward normal."""
    o, R = laptop_frame()
    a = LAPTOP["lid_angle"]
    right = R @ np.array([1.0, 0.0, 0.0])
    up = R @ np.array([0.0, -math.cos(a), math.sin(a)])       # 90 deg is upright; more tilts it back
    normal = np.cross(right, up)                              # points toward the keyboard and the viewer
    return o, right, up, normal


def screen_point(u, v, lift=0.0):
    """World position of a point on the display: u, v in 0..1 from its top-left; lift metres off the glass."""
    L = LAPTOP
    o, right, up, normal = lid_axes()
    top = L["lid_h"] - L["screen_drop"]
    return o + right * ((u - 0.5) * L["screen_w"]) + up * (top - v * L["screen_h"]) + normal * (L["lid_t"] / 2 + 0.0008 + lift)


def screen_px(x, y, lift=0.0, css=(1200.0, 750.0)):
    """World position of a point of the captured page given in its CSS pixels."""
    return screen_point(x / css[0], y / css[1], lift)


# ---- props on the desk (x, y of the centre; the builders add the rest) -------------------------------------
LAMP = dict(base=(-0.60, 0.20), head=(-0.36, 0.06, 0.40), aim=(-0.20, -0.16, 0.0))
BOOKS = dict(c=(0.56, 0.06), yaw=math.radians(14.0),
             stack=[(0.235, 0.165, 0.034, 0.0), (0.215, 0.150, 0.026, 9.0), (0.190, 0.135, 0.030, -6.0)])   # w, d, h, extra yaw (deg)
BOOKS_TOP = sum(b[2] for b in BOOKS["stack"])
MUG = dict(c=(0.60, -0.21), r=0.041, h=0.092)
CUP = dict(c=(0.42, 0.27), r=0.036, h=0.098)             # pencil cup
DIE = dict(c=(-0.43, -0.238), size=0.021)                 # a d20
PENCIL = dict(c=(-0.10, -0.275), yaw=math.radians(12.0), length=0.175, r=0.0036)
NOTEBOOK = dict(c=(-0.33, 0.15), yaw=math.radians(-8.0), w=0.150, d=0.210, h=0.012)
ERASER = dict(c=(0.33, -0.24), yaw=math.radians(25.0), size=(0.042, 0.020, 0.011))
PLANT = dict(c=(-0.69, -0.20), r=0.045, h=0.070)
CHAIR = dict(c=(-0.28, -0.98), yaw=math.radians(148.0))

# where the story plays: the open desk in front of the laptop and to its left
ARENA = dict(x0=-0.62, x1=0.44, y0=-0.32, y1=-0.04)


def in_desk(p, margin=0.0):
    return DESK["x0"] + margin <= p[0] <= DESK["x1"] - margin and DESK["y0"] + margin <= p[1] <= DESK["y1"] - margin


if __name__ == "__main__":
    o, r, u, n = lid_axes()
    print("hinge", o.round(3), "right", r.round(3), "up", u.round(3), "normal", n.round(3))
    print("screen corners", screen_point(0, 0).round(3), screen_point(1, 0).round(3), screen_point(0, 1).round(3), screen_point(1, 1).round(3))
