"""Look-dev stills from the built scene, with the shot's own camera:
  blender -b scene.blend --python stills.py -- <out_prefix> <frames, comma separated> [WxH] [samples]
Writes <out_prefix>_<frame>.jpg and prints the seconds each took."""
import sys
import time

import bpy

a = sys.argv[sys.argv.index("--") + 1:]
sc = bpy.context.scene
w, h = (int(v) for v in (a[2] if len(a) > 2 else "960x540").split("x"))
sc.render.resolution_x, sc.render.resolution_y = w, h
if len(a) > 3:
    if sc.render.engine == "CYCLES":
        sc.cycles.samples = int(a[3])
    else:
        sc.eevee.taa_render_samples = int(a[3])
sc.render.image_settings.file_format = "JPEG"
sc.render.image_settings.quality = 90
for f in a[1].split(","):
    f = int(f)
    sc.frame_set(f)
    for m in sorted(sc.timeline_markers, key=lambda m: m.frame):
        if m.frame <= f and m.camera:
            sc.camera = m.camera
    sc.render.filepath = "%s_%04d.jpg" % (a[0], f)
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print("STILL %d %.1fs" % (f, time.time() - t), flush=True)
print("STILLS DONE", flush=True)
