"""Self-test of the packaged app, run BY the frozen ThemeMania.exe from a throw-away copy of the staged package:

    <copy>\\ThemeMania.exe --run-script <library>\\installer\\frozen_selftest.py <rehearsal out folder> [--no-build]

(make the copy first: copy build\\<out>\\stage to another folder and put an empty SELFTEST_COPY.txt in it; this
script refuses to run anywhere else, so it can never write into the staged package or an installed app.)

NOTHING IS APPLIED TO THE PC, and nothing is downloaded from the internet:
  - any connection that is not to this PC is refused (and counted as a failure); updater.startup is never called,
    so GitHub is not asked about updates
  - App.apply, the check of the PC (Setup-Theme.ps1 -Check), the Startup shortcut and the notification-area icon
    are stand-ins; SteelSeries GG and Logitech G HUB are never spoken to (the real modules are only imported,
    then replaced by stand-ins before the main window loads them)
  - settings live in a temporary file; the "downloads" come from the parts on this disk through file:// addresses
  - the ffmpeg.exe unpacked from the prepared download is hashed, never run

What it does: imports every module the app uses from inside the exe; checks every import the engine and theme
scripts make can be met by the exe; runs engine\\motion.py; builds the main window and every other window off screen;
reads the icon out of the exe; installs theme files and ffmpeg through assets.py from local parts; builds a small
user theme with theme_maker through the exe as the engine's Python, then deletes it.
"""
import ast
import hashlib
import importlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_LIB = os.path.dirname(HERE)                       # the real library: only read (this script, a picture)
EXE_DIR = os.path.dirname(sys.executable)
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
if not getattr(sys, "frozen", False):
    sys.exit("run this with the frozen ThemeMania.exe (--run-script), not with Python")
if not os.path.exists(os.path.join(EXE_DIR, "SELFTEST_COPY.txt")):
    sys.exit("this exe is not in a self-test copy of the package (no SELFTEST_COPY.txt beside it): nothing was done")
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
OUT = os.path.abspath(ARGS[0]) if ARGS else os.path.dirname(EXE_DIR)
PUBLISH = os.path.join(OUT, "publish")
TMP = tempfile.mkdtemp(prefix="tm_frozen_selftest_")
os.environ["THEME_MANIA_SETTINGS"] = os.path.join(TMP, "settings.json")       # never the real settings
os.environ["THEME_MANIA_STARTUP"] = os.path.join(TMP, "Startup")              # never the real Startup folder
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
APP_MODULES = ["updater", "assets", "theme_maker", "ai_engine", "shared_ai", "creator_ui", "ai_settings_ui", "ui_kit", "app_features",
               "app_settings", "autostart", "mock_desktop", "preview_ui", "schedule", "schedule_ui", "result_ui",
               "prompt_ui", "tray", "rgb_gamesense", "rgb_logitech"]
