"""Self-test of the packaged engine, run BY ThemeManiaEngine.exe from a throw-away copy of the staged package:

    python installer/frozen_selftest.py <out folder> [--no-build]

copies <out folder>\\stage to a temporary folder and runs this same script there with the packaged engine, on the
library inside the package. The app itself is tested by app\\ThemeMania.Tests.

NOTHING IS APPLIED TO THE PC, and nothing is downloaded from the internet:
  - any connection that is not to this PC is refused (and counted as a failure)
  - settings live in a temporary file; the "downloads" come from the parts on this disk through file:// addresses
  - no light is changed: the lighting modules are only imported
  - the ffmpeg.exe unpacked from the prepared download is hashed, never run

What it does: imports every module the engine uses from inside the exe; checks every import the engine and theme
scripts make can be met by the exe; runs engine\\motion.py; installs theme files and ffmpeg through assets.py from
local parts; talks to the engine as the app does (--serve); builds a small user theme with theme_maker through the exe
as the engine's Python, then deletes it.
"""
import ast
import hashlib
import importlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile

if not getattr(sys, "frozen", False):                 # ordinary Python: make the copy, and run this with the engine there
    if len(sys.argv) < 2 or not os.path.isfile(os.path.join(sys.argv[1], "stage", "python", "ThemeManiaEngine.exe")):
        sys.exit("usage: python installer/frozen_selftest.py <out folder of make_package.py> [--no-build]")
    out = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix="tm_selftest_", ignore_cleanup_errors=True) as copy:
        shutil.copytree(os.path.join(out, "stage"), os.path.join(copy, "app"))
        library = os.path.join(copy, "app", "library")
        open(os.path.join(library, "SELFTEST_COPY.txt"), "w").close()
        sys.exit(subprocess.run([os.path.join(copy, "app", "python", "ThemeManiaEngine.exe"), "--run-script",
                                 os.path.abspath(__file__), out, *sys.argv[2:]],
                                env=dict(os.environ, THEME_MANIA_LIBRARY=library)).returncode)

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_LIB = os.path.dirname(HERE)                       # the real library: only read (this script, a picture)
EXE_DIR = os.path.dirname(sys.executable)
LIBRARY = os.environ.get("THEME_MANIA_LIBRARY", "")   # the library inside the copy
RESULTS = []                                          # (ok, what)


def check(ok, what, detail=""):
    RESULTS.append((bool(ok), what))
    print(("  ok    " if ok else "  FAIL  ") + what + (f"  [{detail}]" if detail and not ok else ""), flush=True)
    return bool(ok)


def section(name):
    print(f"\n== {name}", flush=True)


def attempt(what, fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        check(False, what, repr(e))
        return None


# "--run-script" puts this script's folder first on the search path, and that folder holds the app's source: take it
# off again, or the source files would be loaded instead of the modules inside the exe (PyInstaller 6 finds its
# modules through the search path, so a folder in front of it wins)
sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.abspath(p)) != os.path.normcase(HERE)]
if not os.path.exists(os.path.join(LIBRARY, "SELFTEST_COPY.txt")):
    sys.exit("this engine is not in a self-test copy of the package: nothing was done")
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
OUT = os.path.abspath(ARGS[0])
PUBLISH = os.path.join(OUT, "publish")
TMP = tempfile.mkdtemp(prefix="tm_frozen_selftest_")
os.environ["THEME_MANIA_SETTINGS"] = os.path.join(TMP, "settings.json")       # never the real settings
os.environ["MANIA_SHARED"] = os.path.join(TMP, "Mania")                       # never the Mania suite's real shared folder
os.environ["THEME_MANIA_ASSET_BASE"] = "file:///" + PUBLISH.replace("\\", "/").replace(" ", "%20")   # read by assets.py
os.environ.pop("THEME_FFMPEG", None)

# ---------------------------------------------------------------------- no internet
import socket                                          # noqa: E402

