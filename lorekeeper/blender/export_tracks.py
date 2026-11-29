"""Writes what the code film and the sound need from the choreography, without Blender:
camera.json (the camera on every frame, for the floating lettering) and events.json (sound cues).

    python blender/export_tracks.py
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import choreo as C  # noqa: E402

FILM = os.path.dirname(HERE)


def cam_matrix(cam):
    """Camera-to-world rotation, columns right, up, back (Blender cameras look down -Z with +Y up)."""
    pos, look = np.asarray(cam["pos"], float), np.asarray(cam["look"], float)
    f = look - pos
    f /= np.linalg.norm(f)
    r = np.cross(f, [0.0, 0.0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    a = cam.get("roll", 0.0)
    r, u = r * math.cos(a) + u * math.sin(a), u * math.cos(a) - r * math.sin(a)
    return np.stack([r, u, -f], 1)


def camera_track():
    out = []
    for f in range(1, C.F_END + 1):
        c = C.camera(C.frame_time(f))
        Rm = cam_matrix(c)
        out.append({"p": [round(float(x), 5) for x in c["pos"]], "r": [round(float(x), 6) for x in Rm.T.ravel()], "lens": round(float(c["lens"]), 3)})
    return out


def main():
    with open(os.path.join(FILM, "camera.json"), "w") as fh:
        json.dump({"fps": C.FPS, "sensor": 36, "frames": camera_track(), "texts": [dict(t, at=list(t["at"])) for t in C.TEXTS]}, fh, separators=(",", ":"))
    with open(os.path.join(FILM, "events.json"), "w") as fh:
        json.dump({"cuts": [round(float(c), 4) for c in C.CUTS],
                   "events": [{"t": round(float(t), 4), "name": n, "pos": [round(float(x), 4) for x in p]} for t, n, p in C.EVENTS]}, fh, indent=0)
    print("wrote camera.json and events.json")


if __name__ == "__main__":
    main()
