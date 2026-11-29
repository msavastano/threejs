"""Builds the whole Lorekeeper scene from code: the room and desk (room.py), the voxel cast and their
rigs (vox.py, voxmesh.py), every keyframe and point cache from the choreography (choreo.py), the cameras
and the render settings. Nothing is hand-edited, so running it again gives the same .blend.

    blender -b --factory-startup --python blender/build_scene.py -- <out.blend> [--no-bake] [--engine cycles]
    (or with the bpy module: python blender/build_scene.py <out.blend> ...)
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import mk  # noqa: E402
import rig as RG  # noqa: E402
import room  # noqa: E402
import stage as S  # noqa: E402
import vox  # noqa: E402
import voxmesh  # noqa: E402

FILM = os.path.dirname(HERE)
PREP = os.path.join(FILM, "prep")
FPS = 24
SCREEN_STILL = os.path.join(FILM, "screen", "shots", "narrated.jpg")


def render_settings(engine="EEVEE", samples=24, res=(1920, 1080)):
    sc = bpy.context.scene
    r = sc.render
    r.fps = FPS
    r.resolution_x, r.resolution_y, r.resolution_percentage = res[0], res[1], 100
    if engine == "CYCLES":
        r.engine = "CYCLES"
        sc.cycles.samples = samples
        sc.cycles.use_denoising = True
    else:
        for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
            try:
                r.engine = name
                break
            except TypeError:
                continue
        e = sc.eevee
        for k, v in (("taa_render_samples", samples), ("use_raytracing", os.environ.get("LK_RT", "1") == "1"), ("ray_tracing_method", "SCREEN"),
                     ("use_shadows", True), ("shadow_ray_count", 2), ("shadow_step_count", 6), ("use_fast_gi", True),
                     ("fast_gi_method", "GLOBAL_ILLUMINATION"), ("use_gtao", True), ("use_overscan", True), ("overscan_size", 4.0),
                     ("light_threshold", 0.005)):
            if hasattr(e, k):
                try:
                    setattr(e, k, v)
                except (TypeError, ValueError):
                    pass
        if hasattr(e, "ray_tracing_options"):
            o = e.ray_tracing_options
            for k, v in (("resolution_scale", "2"), ("use_denoise", True), ("screen_trace_quality", 0.5), ("trace_max_roughness", 0.4)):
                try:
                    setattr(o, k, v)
                except (TypeError, ValueError, AttributeError):
                    pass
        r.use_motion_blur = False
    vs = sc.view_settings
    for vt in ("AgX", "Filmic"):
        try:
            vs.view_transform = vt
            break
        except TypeError:
            continue
    for look in ("AgX - Medium High Contrast", "Medium High Contrast"):
        try:
            vs.look = look
            break
        except TypeError:
            continue
    vs.exposure = 0.7
    r.image_settings.file_format = "PNG"
    r.film_transparent = False
    for ld in bpy.data.lights:
        if hasattr(ld, "use_shadow_jitter"):
            ld.use_shadow_jitter = True


def build_cast(coll, M, who=None):
    cast = {}
    for name, fn in vox.CAST.items():
        if who and name not in who:
            continue
        arr = vox.arrays(fn())
        ob, rig_ob = voxmesh.build_character(name.capitalize(), arr, coll, M["voxel"])
        cast[name] = {"arr": arr, "ob": ob, "rig": rig_ob}
    return cast


def add_camera(coll, name, pos, look, lens=35.0, fstop=4.0, focus=None):
    cd = bpy.data.cameras.new(name)
    cd.sensor_width = 36
    cd.lens = lens
    cd.clip_start, cd.clip_end = 0.01, 40
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = fstop
    cd.dof.focus_distance = (Vector(focus if focus is not None else look) - Vector(pos)).length
    cam = bpy.data.objects.new(name, cd)
    cam.location = pos
    cam.rotation_euler = (Vector(look) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    coll.objects.link(cam)
    return cam


def reset():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for block in (bpy.data.meshes, bpy.data.armatures, bpy.data.cameras, bpy.data.lights, bpy.data.actions, bpy.data.materials):
        for d in list(block):
            if d.users == 0:
                block.remove(d)


def lantern_light(coll, cast):
    """Hobb's lantern is a real light, parented to the lantern bone."""
    h = cast.get("hobb")
    if not h:
        return None
    ld = bpy.data.lights.new("LanternLight", "POINT")
    ld.energy, ld.color, ld.shadow_soft_size = 0.55, (1.0, 0.62, 0.24), 0.006
    ob = bpy.data.objects.new("LanternLight", ld)
    coll.objects.link(ob)
    ob.parent = h["rig"]
    ob.parent_type = "BONE"
    ob.parent_bone = "lantern"
    piv = h["arr"]["pivot"][h["arr"]["names"].index("lantern")]
    # bone-parented children sit at the bone's tail; the flame is 4 cells below the pivot
    ob.location = (0.0, -2.5 * vox.VOX + 0.0, 0.0)
    ob.location = Vector((0.5 * vox.VOX, (4.5 - piv[1]) * vox.VOX - 2.5 * vox.VOX, -4.0 * vox.VOX))
    return ob


def main(out=None, engine="EEVEE", bake=True):
    reset()
    coll = mk.collection("GEN_film")
    M = room.materials(SCREEN_STILL)
    R = room.build(coll, M)
    cast = build_cast(coll, M)
    lantern_light(coll, cast)
    render_settings(engine)
    os.makedirs(PREP, exist_ok=True)
    if bake:
        import bake_film
        bake_film.bake(coll, M, R, cast)
    if out:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out))
        print("saved", out)
    return coll, M, R, cast


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    out = argv[0] if argv and not argv[0].startswith("--") else None
    eng = "CYCLES" if "--engine" in argv and argv[argv.index("--engine") + 1].lower() == "cycles" else "EEVEE"
    main(out, eng, "--no-bake" not in argv)
