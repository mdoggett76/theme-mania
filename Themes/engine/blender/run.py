"""Build, render and encode any theme's Blender backdrop (themes/<slug>/blender/scene.py).

    python engine/blender/run.py <slug> build [--res 2560x1440]     build + save build/<slug>/blender/<slug>_scene.blend
    python engine/blender/run.py <slug> still <frame> <out.png>     render one frame
    python engine/blender/run.py <slug> preview <first> <last> <out.mp4>   half size, fewer samples: motion checks
    python engine/blender/run.py <slug> check                       frame N == frame 0 ? (seamless loop)
    python engine/blender/run.py <slug> anim                        all frames -> build/<slug>/blender/frames
                                                                    (resumable: frames already there are kept)
    python engine/blender/run.py <slug> encode                      frames -> build/<slug>/backdrop/<Name> Backdrop.mp4
                                                                    + still_0000/0300/0600.png
    python engine/blender/run.py <slug> render                      build at 2560x1440, anim, encode

Needs Blender (BLENDER env var, default the portable 5.3.1 in D:\\Tools\\Blender) and ffmpeg.
-y (allow scripts) lets drivers that use floor() run; rendering from the command line, not from the build script,
avoids Blender's render/driver deadlock. Aqua's backdrop predates this and still uses its own copy
(themes/aqua/blender/render.py); move it over when it's next rebuilt.
"""
import importlib.util
import os
import shutil
import subprocess
import sys

BLENDER = os.environ.get("BLENDER", r"D:\Tools\Blender\blender-5.3.1-windows-x64\blender.exe")
HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(HERE))
N = int(os.environ.get("BACKDROP_FRAMES", "1200"))
FPS = 30
STILLS = (0, N // 4, N // 2)


# The GPU choice is a Blender *preference*, not saved in the .blend: every render run must switch it on again,
# or Cycles silently renders on the CPU (about 10x slower).
GPU = ["--python-expr", f"import sys; sys.path.insert(0, {os.path.dirname(os.path.abspath(__file__))!r}); "
                        "import bltools; print('render device:', bltools.use_gpu())"]      # (Blender ignores PYTHONPATH)


def run(args, **kw):
    print(" ".join(args), flush=True)
    return subprocess.run(args, check=True, **kw)


def theme_module(slug):
    p = os.path.join(LIB, "themes", slug, "theme.py")
    if not os.path.exists(p):
        return None
    spec = importlib.util.spec_from_file_location("t", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def name_of(slug):
    m = theme_module(slug)
    return m.NAME if m else slug.capitalize()


def main(argv):
    global N, STILLS
    slug, cmd, rest = argv[0].lower(), argv[1], argv[2:]
    m = theme_module(slug)                                   # a theme may set its own loop length (BACKDROP_FRAMES)
    if "BACKDROP_FRAMES" not in os.environ and m is not None and hasattr(m, "BACKDROP_FRAMES"):
        N = int(m.BACKDROP_FRAMES)
        STILLS = (0, N // 4, N // 2)
    scene_py = os.path.join(LIB, "themes", slug, "blender", "scene.py")
    work = os.path.join(LIB, "build", slug, "blender")
    blend = os.path.join(work, f"{slug}_scene.blend")
    frames = os.environ.get("BACKDROP_FRAMES_DIR") or os.path.join(work, "frames")    # e.g. frames with a 2D pass over them
    out_dir = os.path.join(LIB, "build", slug, "backdrop")
    os.makedirs(work, exist_ok=True)
    env = dict(os.environ, BACKDROP_FRAMES=str(N), PYTHONPATH=os.pathsep.join([HERE, os.path.dirname(scene_py)]))

    def still(frame, out):
        out = os.path.abspath(out)
        base = os.path.splitext(out)[0]
        run([BLENDER, "-b", blend, "-y", *GPU, "-o", base + "_####", "-F", "PNG", "-f", str(frame)], env=env)
        made = f"{base}_{int(frame):04d}.png"
        if os.path.exists(made):
            os.replace(made, out)

    def build(res="2560x1440"):
        if not os.path.exists(scene_py):
            sys.exit(f"No scene yet: {scene_py}")
        run([BLENDER, "-b", "--factory-startup", "--python", scene_py, "--", blend, "--res", res], env=env)

    def stills():
        os.makedirs(out_dir, exist_ok=True)
        for i in STILLS:
            src, dst = os.path.join(frames, f"frame_{i:04d}.png"), os.path.join(out_dir, f"still_{i:04d}.png")
            shutil.copy2(src, dst) if os.path.exists(src) else still(i, dst)
            print("still", dst)

    if cmd == "build":
        build(rest[rest.index("--res") + 1] if "--res" in rest else "2560x1440")
    elif cmd == "still":
        still(rest[0], rest[1])
    elif cmd == "preview":
        first, last, mp4 = rest
        tmp = os.path.join(work, "preview_frames")
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        expr = ("import bpy; s=bpy.context.scene; s.render.resolution_percentage=50\n"
                "if s.render.engine=='CYCLES': s.cycles.samples=max(16, s.cycles.samples//8)\n"
                "else: s.eevee.taa_render_samples=16")
        run([BLENDER, "-b", blend, "-y", *GPU, "--python-expr", expr, "-o", os.path.join(tmp, "f_####"), "-F", "PNG",
             "-s", first, "-e", last, "-a"], env=env)
        run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-start_number", first, "-i",
             os.path.join(tmp, "f_%04d.png"), "-c:v", "libx264", "-crf", "22", "-pix_fmt", "yuv420p", mp4])
    elif cmd == "check":
        import numpy as np
        from PIL import Image
        a_p, b_p = os.path.join(work, "loop_0.png"), os.path.join(work, f"loop_{N}.png")
        still(0, a_p)
        still(N, b_p)
        d = np.abs(np.asarray(Image.open(a_p).convert("RGB")).astype(int) - np.asarray(Image.open(b_p).convert("RGB")).astype(int))
        print(f"frame {N} vs frame 0 (0 = perfect loop): max diff {d.max()}, pixels differing by >8: {int((d.max(-1) > 8).sum())}")
    elif cmd in ("anim", "render"):
        if cmd == "render":
            build()
        os.makedirs(frames, exist_ok=True)
        done = sorted(f for f in os.listdir(frames) if f.startswith("frame_") and f.endswith(".png"))
        if done:                                    # the newest may have been cut off by a restart: redo it
            os.remove(os.path.join(frames, done[-1]))
            print(f"resuming: {len(done) - 1} frames kept")
        run([BLENDER, "-b", blend, "-y", *GPU, "-o", os.path.join(frames, "frame_####"), "-F", "PNG",
             "--python-expr", "import bpy; bpy.context.scene.render.use_overwrite = False", "-a"], env=env)
        if cmd == "render":
            main([slug, "encode"])
    elif cmd == "encode":
        missing = [i for i in range(N) if not os.path.exists(os.path.join(frames, f"frame_{i:04d}.png"))]
        if missing:
            sys.exit(f"{len(missing)} frames missing (first: {missing[0]}) - run anim first")
        os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, f"{name_of(slug)} Backdrop.mp4")
        run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", os.path.join(frames, "frame_%04d.png"),
             "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-tune", "film", "-x264-params", f"keyint={FPS * 2}",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])
        print(f"wrote {out} ({os.path.getsize(out) / 1e6:.1f} MB)")
        stills()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:]) if len(sys.argv) > 2 else sys.exit(__doc__)