BLOCKED = []
_real_connect = socket.socket.connect
_real_getaddrinfo = socket.getaddrinfo
LOCAL = ("127.0.0.1", "localhost", "::1")


def _connect(self, address):
    host = address[0] if isinstance(address, tuple) else address
    if host not in LOCAL:
        BLOCKED.append(str(address))
        raise OSError(f"self-test: no connections beyond this PC ({address})")
    return _real_connect(self, address)


def _getaddrinfo(host, *a, **k):
    if host not in LOCAL:
        BLOCKED.append(str(host))
        raise socket.gaierror(f"self-test: no look-ups beyond this PC ({host})")
    return _real_getaddrinfo(host, *a, **k)


socket.socket.connect = _connect
socket.getaddrinfo = _getaddrinfo

# ---------------------------------------------------------------------- 1. every module, from inside the exe
section("modules inside the exe")
APP_MODULES = ["assets", "release", "theme_maker", "creator", "previews", "ai_engine", "shared_ai", "rgb_gamesense", "rgb_logitech"]
OTHER = ["numpy", "PIL.Image", "PIL.ImageFilter", "PIL.ImageFont", "PIL.ImageDraw", "PIL.ImageChops",
         "PIL.ImageOps", "PIL.ImageColor", "PIL.PngImagePlugin", "PIL.JpegImagePlugin",
         "PIL.BmpImagePlugin", "PIL.IcoImagePlugin", "PIL.WebPImagePlugin", "PIL.GifImagePlugin",
         "colorsys", "wave", "zipfile", "xml.dom.minidom", "xml.sax.saxutils", "xml.etree.ElementTree", "argparse",
         "base64", "hashlib", "urllib.request", "urllib.parse", "ssl", "sqlite3", "concurrent.futures", "runpy",
         "tempfile", "queue", "threading", "ctypes", "ctypes.wintypes", "http.client", "socket", "struct",
         "configparser", "glob", "winreg", "json", "datetime", "dataclasses", "math", "random", "re", "shutil",
         "subprocess", "io", "time", "uuid", "csv", "fnmatch", "copy", "itertools", "functools", "collections"]
inside = os.path.normcase(os.path.join(EXE_DIR, "_internal"))
for name in APP_MODULES + OTHER:
    try:
        mod = importlib.import_module(name)
        origin = os.path.normcase(str(getattr(mod, "__file__", "") or ""))
        frozen = (not origin) or not os.path.isabs(origin) or origin.startswith(inside)
        check(frozen, f"import {name}", f"came from {origin}")
    except Exception as e:  # noqa: BLE001
        check(False, f"import {name}", repr(e))


def imports_of(path):
    tree = ast.parse(open(path, encoding="utf-8-sig").read(), path)
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            out.add(node.module)
    return out


# every import statement in the app's own source files (anywhere in them: at the top or inside a function)
NOT_THE_APP = ("make_package.py", "publish_release.py", "frozen_selftest.py")
app_sources = [f for f in sorted(os.listdir(HERE)) if f.endswith(".py") and not f.startswith("test_") and f not in NOT_THE_APP]
wanted = {}
for f in app_sources:
    for name in imports_of(os.path.join(HERE, f)):
        wanted.setdefault(name, []).append(f)
lost = {}
for name in sorted(wanted):
    if name == "motion":                               # engine\motion.py: loaded from the engine folder (below)
        continue
    try:
        importlib.import_module(name)
    except Exception as e:  # noqa: BLE001
        lost[name] = f"{e!r} (imported by {', '.join(wanted[name])})"
check(not lost, f"{len(app_sources)} app source files: all {len(wanted)} modules they import anywhere are in the exe",
      "; ".join(f"{k}: {v}" for k, v in lost.items()))
import ssl                                             # noqa: E402
attempt("ssl can make a context (certificates load)", lambda: check(ssl.create_default_context() is not None,
                                                                    "ssl can make a context (certificates load)"))

