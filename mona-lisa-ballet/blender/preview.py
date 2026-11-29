"""A quick moving preview straight to mp4 (not resumable; for drafts):
  blender -b scene.blend --python preview.py -- <out.mp4> [WxH] [samples] [start] [end]"""
import sys
import time

import bpy

a = sys.argv[sys.argv.index("--") + 1:]
sc = bpy.context.scene
r = sc.render
w, h = (int(v) for v in (a[1] if len(a) > 1 else "640x360").split("x"))
r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
sc.eevee.taa_render_samples = int(a[2]) if len(a) > 2 else 6
if len(a) > 3:
    sc.frame_start = int(a[3])
if len(a) > 4:
    sc.frame_end = int(a[4])
for k, v in (("volumetric_tile_size", "8"), ("volumetric_samples", 48)):
    try:
        setattr(sc.eevee, k, v)
    except Exception:
        pass
try:
    r.image_settings.media_type = "VIDEO"
except Exception:
    pass
r.image_settings.file_format = "FFMPEG"
r.ffmpeg.format = "MPEG4"
r.ffmpeg.codec = "H264"
r.ffmpeg.constant_rate_factor = "MEDIUM"
r.ffmpeg.gopsize = 12
r.filepath = a[0]
t = time.time()


def tick(scene, *_):
    if scene.frame_current % 48 == 0:
        print("FRAME %d %.0fs" % (scene.frame_current, time.time() - t), flush=True)


bpy.app.handlers.render_post.append(tick)
bpy.ops.render.render(animation=True)
print("PREVIEW DONE %.0fs" % (time.time() - t), flush=True)
