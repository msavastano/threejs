"""Render a long frame range in chunks, one Blender process per chunk, and survive GPU driver resets.

A 3 GB card lost its Vulkan device 47 minutes into the first draft render: Blender kept "rendering" garbage
frames in a fraction of a second each and then crashed. This wrapper restarts Blender every --chunk frames,
kills it the moment the device is lost, throws away every frame written after that point, and carries on
until the whole range is on disk. Plain Python, no bpy: run it with any Python (Blender's bundled one works).

  python render_supervised.py <blender.exe> <scene.blend> <render_frames.py> <preview|final> <out_dir>
         --first 1 --last 2160 [--chunk 120] [--log render.log] [-- options passed to render_frames.py]

The log ends with ALL_DONE or GAVE_UP.
"""
import os
import re
import subprocess
import sys
import time

a = sys.argv[1:]
extra = []
if "--" in a:
    extra = a[a.index("--") + 1:]
    a = a[:a.index("--")]
blender, scene, script, mode, out_dir = a[:5]
opt = dict(zip(a[5::2], a[6::2]))
first, last, chunk = int(opt.get("--first", 1)), int(opt["--last"]), int(opt.get("--chunk", 120))
log = open(opt.get("--log", os.path.join(out_dir, "..", "render.log")), "a", buffering=1, errors="replace")
NOWIN = 0x08000000 if os.name == "nt" else 0


def say(s):
    log.write(s + "\n")


def path(f):
    return os.path.join(out_dir, f"f{f:04d}.png")


def good(f):
    return os.path.isfile(path(f)) and os.path.getsize(path(f)) > 0


def drop(f):
    try:
        os.remove(path(f))
    except OSError:
        pass


times, fails, t_start = [], 0, time.time()
os.makedirs(out_dir, exist_ok=True)
while True:
    missing = [f for f in range(first, last + 1) if not good(f)]
    if not missing:
        say(f"ALL_DONE {last - first + 1} frames in {int(time.time() - t_start)} s")
        break
    lo = missing[0]
    hi = min(lo + chunk - 1, last)
    for f in range(lo, hi + 1):                       # zero-byte placeholders from a crash
        if os.path.isfile(path(f)) and not good(f):
            drop(f)
    say(f"CHUNK {lo}-{hi} ({len(missing)} frames left)")
    p = subprocess.Popen([blender, "-b", scene, "--python", script, "--", mode, out_dir, "--start", str(lo), "--end", str(hi)] + extra,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", creationflags=NOWIN)
    lost, bad, done = False, [], []
    ref = sorted(times)[len(times) // 2] if times else None
    for line in p.stdout:
        line = line.rstrip()
        if "DEVICE_LOST" in line:
            if not lost:
                say("GPU device lost: stopping this chunk")
                p.kill()
            lost = True
            continue
        m = re.match(r"FRAME (\d+) ([\d.]+)s", line)
        if m:
            f, dt = int(m.group(1)), float(m.group(2))
            if lost or (ref and dt < 0.3 * ref):
                bad.append(f)
            else:
                done.append(f)
                times.append(dt)
                left = len(missing) - len(done)
                recent = times[-20:]
                eta = left * sum(recent) / len(recent)
                say(f"FRAME {f} {dt:.1f}s left {left} eta {int(eta // 3600)}h{int(eta % 3600 // 60):02d}m")
        elif "Saved:" not in line and "Time:" not in line and line.strip():
            say("  " + line[:200])
    rc = p.wait()
    if lost and done:                                 # the frame in flight when the device went is not trusted either
        bad.append(done[-1])
        bad.append(done[-1] + 1)
    for f in bad:
        drop(f)
    for f in range(lo, hi + 1):
        if os.path.isfile(path(f)) and not good(f):
            drop(f)
    if lost or rc != 0 or bad:
        fails += 1
        say(f"chunk failed (exit {rc}, {len(bad)} frames dropped), try {fails}")
        if fails > 8:
            say("GAVE_UP")
            sys.exit(1)
        time.sleep(30)
    else:
        fails = 0
