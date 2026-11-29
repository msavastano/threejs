"""Pack rendered PNG frames into a near-lossless mp4 with Blender's own encoder (for machines without ffmpeg):
  blender -b --factory-startup --python encode_frames.py -- <frames_dir> <out.mp4> [fps]"""
import os
import sys

import bpy

a = sys.argv[sys.argv.index("--") + 1:]
src, out = os.path.abspath(a[0]), os.path.abspath(a[1])
fps = int(a[2]) if len(a) > 2 else 24
names = sorted(n for n in os.listdir(src) if n.startswith("f") and n.endswith(".png"))
sc = bpy.context.scene
se = sc.sequence_editor_create()
strips = se.strips if hasattr(se, "strips") else se.sequences
st = strips.new_image("frames", os.path.join(src, names[0]), 1, 1)
for n in names[1:]:
    st.elements.append(n)
img = bpy.data.images.load(os.path.join(src, names[0]))
r = sc.render
r.resolution_x, r.resolution_y, r.resolution_percentage = img.size[0], img.size[1], 100
r.fps = fps
sc.frame_start, sc.frame_end = 1, len(names)
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
try:
    r.image_settings.media_type = "VIDEO"
except Exception:
    pass
r.image_settings.file_format = "FFMPEG"
r.ffmpeg.format = "MPEG4"
r.ffmpeg.codec = "H264"
r.ffmpeg.constant_rate_factor = "PERC_LOSSLESS"
r.ffmpeg.ffmpeg_preset = "GOOD"
r.ffmpeg.gopsize = 12
r.ffmpeg.audio_codec = "NONE"
r.filepath = out
bpy.ops.render.render(animation=True)
print("ENCODE DONE", len(names), "frames ->", out, flush=True)