OTHER = ["numpy", "PIL.Image", "PIL.ImageTk", "PIL.ImageFilter", "PIL.ImageFont", "PIL.ImageDraw", "PIL.ImageChops",
         "PIL.ImageOps", "PIL.ImageColor", "PIL.PngImagePlugin", "PIL.JpegImagePlugin",
         "PIL.BmpImagePlugin", "PIL.IcoImagePlugin", "PIL.WebPImagePlugin", "PIL.GifImagePlugin",
         "tkinter", "tkinter.ttk", "tkinter.colorchooser", "tkinter.filedialog", "tkinter.messagebox",
         "colorsys", "wave", "zipfile", "xml.dom.minidom", "xml.sax.saxutils", "xml.etree.ElementTree", "argparse",
         "base64", "hashlib", "urllib.request", "urllib.parse", "ssl", "sqlite3", "concurrent.futures", "runpy",
         "tempfile", "webbrowser", "queue", "threading", "ctypes", "ctypes.wintypes", "http.client", "socket", "struct",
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
for folder in [os.path.join(EXE_DIR, "engine")] + [os.path.join(EXE_DIR, "themes", s) for s in sorted(os.listdir(os.path.join(EXE_DIR, "themes")))]:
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
                missing.setdefault(name, []).append(os.path.relpath(p, EXE_DIR))
    except SyntaxError as e:
        check(False, f"{os.path.relpath(p, EXE_DIR)} parses", repr(e))
check(not missing, f"{len(scripts)} scripts: every module they import is in the exe",
      "; ".join(f"{k} (needed by {', '.join(v[:3])})" for k, v in missing.items()))
for k, v in missing.items():
    print(f"        missing {k}: {', '.join(v)}")

# ---------------------------------------------------------------------- 3. engine\motion.py
section("engine\\motion.py")
from PIL import Image                                  # noqa: E402

import theme_maker as m                                # noqa: E402

check(os.path.normcase(m.LIB) == os.path.normcase(EXE_DIR), "theme_maker's library is the self-test copy", m.LIB)
PICTURE = os.path.join(TMP, "picture.png")
src_pic = os.path.join(EXE_DIR, "build", "glacial", "backdrop", "still_0300.png")
im = Image.open(src_pic).convert("RGB").resize((640, 360))
im.save(PICTURE)


def run_motion():
    if m.ENGINE not in sys.path:
        sys.path.insert(0, m.ENGINE)                   # as creator_ui does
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
FILES = json.load(open(os.path.join(EXE_DIR, "theme_files.json"), encoding="utf-8"))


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
    import creator_ui
    items = creator_ui.ffmpeg_items(FILES)
    if not check(len(items) == 1 and items[0]["kind"] == "zip", "theme_files.json has a tools/ffmpeg entry that ensure_ffmpeg accepts"):
        return
    lib = os.path.join(TMP, "ffmpeg_lib")
    os.makedirs(lib)
    real = m.find_ffmpeg
    m.find_ffmpeg = lambda: None                       # as on a PC with no ffmpeg
    seen = []
    try:
        exe = creator_ui.ensure_ffmpeg(lambda d, t: seen.append((d, t)), theme_files=FILES, library=lib, repo="nobody/nothing")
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

# ---------------------------------------------------------------------- 5. the windows, off screen
section("the windows (off screen, with stand-ins for everything that changes the PC)")
import ctypes                                          # noqa: E402
import tkinter as tk                                   # noqa: E402

import ui_kit                                          # noqa: E402

CALLS = []


class FakeKeeper:
    state, last_error = "on", ""


class FakeRgb:
    """stands in for rgb_gamesense / rgb_logitech: notes the calls, sends nothing anywhere"""

    def __init__(self, name):
        self.name = name

    def available(self, *a, **k):
        return False

    def installed(self, *a, **k):
        return False

    def apply(self, slug, **k):
        CALLS.append((self.name, "apply", slug))
        return FakeKeeper()

    def stop(self, *a):
        CALLS.append((self.name, "stop"))
        return True


sys.modules["rgb_gamesense"] = FakeRgb("rgb_gamesense")      # the real ones were imported above, and only imported
sys.modules["rgb_logitech"] = FakeRgb("rgb_logitech")
import autostart                                       # noqa: E402
import tray                                            # noqa: E402

autostart.set_start_with_windows = lambda *a, **k: CALLS.append(("autostart", a, k))
tray.TrayIcon.start = lambda self, *a, **k: CALLS.append(("tray", "start"))
import subprocess                                      # noqa: E402

_real_popen = subprocess.Popen


class NoSetup(_real_popen):
    """Setup-Theme.ps1 must never be started by this test."""

    def __init__(self, args, *a, **k):
        text = " ".join(map(str, args)) if isinstance(args, (list, tuple)) else str(args)
        if "Setup-Theme.ps1" in text:
            CALLS.append(("setup", text))
            raise OSError("self-test: Setup-Theme.ps1 is not to be run")
        super().__init__(args, *a, **k)


def windows():
    ui_kit.QUIET = True
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-alpha", 0.0)                     # there, and drawn, but not seen
    root.geometry("1000x900+40+40")
    root.lower()
    # theme_mania.py itself is the exe's start-up script, which cannot be imported from the exe: load the same
    # source file by its path (everything IT imports still comes from inside the exe)
    spec = importlib.util.spec_from_file_location("theme_mania", os.path.join(HERE, "theme_mania.py"))
    tm = importlib.util.module_from_spec(spec)
    sys.modules["theme_mania"] = tm
    spec.loader.exec_module(tm)
    check(os.path.normcase(tm.LIB) == os.path.normcase(EXE_DIR) and tm.FROZEN, "theme_mania finds the library beside the exe")
    check(len(tm.THEME_FILES) >= 1, "theme_files.json is read")
    applied = []

    def stand_in_apply(self, theme=None, parts=None, quiet=False):
        applied.append((theme or self.theme)["slug"])
        return False

    def fake_rows(self):
        self.show_rows(dict(name=self.theme["name"], parts=[
            dict(part=p, label=p, ready=True, installed=True, note="") for p in tm.PART_ORDER]))
    tm.App.apply = stand_in_apply
    tm.App.refresh = fake_rows
    tm.PS = ["cmd.exe", "/c", "echo", "stand-in:"]
    subprocess.Popen = NoSetup

    def settle(seconds=0.6, *wins):
        end = time.time() + seconds
        limit = time.time() + 60
        while time.time() < end or (any((not w.closed) and (w.jobs or not w.q.empty()) for w in wins) and time.time() < limit):
            root.update()
            time.sleep(0.01)

    themes = tm.built_themes()
    check(len(themes) == len(os.listdir(os.path.join(EXE_DIR, "themes"))), f"the theme list has all {len(themes)} packaged themes",
          ", ".join(t["slug"] for t in themes))
    app = tm.App(root)
    check(app.creator is not None, "the theme creator attached to the main window (creator_ui.attach)")
    check(app.features is not None, "Preview, Schedule and the notification-area options attached (app_features.attach)")
    settle()
    for i, t in enumerate(app.themes):
        app.select_theme(i)
        root.update()
        want_credits = bool((t.get("credits") or {}).get("items"))
        if bool(app.credits.winfo_children()) != want_credits or app.photo is None:
            check(False, f"{t['slug']}: picture and credits show in the main window")
    check(True, f"all {len(app.themes)} themes were selected in turn: each paints, with its picture and credits")
    names = [t["slug"] for t in app.themes]
    for slug in ("aqua", "jurassic"):
        app.select_theme(names.index(slug))
        root.update()
        words = [w.cget("text") for w in app.credits.winfo_children() if isinstance(w, tk.Label)]
        check(len(words) >= 3 and any("by " in w for w in words), f"{slug}: the credits are listed ({len(words) - 2} lines or so)")
    todo = tm.downloads_for(app.theme, ["DeskScapes", "Screensaver", "Sounds"])
    check(len(todo) == 2 and sorted(len(u) for _i, u in todo) == [1, 2],
          "Jurassic needs two downloads for backdrop, screensaver and sounds (the video once)")
    f, hooks = app.features, app.creator

    def opened(what, make):
        try:
            w = make()
            settle(0.8, w)
            ok = w is not None and not w.closed and w.win.winfo_exists()
            check(ok, f"{what} opens")
            return w
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            check(False, f"{what} opens", repr(e))
            return None

    def shut(w):
        if w is not None:
            try:
                w.confirm = lambda *a, **k: True
                ui_kit.Window.close(w)
                root.update()
            except Exception:  # noqa: BLE001
                traceback.print_exc()

    if f:
        w = opened("Preview", f.preview)
        if w is not None:
            settle(3.0, w)
        shut(w)
        shut(opened("Schedule", f.schedule))
        shut(opened("the Windows Terminal prompt help", lambda: f.prompt_help("Windows PowerShell 5.1")))
        check(f.tray is None and not [c for c in CALLS if c[0] in ("tray", "autostart", "setup")],
              "no notification-area icon, Startup shortcut or setup was started", str(CALLS))
        check(isinstance(f.apply_args(), list), "the Monitors choice gives its option for Setup-Theme.ps1", str(f.apply_args()))
    if hooks:
        shut(opened("Settings > AI Engine", hooks.settings))
        wz = opened("Create a theme (the wizard)", hooks.create)
        if wz is not None:
            for page in range(1, len(wz.PAGES)):
                try:
                    wz.go(page)
                    settle(0.6, wz)
                except Exception as e:  # noqa: BLE001
                    traceback.print_exc()
                    check(False, f"the wizard's page {page + 1} ({wz.PAGES[page][1]}) shows", repr(e))
                    break
            else:
                check(True, f"the wizard's {len(wz.PAGES)} pages all show")
        shut(wz)
    import result_ui
    log = ("WindowBlinds  ok\nSounds  FAILED  no sound files\n\nStill to do by hand:\n  1. Click Apply in WindowBlinds.\n")
    shut(opened("the result window", lambda: result_ui.ResultWindow(root, app.colours, "Glacial", result_ui.read_log(log), False,
                                                                     ["sounds (not applied)"], {"Sounds": "Sound scheme"}).show()))
    import mock_desktop
    cv = tk.Canvas(root, width=470, height=304)
    mock_desktop.draw(cv, m.expand(m.DEFAULT_SEEDS), (470, 304))
    check(len(cv.find_all()) > 20, "the mock desktop draws")
    check(not applied, "nothing was applied", str(applied))
    # the icon inside the exe
    handle, own = tray.load_icon(sys.executable)
    check(bool(handle) and own, "the notification-area icon is read out of ThemeMania.exe")
    if handle and own:
        ctypes.windll.user32.DestroyIcon(ctypes.c_void_p(handle))
    try:
        root.iconbitmap(tm.art_file("icon.ico") or sys.executable)
        check(tm.art_file("icon.ico") is not None and tm.art_file("logo.png") is not None, "art\\icon.ico and art\\logo.png are found")
    except Exception as e:  # noqa: BLE001
        check(False, "the window icon loads", repr(e))
    import updater
    rel = updater.load_release(EXE_DIR)
    check(rel.get("repo") and rel.get("version"), f"release.json is read (version {rel.get('version')}); GitHub was not asked")
    rows = [tm.art_file(f"splash_row{i}.jpg") for i in (1, 2, 3)]
    check(all(rows), "the splash's three picture rows are in the package")
    # Velopack and the library's place (paths.py); this copy was not installed by Velopack, so it is its own library
    import paths
    import velopack
    check(hasattr(velopack, "UpdateManager") and hasattr(velopack, "GithubSource"), "Velopack's update manager is in the package")
    check(not paths.installed() and os.path.normcase(tm.LIB) == os.path.normcase(EXE_DIR),
          "a copy that Velopack did not install uses the folder of the exe as its library")
    # the theme catalogue for the other Mania programs (suite.py, engine\\catalogue.py), written to the test folder
    import json as _json
    import suite
    done = suite.refresh(tm.LIB, rel.get("version"))
    shared = os.environ["MANIA_SHARED"]
    try:
        cat = _json.load(open(os.path.join(shared, "themes.json"), encoding="utf-8"))
        reg = _json.load(open(os.path.join(shared, "suite.json"), encoding="utf-8"))
    except (OSError, ValueError) as e:
        cat, reg = {"themes": []}, {"error": repr(e)}
    check(done and len(cat["themes"]) >= 15 and all(len(t["colours"]) == 19 for t in cat["themes"]),
          f"the theme catalogue is written for the other Mania programs ({len(cat['themes'])} themes)")
    check(reg.get("programs", {}).get("theme-mania", {}).get("version") == rel.get("version"),
          "Theme Mania notes itself in the Mania suite's register", str(reg)[:200])
    label = tm.version_label()
    check(label.startswith("V") and app.version.cget("text") == label, f"the window shows the version in its corner ({label})")
    return tm, app, root, settle


got = attempt("the windows", windows)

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
        check(os.path.exists(os.path.join(EXE_DIR, "themes", slug, "user_theme.json")), f"the theme is written into the copy ({slug})")
        env = m.build_env()
        check(os.path.normcase(env.get("THEME_PYTHON", "")) == os.path.normcase(sys.executable), "the build's Python is the exe itself")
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
        scr = os.path.join(EXE_DIR, "shared", "screensaver", "ThemeMania.scr")
        check(os.path.exists(scr), "the screensaver program is still in place")
        if got:
            tm = got[0]
            check(slug in [t["slug"] for t in tm.built_themes()], "the new theme is in the app's theme list")
        z = os.path.join(TMP, "export.tmtheme")
        attempt("export", lambda: (m.export_theme(slug, z), check(os.path.getsize(z) > 1000, "the theme exports to a file")))
        return slug

    slug = attempt("the user-theme build", build)
    if slug:
        attempt("delete", lambda: (m.delete_theme(slug), check(
            not os.path.exists(os.path.join(EXE_DIR, "themes", slug)) and not os.path.exists(os.path.join(EXE_DIR, "build", slug)),
            "the test theme and its build are deleted again")))

# ---------------------------------------------------------------------- the end
if got:
    try:
        got[2].destroy()
    except Exception:  # noqa: BLE001
        pass
section("summary")
check(not BLOCKED, "nothing tried to reach beyond this PC", ", ".join(BLOCKED[:8]))
outside = sorted(n for n, mod in list(sys.modules.items())
                 if getattr(mod, "__file__", None) and os.path.isabs(mod.__file__)
                 and not os.path.normcase(mod.__file__).startswith(os.path.normcase(EXE_DIR)) and n not in ("__main__",))
check(outside in (["theme_mania"], []), "every module came from inside the package (but theme_mania, by design)", ", ".join(outside))
print("  modules loaded from outside the package:", ", ".join(outside) or "none",
      "(theme_mania is the start-up script's own source, by design)" if outside == ["theme_mania"] else "")
shutil.rmtree(TMP, ignore_errors=True)
bad = [w for ok, w in RESULTS if not ok]
print(f"\n{len(RESULTS) - len(bad)} of {len(RESULTS)} checks passed" + ("" if not bad else ":\n  FAILED: " + "\n  FAILED: ".join(bad)))
sys.exit(1 if bad else 0)
