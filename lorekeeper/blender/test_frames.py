"""Build the baked scene and render a few frames small, to check the bake before the long render.
    python blender/test_frames.py <out_dir> 480,1010,1350 [--res 640x360] [--samples 8] [--save scene.blend]"""
import os
import sys
import time

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_scene  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
out = argv[0]
frames = [int(x) for x in argv[1].split(",")]
res = (640, 360)
samples = 8
if "--res" in argv:
    res = tuple(int(x) for x in argv[argv.index("--res") + 1].split("x"))
if "--samples" in argv:
    samples = int(argv[argv.index("--samples") + 1])
t0 = time.time()
build_scene.main(None, "EEVEE", True)
build_scene.render_settings("EEVEE", samples, res)
print("built in", round(time.time() - t0, 1), "s")
os.makedirs(out, exist_ok=True)
if "--save" in argv:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[argv.index("--save") + 1]))
sc = bpy.context.scene
sc.render.image_settings.file_format = "JPEG"
os.makedirs(out, exist_ok=True)
for f in frames:
    t = time.time()
    sc.frame_set(f)
    sc.render.filepath = os.path.join(out, f"f{f:04d}.jpg")
    bpy.ops.render.render(write_still=True)
    print("frame", f, round(time.time() - t, 1), "s")