# ---------------------------------------------------------------------- 2. what the engine and theme scripts import
section("imports made by the scripts the exe runs (engine\\*.py, themes\\*\\*.py)")

scripts = []
for folder in [os.path.join(LIBRARY, "engine")] + [os.path.join(LIBRARY, "themes", s) for s in sorted(os.listdir(os.path.join(LIBRARY, "themes")))]:
    scripts += [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.endswith(".py")]
local = {os.path.splitext(os.path.basename(p))[0] for p in scripts}
BUILD_PC_ONLY = {"bpy", "bmesh", "mathutils", "bltools", "gnkit", "bpy_extras"}      # Blender's own: never on a user's PC
missing = {}
for p in scripts:
    try:
        for name in sorted(imports_of(p)):
            top = name.split(".")[0]
            if top in local or top in BUILD_PC_ONLY:
                continue
            try:
                found = importlib.util.find_spec(name) is not None
            except Exception:  # noqa: BLE001
                found = False
            if not found:
                missing.setdefault(name, []).append(os.path.relpath(p, LIBRARY))
    except SyntaxError as e:
        check(False, f"{os.path.relpath(p, LIBRARY)} parses", repr(e))
check(not missing, f"{len(scripts)} scripts: every module they import is in the exe",
      "; ".join(f"{k} (needed by {', '.join(v[:3])})" for k, v in missing.items()))
for k, v in missing.items():
    print(f"        missing {k}: {', '.join(v)}")

# ---------------------------------------------------------------------- 3. engine\motion.py
section("engine\\motion.py")
from PIL import Image                                  # noqa: E402

import theme_maker as m                                # noqa: E402

check(os.path.normcase(m.LIB) == os.path.normcase(LIBRARY), "theme_maker's library is the self-test copy", m.LIB)
PICTURE = os.path.join(TMP, "picture.png")
src_pic = os.path.join(LIBRARY, "build", "glacial", "backdrop", "still_0300.png")
im = Image.open(src_pic).convert("RGB").resize((640, 360))
im.save(PICTURE)


def run_motion():
    if m.ENGINE not in sys.path:
        sys.path.insert(0, m.ENGINE)                   # as engine_host does
    import motion
    check(os.path.normcase(motion.__file__).startswith(os.path.normcase(m.ENGINE)), "motion.py loads from the package's engine folder")
    mo = motion.Motion(PICTURE, list(m.EFFECTS), 4, 15, (480, 270), 0.5)
    a, b = mo.frame(0), mo.frame(mo.N // 2)
    check(a.size == (480, 270) and a.tobytes() != b.tobytes(), f"Motion draws frames with all {len(m.EFFECTS)} effects ({mo.N} frames in the loop)")


attempt("engine\\motion.py runs", run_motion)

# ---------------------------------------------------------------------- 4. theme files and ffmpeg through assets.py
section("downloads, from the parts on this disk (file://)")
import assets                                          # noqa: E402

check(assets.TEST_BASE.startswith("file:///"), "assets.py is pointed at the local parts, not GitHub", assets.TEST_BASE)
FILES = json.load(open(os.path.join(LIBRARY, "theme_files.json"), encoding="utf-8"))


def sha(path):
    return assets.sha256_file(path)


def theme_downloads():
    n = 0
    for slug, parts in FILES.items():
        if slug == "tools":
            continue
        item = parts["Sounds"][0]
        bdir = os.path.join(TMP, "lib", "build", slug)
        assets.install_item("nobody/nothing", bdir, item)
        if not (assets.item_present(bdir, item) and os.path.exists(os.path.join(bdir, "sounds", "scheme.json"))):
            check(False, f"{slug}: sounds unpack and are recognised")
        n += 1
    check(True, f"{n} themes: the sounds download, unpack and are recognised as present")
    for slug in ("jurassic", "eclipse"):
        item = FILES[slug]["DeskScapes"][0]
        bdir = os.path.join(TMP, "lib", "build", slug)
        assets.install_item("nobody/nothing", bdir, item)
        dest = os.path.join(bdir, item["dest"])
        check(sha(dest) == item["sha256"] and assets.item_present(bdir, FILES[slug]["Screensaver"][0]),
              f"{slug}: the backdrop video ({item['size'] / 1e6:.0f} MB) arrives whole, and serves the screensaver too")
        os.remove(dest)


attempt("theme files install from local parts", theme_downloads)


def ffmpeg_download():
    import creator
    items = creator.ffmpeg_items(FILES)
    if not check(len(items) == 1 and items[0]["kind"] == "zip", "theme_files.json has a tools/ffmpeg entry that ensure_ffmpeg accepts"):
        return
    lib = os.path.join(TMP, "ffmpeg_lib")
    os.makedirs(lib)
    real = m.find_ffmpeg
    m.find_ffmpeg = lambda: None                       # as on a PC with no ffmpeg
    seen = []
    try:
        exe = creator.ensure_ffmpeg(lambda d, t: seen.append((d, t)), theme_files=FILES, library=lib, repo="nobody/nothing")
    finally:
        m.find_ffmpeg = real
    check(os.path.normcase(exe) == os.path.normcase(os.path.join(lib, "ffmpeg", "ffmpeg.exe")), "ensure_ffmpeg puts ffmpeg.exe in <library>\\ffmpeg")
    with zipfile.ZipFile(os.path.join(SRC_LIB, "shared", "tools", "ffmpeg", "ffmpeg.zip")) as z:
        want = hashlib.sha256(z.read("ffmpeg.exe")).hexdigest()
    check(sha(exe) == want, "the unpacked ffmpeg.exe is byte for byte the one in the prepared zip (hashed, not run)")
    check(all(os.path.exists(os.path.join(lib, "ffmpeg", f)) for f in ("LICENSE", "README.txt", "SOURCE.txt")),
          "FFmpeg's licence text, README and source note arrive beside it")
    check(seen and seen[-1][0] == seen[-1][1] == items[0]["size"], "progress is reported up to the full size")
    check(not os.path.exists(os.path.join(lib, ".downloads", "ffmpeg.zip")), "the downloaded zip is removed after unpacking")
    shutil.rmtree(lib, ignore_errors=True)


if "tools" in FILES:
    attempt("ffmpeg installs from local parts", ffmpeg_download)
else:
    print("  (no tools/ffmpeg entry in this package: not tested)")

# ---------------------------------------------------------------------- 5. the engine as the app uses it
section("the engine, spoken to as the app does (--serve)")


def talk():
    p = subprocess.Popen([sys.executable, "--serve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def ask(number, call, **args):
        p.stdin.write(json.dumps(dict(id=number, call=call, args=args)).encode("utf-8") + b"\n")
        p.stdin.flush()
        while True:
            m_ = json.loads(p.stdout.readline())
            if "event" not in m_:
                return m_.get("result", m_)
    hello = ask(1, "hello")
    check(os.path.normcase(hello["library"]) == os.path.normcase(LIBRARY), "it works on the library in the copy", hello["library"])
    got_ = ask(2, "expand", seeds=hello["default_seeds"])
    check("TINT_EDGE" in got_["palette"], "it works out a palette")
    sizes = dict(view=[832, 468], emblem=37, task_icon=28, desk_icon=46, pointer=34)
    got_ = ask(3, "preview", slug="glacial", sizes=sizes, out=os.path.join(TMP, "preview"))
    check(os.path.isfile(got_["files"]["backdrop"]) and got_["files"]["task"], "it makes the pieces of a preview")
    check(isinstance(ask(4, "ai_state"), dict), "it knows the state of the AI")
    p.stdin.close()
    check(p.wait(30) == 0, "it ends when the app goes")


attempt("the engine answers", talk)

# ---------------------------------------------------------------------- 6. a user theme, built by the exe
NAME = "Zz Frozen Selftest"
if "--no-build" in sys.argv:
    print("\n(--no-build: the user-theme build was left out)")
else:
    section("a small user theme, built through the exe as the engine's Python")

    def build():
        slug = m.slug_for(NAME)
        if m.is_user_theme(slug):
            m.delete_theme(slug)
        ff = m.find_ffmpeg()
        check(bool(ff), "ffmpeg is on this PC for the build (the installed one on PATH; the downloaded zip is not used)", str(ff))
        seeds = m.seeds_from_picture(PICTURE)
        check(set(m.SEED_NAMES) <= set(seeds), "colours are taken from a picture")
        slug = m.create_theme(NAME, seeds, {"picture": PICTURE})
        check(os.path.exists(os.path.join(LIBRARY, "themes", slug, "user_theme.json")), f"the theme is written into the copy ({slug})")
        env = m.build_env()
        check(os.path.normcase(env.get("THEME_PYTHON", "")) == os.path.normcase(sys.executable), "the build's Python is the exe itself")
        check(os.path.isfile(env.get("THEME_BUILDER", "")), "the builder for the C# steps is beside the app", env.get("THEME_BUILDER", ""))
        t0 = time.time()
        lines = []
        try:
            r = m.build_theme(slug, progress=lambda i, n, text: print(f"        [{i}/{n}] {text}", flush=True), log=lines.append)
        except m.BuildError as e:
            print("\n".join("        " + ln for ln in lines[-40:]))
            check(False, "every build step finishes", str(e)[:600])
            return slug
        check(True, f"all {len(m.STEPS)} build steps finished ({time.time() - t0:.0f} s)")
        check(not r["missing"], "everything installing needs was built", ", ".join(r["missing"]))
        check(r["contrast_ok"] is True, "the contrast check ran through the exe and passed", "\n".join(r["contrast"][-6:]))
        b = r["build"]
        wba = os.path.join(b, f"{NAME}.wba")
        if os.path.exists(wba):
            fonts = [n for n in zipfile.ZipFile(wba).namelist() if n.lower().endswith((".ttf", ".otf", ".ttc", ".fon"))]
            check(not fonts, "the built skin carries no font files", ", ".join(fonts))
        scr = os.path.join(LIBRARY, "shared", "screensaver", "ThemeMania.scr")
        check(os.path.exists(scr), "the screensaver program is still in place")
        z = os.path.join(TMP, "export.tmtheme")
        attempt("export", lambda: (m.export_theme(slug, z), check(os.path.getsize(z) > 1000, "the theme exports to a file")))
        return slug

    slug = attempt("the user-theme build", build)
    if slug:
        attempt("delete", lambda: (m.delete_theme(slug), check(
            not os.path.exists(os.path.join(LIBRARY, "themes", slug)) and not os.path.exists(os.path.join(LIBRARY, "build", slug)),
            "the test theme and its build are deleted again")))

# ---------------------------------------------------------------------- the end
section("summary")
check(not BLOCKED, "nothing tried to reach beyond this PC", ", ".join(BLOCKED[:8]))
outside = sorted(n for n, mod in list(sys.modules.items())
                 if getattr(mod, "__file__", None) and os.path.isabs(mod.__file__)
                 and not os.path.normcase(mod.__file__).startswith((os.path.normcase(EXE_DIR), os.path.normcase(LIBRARY)))
                 and n != "__main__")
check(not outside, "every module came from inside the package", ", ".join(outside))
shutil.rmtree(TMP, ignore_errors=True)
bad = [w for ok, w in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(bad)} of {len(RESULTS)} checks passed" + ("" if not bad else ":\n  FAILED: " + "\n  FAILED: ".join(bad)))
sys.exit(1 if bad else 0)
