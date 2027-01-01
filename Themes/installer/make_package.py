"""Build Setup.exe for Theme Mania.

    python installer/make_package.py            build the app (dotnet) and its engine (PyInstaller), stage the library,
                                                pack with Velopack
    python installer/make_package.py --check    only check what is staged now against the packaging rules (check_stage)
    options:  --no-freeze     keep the engine frozen by the last run (the app itself is always built)
              --out <folder>  build into another folder instead of build/installer (publish_release.py only ever
                              reads build/installer, so nothing built elsewhere can be published)
              --rehearsal     a trial run: needs --out; a theme whose backdrop video is not rendered yet is staged
                              anyway (without its video download)

Output: build/installer/Output/ThemeMania-Setup.exe (Velopack's Setup), build/installer/Releases/ (Velopack's
packages and release feed: keep this folder, the next version's delta is made against it) and the bridge for copies
up to 2.1.0 (Output/ThemeMania-Bridge.exe, cut into parts in publish/setup/ with setup.json).

After staging, check_stage() goes through the package: no font files, none of this PC's icons, no model, Blender,
backup or test files, every theme complete, theme_files.json true to the files it describes. Any problem stops the
build before the Setup is made.

ffmpeg (for the theme creator) is not in the package either. When shared/tools/ffmpeg/ffmpeg.zip is there (ffmpeg.exe
and its licence text at the top level of the zip), it is cut into parts like a theme file and listed in
theme_files.json as "tools": {"ffmpeg": [item]}, which creator.ensure_ffmpeg downloads into <library>/ffmpeg/.
LICENCES.txt (written here from each theme's credits) goes into the package.

Staged: the app (app/ThemeMania, C#) with ThemeManiaBuilder.exe beside it (app/ThemeMania.Builder, the build steps that
are C#) and python/ThemeManiaEngine.exe (installer/engine_host.py, its Python side),
and in library/ Setup-Theme.ps1, engine/, themes/ (definitions), and per built theme only what installing needs.
The backdrop videos and sounds are NOT packaged (~1.1 GB of 1.2 GB): each is cut into parts
in build/installer/publish/theme-files/ and described in theme_files.json, and the app downloads them when the item
that uses them (DeskScapes, Sounds) is applied. Only the
one still each theme's app skins use is kept. The Setup is cut into parts too (publish/setup/, setup.json), for the
updater. publish_release.py uploads all of it.
Left out: this PC's own app icons (each PC extracts its own), the Millennium installer, Blender working files, previews and intermediate build files.
The skin template is packaged for the theme creator, without its Segoe UI font files (Microsoft's; 28 Dec 2026).
"""
import json
import os
import re
import shutil
import filecmp
import subprocess
import sys

from PIL import Image

import assets


HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(HERE)
DEFAULT_OUT = os.path.join(LIB, "build", "installer")
OUT = DEFAULT_OUT
if "--out" in sys.argv:
    OUT = os.path.abspath(sys.argv[sys.argv.index("--out") + 1])
REHEARSAL = "--rehearsal" in sys.argv
if REHEARSAL and os.path.normcase(OUT) == os.path.normcase(DEFAULT_OUT):
    sys.exit("--rehearsal needs --out <another folder>: build/installer is what publish_release.py uploads")
PACKAGE = os.path.join(OUT, "stage")         # what is packed: the program, with the shipped library inside it
STAGE = os.path.join(PACKAGE, "library")     # the library: the app copies it to where it lives (app/ThemeMania/Paths.cs)
APP = os.path.join(LIB, "app", "ThemeMania", "ThemeMania.csproj")
BUILDER = os.path.join(LIB, "app", "ThemeMania.Builder", "ThemeMania.Builder.csproj")
BUILDER_FILES = ["ThemeManiaBuilder" + end for end in (".exe", ".dll", ".deps.json", ".runtimeconfig.json")]
ENGINE_EXE = os.path.join("python", "ThemeManiaEngine.exe")
ISCC = os.environ.get("ISCC", r"D:\Tools\InnoSetup\6.7.4\ISCC.exe")
RELEASE = json.load(open(os.path.join(HERE, "release.json"), encoding="utf-8"))
VERSION = RELEASE["version"]                 # bump it in installer/release.json for each published release

THEME_KEEP = [                         # per theme: files/folders under build/<theme>/ that installing needs
    "theme.json", "palette.json", "{name}.wba", "{name}.CursorFX", "edge_theme", "opus", "icons/out/system", "backdrop/{still}",
    "chrome_theme", "firefox", "vscode", "notepadpp",
    "lockscreen", "screensaver",                                               # the lock screen pictures; what the screensaver plays
    "artwork/200/start/startbutton_normal.png", "cursors/preview_1x.png",      # small: what Preview… shows
]   # not packaged (published in parts, downloaded when their item is applied): see THEME_FILES
# item (Setup-Theme.ps1 part) -> files it downloads: (kind, what, path in build/<slug>/)
THEME_FILES = {
    "DeskScapes": [("file", "backdrop", "backdrop/{video}")],
    "Sounds": [("zip", "sounds", "sounds")],
    "Screensaver": [("file", "backdrop", "backdrop/{video}")],                 # the same video as the backdrop: one download serves both
}
PUBLISH = os.path.join(OUT, "publish")      # what publish_release.py uploads: backdrop parts, Setup parts, descriptions
FILES_TAG = "theme-files"
FFMPEG_ZIP = os.path.join(LIB, "shared", "tools", "ffmpeg", "ffmpeg.zip")    # optional: see the top of this file
# never in the package (check_stage): fonts (Microsoft's), models and archives, Blender files, leftovers
BANNED_TYPES = (".ttf", ".otf", ".ttc", ".fon", ".fbx", ".glb", ".gltf", ".blend", ".blend1", ".zip", ".7z", ".pyc",
                ".bak", ".orig", ".tmp", ".download", ".log")
BANNED_FOLDERS = ("blender", "__pycache__", "backups", "backup", ".downloads", "ffmpeg", "ffmpeg_download", "tools",
                  "downloads", "assets", "src")
ENGINE_SKIP = ("__pycache__", "*.pyc", "blender", "test_*.py")       # the Blender toolkit and the tests stay here


def copy(src, dst):
    if os.path.isdir(src):
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "Cached Theme.pak"), dirs_exist_ok=True)
    elif os.path.exists(src):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)


def theme_still(slug):
    """the one backdrop still a theme's app skins use (BACKDROP_STILL in its theme.py), which the window previews too"""
    m = re.search(r'^BACKDROP_STILL\s*=\s*"([^"]+)"', open(os.path.join(LIB, "themes", slug, "theme.py"), encoding="utf-8").read(), re.M)
    return m.group(1) if m else "still_0225.png"


ART = os.path.join(HERE, "art")       # the Mania-series logo and icon (made with D:\\Projects\\Common\\Mania Font\\tools)


def app_icon():
    """the installer's icon: the TM icon from art\\, else Aqua's coral emblem tile if built, else Reactor's"""
    if os.path.exists(os.path.join(ART, "icon.ico")):
        return os.path.join(ART, "icon.ico")
    for slug in ("aqua", "reactor"):
        p = os.path.join(LIB, "build", slug, "artwork", "200", "start", "logo_128.png")
        if os.path.exists(p):
            ico = os.path.join(OUT, "ThemeMania.ico")
            Image.open(p).convert("RGBA").save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
            return ico
    return None


def freeze(ico):
    """the engine: every module of installer/ it uses, and what the engine and theme scripts it runs import"""
    hidden = ["numpy", "PIL.ImageFilter", "PIL.ImageFont", "PIL.ImageDraw", "PIL.ImageChops", "PIL.ImageOps", "PIL.ImageColor",
              "colorsys", "wave", "zipfile", "xml.dom.minidom", "xml.sax.saxutils", "argparse", "base64", "hashlib",
              "urllib.request", "ssl", "sqlite3", "concurrent.futures", "runpy", "tempfile", "queue", "threading", "contextlib",
              "importlib.util", "uuid", "csv", "http.client", "socket", "ctypes", "ctypes.wintypes", "struct", "configparser",
              "glob", "winreg",
              # engine_host.py loads these by name, when they are first needed
              "assets", "release", "theme_maker", "creator", "previews", "ai_engine", "shared_ai", "rgb_gamesense", "rgb_logitech"]
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--console", "--name", "ThemeManiaEngine",
           "--distpath", os.path.join(OUT, "dist"), "--workpath", os.path.join(OUT, "work"), "--specpath", OUT,
           "--exclude-module", "tkinter"]
    for h in hidden:
        cmd += ["--hidden-import", h]
    if ico:
        cmd += ["--icon", ico]
    cmd += ["--paths", HERE]
    subprocess.run(cmd + [os.path.join(HERE, "engine_host.py")], check=True)


def publish_app():
    """the app itself, with the .NET it runs on, so that a PC needs nothing installed, and the builder, which shares it"""
    out, builder = os.path.join(OUT, "app"), os.path.join(OUT, "builder")
    for project, folder in ((APP, out), (BUILDER, builder)):
        shutil.rmtree(folder, ignore_errors=True)
        subprocess.run(["dotnet", "publish", project, "-c", "Release", "-r", "win-x64", "--self-contained", f"-p:Version={VERSION}",
                        "-p:DebugType=none", "-o", folder], check=True)
    for name in sorted(os.listdir(builder)):
        if name in BUILDER_FILES:
            shutil.copy2(os.path.join(builder, name), os.path.join(out, name))
        elif name.endswith(".pdb"):                      # for debugging only (the picture library brings one)
            continue
        elif not os.path.exists(os.path.join(out, name)):
            sys.exit(f"the builder needs {name}, which the app does not carry")
        elif not filecmp.cmp(os.path.join(builder, name), os.path.join(out, name), shallow=False):
            sys.exit(f"the builder and the app carry different versions of {name}: give both the same version of its package")
    return out


SPLASH_ROW = 120                       # the height of one row of the start-up screen (app/ThemeMania/SplashWindow)


def build_rows(lib, out_dir):
    """stitch small snapshots of every theme's backdrop into three strips (splash_row1..3.jpg) for the splash
    background: one picture per theme in each row, a different moment of the backdrop and a different order per row"""
    from PIL import Image
    themes = []
    for slug in sorted(os.listdir(os.path.join(lib, "build"))):
        d = os.path.join(lib, "build", slug, "backdrop")
        stills = sorted(f for f in os.listdir(d) if f.startswith("still_") and f.endswith(".png")) if os.path.isdir(d) else []
        if stills:
            themes.append([os.path.join(d, f) for f in stills])
    if not themes:
        return []
    os.makedirs(out_dir, exist_ok=True)
    tw, n, out = round(SPLASH_ROW * 16 / 9), len(themes), []
    for r in range(3):
        strip = Image.new("RGB", (tw * n, SPLASH_ROW))
        for k in range(n):
            stills = themes[(k * (2 if r == 1 and n % 2 else 1) + r * (n // 3)) % n]     # each row starts elsewhere
            im = Image.open(stills[min(r, len(stills) - 1) if r < 2 else -1]).convert("RGB")
            strip.paste(im.resize((tw, SPLASH_ROW), Image.LANCZOS), (k * tw, 0))
        p = os.path.join(out_dir, f"splash_row{r + 1}.jpg")
        strip.save(p, quality=88)
        out.append(p)
    return out


def stage():
    import json
    if os.path.exists(PACKAGE):
        shutil.rmtree(PACKAGE)
    copy(publish_app(), PACKAGE)
    copy(os.path.join(OUT, "dist", "ThemeManiaEngine"), os.path.join(PACKAGE, "python"))
    copy(os.path.join(HERE, "release.json"), os.path.join(PACKAGE, "release.json"))   # the version, and where updates come from
    for f in ("Setup-Theme.ps1", "Build-Theme.ps1", "SETUP.md", "UNDO.md", "README.md"):    # Build-Theme: the theme creator
        copy(os.path.join(LIB, f), os.path.join(STAGE, f))
    copy(os.path.join(HERE, "release.json"), os.path.join(STAGE, "release.json"))     # version + where updates come from
    if os.path.isdir(ART):
        copy(ART, os.path.join(STAGE, "art"))
    build_rows(LIB, os.path.join(STAGE, "art"))      # the splash background: three strips of backdrop snapshots
    shutil.copytree(os.path.join(LIB, "engine"), os.path.join(STAGE, "engine"),
                    ignore=shutil.ignore_patterns(*ENGINE_SKIP), dirs_exist_ok=True)
    themes = []
    files = {}
    for slug in sorted(os.listdir(os.path.join(LIB, "themes"))):
        tdir = os.path.join(LIB, "themes", slug)
        tj = os.path.join(LIB, "build", slug, "theme.json")
        if not os.path.isfile(os.path.join(tdir, "theme.py")) or not os.path.exists(tj):
            continue
        if os.path.exists(os.path.join(tdir, "user_theme.json")):      # made with the theme creator on this PC: not ours to ship
            continue
        t = json.load(open(tj, encoding="utf-8"))
        if not os.path.exists(os.path.join(LIB, "build", slug, f"{t['name']}.wba")):
            continue
        no_video = not os.path.exists(os.path.join(LIB, "build", slug, "backdrop", t["backdropFile"]))
        if no_video and not REHEARSAL:
            print(f"skipping {t['name']}: no backdrop video yet")       # a theme still rendering
            continue
        if no_video:
            print(f"REHEARSAL: {t['name']} has no backdrop video yet: staged without its video download")
        shutil.copytree(tdir, os.path.join(STAGE, "themes", slug),
                        ignore=shutil.ignore_patterns("__pycache__", "blender", "*.blend"))
        subprocess.run([sys.executable, "-I", os.path.join(LIB, "engine", "theme.py"), "palette"],     # Windows Terminal's
                       env=dict(os.environ, THEME=slug), check=True, stdout=subprocess.DEVNULL)        # part reads its colours
        for item in THEME_KEEP:
            rel = item.format(name=t["name"], still=theme_still(slug))
            copy(os.path.join(LIB, "build", slug, rel), os.path.join(STAGE, "build", slug, rel))
        files[slug] = {}
        for part, items in THEME_FILES.items():
            for kind, what, rel in items:
                rel = rel.format(video=t["backdropFile"])
                src = os.path.join(LIB, "build", slug, *rel.split("/"))
                if no_video and what == "backdrop":
                    continue
                if kind == "zip":
                    src = assets.make_zip(src, os.path.join(OUT, "zips", f"{slug}-{what}.zip"))
                desc = assets.split(src, os.path.join(PUBLISH, FILES_TAG), f"{slug}-{what}-{assets.sha256_file(src)[:8]}")
                files[slug].setdefault(part, []).append(dict(desc, kind=kind, what=what, dest=rel.replace("/", os.sep), tag=FILES_TAG))
        # paths inside theme.json point at this PC's library: make them relative to wherever it's installed
        t["build"] = "."
        themes.append(t["name"])
    if os.path.isfile(FFMPEG_ZIP):          # ffmpeg for the theme creator: a download of its own, never in the Setup
        desc = assets.split(FFMPEG_ZIP, os.path.join(PUBLISH, FILES_TAG), f"tools-ffmpeg-{assets.sha256_file(FFMPEG_ZIP)[:8]}")
        files["tools"] = {"ffmpeg": [dict(desc, kind="zip", what="ffmpeg", dest="ffmpeg", tag=FILES_TAG)]}
        print(f"ffmpeg: {desc['size'] / 1e6:.1f} MB in {len(desc['parts'])} part(s), listed as tools/ffmpeg")
    else:
        print("ffmpeg: no shared/tools/ffmpeg/ffmpeg.zip, so the theme creator will ask the user to install ffmpeg")
    with open(os.path.join(STAGE, "theme_files.json"), "w", encoding="utf-8") as f:  # what each item downloads
        json.dump(files, f, indent=1)
    write_licences(os.path.join(STAGE, "LICENCES.txt"), "tools" in files)
    os.makedirs(os.path.join(STAGE, "shared", "icons"), exist_ok=True)
    open(os.path.join(STAGE, "shared", "icons", "machine.txt"), "w").write("")   # never this PC: always extract
    shutil.copytree(os.path.join(LIB, "shared", "template_backup"),            # the skin base the theme creator builds on,
                    os.path.join(STAGE, "shared", "template_backup"), dirs_exist_ok=True,   # without Microsoft's fonts
                    ignore=shutil.ignore_patterns("*.ttf", "*.otf", "*.ttc", "*.fon"))
    shutil.copytree(os.path.join(LIB, "shared", "browser_fields"),             # the web-page field colours add-on
                    os.path.join(STAGE, "shared", "browser_fields"), dirs_exist_ok=True)
    # the screensaver: the compiled program and its source (a PC that lacks the program compiles it from the source
    # with the C# compiler that is part of Windows). The program is not signed.
    for f in ("ThemeMania.scr", "ThemeMania.cs"):
        copy(os.path.join(LIB, "shared", "screensaver", f), os.path.join(STAGE, "shared", "screensaver", f))
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(PACKAGE) for f in fs)
    print(f"staged {len(themes)} themes ({', '.join(themes)}), {size / 1e6:.0f} MB")
    return themes


LICENCES_HEAD = """Theme Mania {version} - licences and credits

Theme Mania itself
    The app, its themes, skins, cursors, icons, sounds and backdrop videos were made for Theme Mania, except for
    the work of others credited below. The window skins are built on a WindowBlinds skin template; the template's
    Segoe UI font files are not included (Windows has its own).

Programs and libraries inside the app
    .NET (MIT licence)                             https://dotnet.microsoft.com
    Avalonia (MIT licence)                         https://avaloniaui.net
    SkiaSharp and HarfBuzzSharp (MIT licence), with Skia (BSD 3-Clause licence) and HarfBuzz (MIT licence)
    ANGLE (BSD 3-Clause licence)                   https://chromium.googlesource.com/angle/angle
    Python 3 (Python Software Foundation Licence)  https://www.python.org
    Pillow (MIT-CMU licence)                       https://python-pillow.github.io
        (the drawing code of ThemeManiaBuilder is made after Pillow's own)
    NumPy (BSD 3-Clause licence)                   https://numpy.org
    PyInstaller's start-up program (GPL 2 or later, with an exception that allows any program to be packaged with it)
    Velopack (MIT licence): Setup and updates      https://velopack.io
    The program that updates copies up to version 2.1.0 is made with Inno Setup   https://jrsoftware.org/isinfo.php
"""
LICENCES_FFMPEG = """
FFmpeg (downloaded separately, only if you ask for it)
    The theme creator makes backdrop videos with FFmpeg, a free video program. FFmpeg is NOT part of Theme Mania
    and is not inside this package. If it is not already on your PC, the theme creator offers to download it
    ("Download ffmpeg"); it is then kept in the "ffmpeg" folder beside the app and run as a separate program.
    That download is an unmodified FFmpeg "essentials" build for 64-bit Windows from https://www.gyan.dev/ffmpeg/builds/
    FFmpeg is licensed under the GNU General Public License, version 3 (GPLv3). The full licence text (LICENSE),
    the build's description (README.txt) and where its source code is (SOURCE.txt) come with the download, in the
    same folder as ffmpeg.exe. Licence: https://www.gnu.org/licenses/gpl-3.0.html   Source: https://ffmpeg.org/download.html
"""
LICENCES_NO_FFMPEG = """
FFmpeg
    The theme creator makes backdrop videos with FFmpeg, a free video program (GNU General Public License,
    version 3). FFmpeg is not part of Theme Mania and is not inside this package: you install it yourself.
"""


def write_licences(path, with_ffmpeg):
    """LICENCES.txt in the package: what is inside the app, FFmpeg's GPLv3 notice (a separate download), and each
    theme's credits exactly as its theme.json has them (the same words the app shows under the theme's picture)."""
    out = [LICENCES_HEAD.format(version=VERSION), LICENCES_FFMPEG if with_ffmpeg else LICENCES_NO_FFMPEG,
           "\nBackdrop credits (work by others, used in the themes' backdrop videos)\n"]
    bdir = os.path.join(STAGE, "build")
    for slug in sorted(os.listdir(bdir)) if os.path.isdir(bdir) else []:
        t = json.load(open(os.path.join(bdir, slug, "theme.json"), encoding="utf-8"))
        cr = t.get("credits") or {}
        if not cr.get("items"):
            continue
        out.append(f"\n{t['name']}\n    {cr.get('note', '')}\n")
        for it in cr["items"]:
            out.append(f"    - {it['what']}: \"{it['title']}\" by {it['author']}\n      {it['url']}\n")
        if cr.get("licenceUrl"):
            out.append(f"    Licence: {cr['licenceUrl']}\n")
        if os.path.exists(os.path.join(STAGE, "themes", slug, "CREDITS.md")):
            out.append(f"    More detail: themes\\{slug}\\CREDITS.md\n")
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("".join(out))


def check_stage():
    """Goes through the staged package and returns (problems, notes, sizes). A problem must stop the build."""
    import fnmatch
    import zipfile
    bad, notes = [], []
    rel = lambda p: os.path.relpath(p, PACKAGE)                                    # noqa: E731
    count = total = 0
    for root, dirs, fs in os.walk(PACKAGE):
        app = rel(root).split(os.sep)[0] != "library"                # the program itself, not the library: fonts only
        for d in dirs:
            if d.lower() in ("__pycache__", "blender") or (not app and d.lower() in BANNED_FOLDERS):
                bad.append(f"folder that must not ship: {rel(os.path.join(root, d))}")
        for f in fs:
            p, low = os.path.join(root, f), f.lower()
            count += 1
            total += os.path.getsize(p)
            ext = os.path.splitext(low)[1]
            if ext in (".ttf", ".otf", ".ttc", ".fon"):
                bad.append(f"font file: {rel(p)}")
            if app:
                continue
            # (names ending "~" are not leftovers: they are part of WindowBlinds' skin format, and the skin step uses them)
            if ext in BANNED_TYPES or ext in (".mp4", ".mkv", ".webm", ".mov"):
                bad.append(f"file that must not ship: {rel(p)}")
            if low == "shortcuts.json" or "stand-in" in low or ".original." in low or fnmatch.fnmatch(low, "test_*.py"):
                bad.append(f"file that must not ship: {rel(p)}")
    icons = os.path.join(STAGE, "shared", "icons")
    if sorted(os.listdir(icons)) != ["machine.txt"] or os.path.getsize(os.path.join(icons, "machine.txt")):
        bad.append("shared\\icons must hold only an empty machine.txt (never this PC's icons)")
    for need in ("ThemeMania.exe", *BUILDER_FILES, ENGINE_EXE, "release.json"):
        if not os.path.exists(os.path.join(PACKAGE, need)):
            bad.append(f"missing: {need}")
    if os.path.exists(os.path.join(PACKAGE, "Setup-Theme.ps1")):
        bad.append("Setup-Theme.ps1 is beside the program: the library belongs in library\\")
    for need in ("Setup-Theme.ps1", "Build-Theme.ps1", "release.json", "LICENCES.txt", "theme_files.json",
                 r"art\icon.ico", r"art\logo.png", r"art\splash_row1.jpg", r"engine\motion.py", r"engine\catalogue.py", r"engine\Builder.ps1", r"shared\screensaver\ThemeMania.scr",
                 r"shared\screensaver\ThemeMania.cs", r"shared\browser_fields\manifest.json",
                 r"shared\template_backup"):
        if not os.path.exists(os.path.join(STAGE, need)):
            bad.append(f"missing: {need}")
    for folder in (PACKAGE, STAGE):
        if json.load(open(os.path.join(folder, "release.json"), encoding="utf-8"))["version"] != VERSION:
            bad.append(f"release.json in {folder} is not this version")

    files = json.load(open(os.path.join(STAGE, "theme_files.json"), encoding="utf-8"))
    want = sorted(s for s in os.listdir(os.path.join(LIB, "themes"))
                  if os.path.isfile(os.path.join(LIB, "themes", s, "theme.py"))
                  and not os.path.exists(os.path.join(LIB, "themes", s, "user_theme.json")))
    have = sorted(os.listdir(os.path.join(STAGE, "themes"))) if os.path.isdir(os.path.join(STAGE, "themes")) else []
    for s in want:
        if s not in have:
            bad.append(f"theme not in the package: {s} (not built, or its backdrop video is not rendered yet)")
    for s in have:
        if s not in want:
            bad.append(f"theme in the package that is not one of ours: {s}")
    downloads = {}
    for slug in have:
        b = os.path.join(STAGE, "build", slug)
        src = os.path.join(LIB, "build", slug)
        try:
            t = json.load(open(os.path.join(b, "theme.json"), encoding="utf-8"))
        except (OSError, ValueError):
            bad.append(f"{slug}: no theme.json")
            continue
        name = t["name"]
        needs = [r"..\..\themes\%s\theme.py" % slug, "palette.json", f"{name}.wba", f"{name}.CursorFX", r"edge_theme\manifest.json",
                 r"opus\opus.json", r"icons\out\system", "backdrop\\" + theme_still(slug), r"chrome_theme\manifest.json",
                 r"firefox\firefox.json", r"vscode\vscode.json", r"notepadpp\npp.json", r"lockscreen\lockscreen.json",
                 r"lockscreen\lockscreen_2560x1440.jpg", r"screensaver\screensaver.json",
                 r"artwork\200\start\startbutton_normal.png", r"cursors\preview_1x.png"]
        for n in needs:
            q = os.path.join(b, n)
            if not os.path.exists(q) or (os.path.isdir(q) and not os.listdir(q)) or (os.path.isfile(q) and not os.path.getsize(q)):
                bad.append(f"{slug}: missing {os.path.normpath(n)}")
        if os.path.exists(os.path.join(LIB, "themes", slug, "CREDITS.md")):
            if not os.path.exists(os.path.join(STAGE, "themes", slug, "CREDITS.md")):
                bad.append(f"{slug}: CREDITS.md not packaged")
            if not (t.get("credits") or {}).get("items"):
                bad.append(f"{slug}: has a CREDITS.md but its theme.json lists no credits for the app to show")
        wba = os.path.join(b, f"{name}.wba")
        if os.path.isfile(wba) and zipfile.is_zipfile(wba):
            fonts = [n for n in zipfile.ZipFile(wba).namelist() if n.lower().endswith((".ttf", ".otf", ".ttc", ".fon"))]
            if fonts:
                bad.append(f"{slug}: the skin carries font files: {', '.join(fonts[:4])}")
        elif os.path.isfile(wba):
            notes.append(f"{slug}: {name}.wba is not a zip, so it was not looked into for fonts")
        stand_in = os.path.exists(os.path.join(src, "backdrop", "STAND-IN.txt"))
        if stand_in:
            (notes if REHEARSAL else bad).append(f"{slug}: its backdrop still is a stand-in (build\\{slug}\\backdrop\\STAND-IN.txt): "
                                                 "render the backdrop, then rebuild skin, edge, chrome, firefox, lockscreen, screensaver")
        still = os.path.join(src, "backdrop", theme_still(slug))       # parts made from the still, but before it was
        if os.path.isfile(still):                                       # last made, show an older picture
            old = [n for n in (f"{name}.wba", r"lockscreen\lockscreen_2560x1440.jpg", r"edge_theme\manifest.json",
                               r"chrome_theme\manifest.json", r"firefox\firefox.json")
                   if os.path.isfile(os.path.join(src, n)) and os.path.getmtime(os.path.join(src, n)) < os.path.getmtime(still) - 60]
            if old:
                notes.append(f"{slug}: built before its backdrop still was last made: {', '.join(old)} "
                             "(rebuild skin, edge, chrome, firefox, lockscreen, screensaver if the still changed)")
        # the files it downloads
        mine = files.get(slug) or {}
        video = os.path.join(src, "backdrop", t["backdropFile"])
        expect = {"Sounds": [os.path.join(OUT, "zips", f"{slug}-sounds.zip")]}
        if os.path.exists(video):
            expect["DeskScapes"] = expect["Screensaver"] = [video]
        elif not REHEARSAL:
            bad.append(f"{slug}: no backdrop video")
        if sorted(mine) != sorted(expect):
            bad.append(f"{slug}: theme_files.json lists {sorted(mine)}, expected {sorted(expect)}")
        for part, items in mine.items():
            if len(items) != 1 or part not in expect:
                bad.append(f"{slug}/{part}: expected one file")
                continue
            for problem in check_item(items[0], expect[part][0]):
                bad.append(f"{slug}/{part}: {problem}")
            downloads.setdefault(slug, {})[items[0]["dest"]] = items[0]["size"]     # one file two items share counts once
        if "DeskScapes" in mine and "Screensaver" in mine and mine["DeskScapes"][0]["sha256"] != mine["Screensaver"][0]["sha256"]:
            bad.append(f"{slug}: the backdrop and the screensaver should download the same video")
    for key in files:
        if key not in have and key != "tools":
            bad.append(f"theme_files.json has an entry for {key}, which is not in the package")
    tools = (files.get("tools") or {}).get("ffmpeg") or []
    if os.path.isfile(FFMPEG_ZIP):
        if len(tools) != 1:
            bad.append("ffmpeg.zip is there but theme_files.json has no tools/ffmpeg entry")
        else:
            bad += [f"tools/ffmpeg: {x}" for x in check_item(tools[0], FFMPEG_ZIP)]
            names = zipfile.ZipFile(FFMPEG_ZIP).namelist()
            if "ffmpeg.exe" not in names:
                bad.append("ffmpeg.zip must hold ffmpeg.exe at its top level")
            if not any(n.upper().startswith(("LICENSE", "LICENCE", "COPYING")) for n in names):
                bad.append("ffmpeg.zip must hold FFmpeg's licence text (LICENSE) at its top level")
            if tools[0].get("kind") != "zip" or tools[0].get("tag") != FILES_TAG:
                bad.append("tools/ffmpeg must be a zip item on the theme-files release")
            downloads["tools/ffmpeg"] = {"ffmpeg": tools[0]["size"]}
    elif tools:
        bad.append("theme_files.json lists ffmpeg but shared/tools/ffmpeg/ffmpeg.zip is not there")
    return bad, notes, dict(files=count, bytes=total, themes=have, downloads=downloads)


def check_item(item, source):
    """one entry of theme_files.json against the file it describes and the parts cut for upload"""
    out = []
    if not os.path.isfile(source):
        return [f"its file is missing: {source}"]
    if ".original." in os.path.basename(source).lower() or ".original." in item.get("dest", "").lower():
        out.append("it describes an .original file")
    if item["size"] != os.path.getsize(source):
        out.append(f"size {item['size']} but the file is {os.path.getsize(source)}")
    if item["sha256"] != assets.sha256_file(source):
        out.append("its SHA-256 is not the file's")
    if sum(p["size"] for p in item["parts"]) != item["size"]:
        out.append("its parts do not add up to its size")
    if any(p["size"] > assets.PART_SIZE for p in item["parts"]):
        out.append("a part is larger than the part size")
    for p in item["parts"]:
        q = os.path.join(PUBLISH, item.get("tag", FILES_TAG), p["name"])
        if not os.path.isfile(q) or os.path.getsize(q) != p["size"] or assets.sha256_file(q) != p["sha256"]:
            out.append(f"part {p['name']} is missing or not as described")
    for k in ("kind", "what", "dest", "tag"):
        if not item.get(k):
            out.append(f"no '{k}'")
    return out


def report_check():
    bad, notes, info = check_stage()
    print(f"\npackage check: {info['files']} files, {info['bytes'] / 1e6:.1f} MB, {len(info['themes'])} themes")
    for slug, d in info["downloads"].items():
        print(f"  downloads  {slug:14s} {sum(d.values()) / 1e6:7.1f} MB  ({', '.join(f'{os.path.basename(k)} {v / 1e6:.1f}' for k, v in d.items())})")
    print(f"  downloads  {'all':14s} {sum(sum(d.values()) for d in info['downloads'].values()) / 1e6:7.1f} MB")
    for n in notes:
        print("  NOTE:", n)
    for b in bad:
        print("  PROBLEM:", b)
    print("package check: " + ("passed" if not bad else f"{len(bad)} problem(s)") + (" (rehearsal)" if REHEARSAL else ""))
    return not bad


PACK_ID = "ThemeManiaApp"                     # Velopack's id: the program's folder under %LOCALAPPDATA% (see app/ThemeMania/Paths.cs)
RELEASES = os.path.join(OUT, "Releases")      # Velopack's packages; kept between versions so updates can be deltas


def velopack(ico):
    """pack the staged program with Velopack (vpk, restored from the library's dotnet-tools.json): Setup, the full
    package, a delta against the last version found in Releases, and the release feed (releases.win.json)"""
    os.makedirs(RELEASES, exist_ok=True)
    subprocess.run(["dotnet", "tool", "restore"], cwd=LIB, check=True, stdout=subprocess.DEVNULL)
    cmd = ["dotnet", "vpk", "pack", "--packId", PACK_ID, "--packVersion", VERSION, "--packDir", PACKAGE,
           "--mainExe", "ThemeMania.exe", "--packTitle", "Theme Mania", "--packAuthors", "Theme Library",
           "--runtime", "win-x64", "--shortcuts", "Desktop,StartMenuRoot", "--outputDir", RELEASES]
    if ico:
        cmd += ["--icon", ico]
    subprocess.run(cmd, cwd=LIB, check=True)
    setup = os.path.join(RELEASES, f"{PACK_ID}-win-Setup.exe")
    for need in (setup, os.path.join(RELEASES, f"{PACK_ID}-{VERSION}-full.nupkg"), os.path.join(RELEASES, "releases.win.json")):
        if not os.path.isfile(need):
            sys.exit(f"vpk did not write {need}")
    return setup


# Up to 2.1.0 the app updated itself with an Inno Setup program: it downloads the parts setup.json describes and runs
# the result with /SILENT /SUPPRESSMSGBOXES /NORESTART /UPDATE=1 /DIR=<its folder>. Those copies know nothing of
# Velopack, so every release still carries such a program: this bridge. It installs nothing itself. It names the old
# folder as the library (location.json, see Paths.cs: the downloaded files and everything Windows uses stay put), runs
# Velopack's Setup, then removes the old program files, its uninstall entry and its Start menu group, and opens the
# new Theme Mania.
BRIDGE = r"""
function OldFolder: String;
begin
  Result := ExpandConstant('{param:DIR|}');
  if Result = '' then
    RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\Theme Mania_is1', 'InstallLocation', Result);
  Result := RemoveBackslashUnlessRoot(Result);
  if (Result <> '') and not FileExists(Result + '\Setup-Theme.ps1') then Result := '';
end;

function NewExe: String;
begin
  Result := ExpandConstant('{localappdata}\ThemeManiaApp\current\ThemeMania.exe');
end;

procedure Bridge;
var Old, Data, Json: String; Code, I: Integer;
begin
  Old := OldFolder;
  Data := ExpandConstant('{localappdata}\ThemeMania');
  if Old <> '' then begin                           // the library stays where it is: say so before the new app starts
    ForceDirectories(Data);
    Json := Old;
    StringChangeEx(Json, '\', '\\', True);
    SaveStringToFile(Data + '\location.json', '{"library": "' + Json + '"}', False);
  end;
  Sleep(2500);                                      // the old app closes by itself after starting this program
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM ThemeMania.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  if not Exec(ExpandConstant('{tmp}\ThemeMania-Velopack-Setup.exe'), '--silent', '', SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0)
     or not FileExists(NewExe) then begin
    MsgBox('The new Theme Mania could not be installed (code ' + IntToStr(Code) + '). Your current version is unchanged.', mbError, MB_OK);
    Exit;
  end;
  if Old <> '' then begin                           // the old program: its files, uninstall entry and Start menu group
    for I := 1 to 20 do begin
      if DeleteFile(Old + '\ThemeMania.exe') or not FileExists(Old + '\ThemeMania.exe') then Break;
      Sleep(500);
    end;
    DelTree(Old + '\_internal', True, True, True);
    DeleteFile(Old + '\unins000.exe');
    DeleteFile(Old + '\unins000.dat');
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\Theme Mania_is1');
    DelTree(ExpandConstant('{userprograms}\Theme Mania'), True, True, True);
  end;
  Exec(NewExe, '', ExtractFileDir(NewExe), SW_SHOWNORMAL, ewNoWait, Code);   // a copy already open just shows its window
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then Bridge;
end;
"""


def bridge_iss(ico, velo_setup):
    p = os.path.join(OUT, "ThemeMania-Bridge.iss")
    open(p, "w", encoding="utf-8").write(f"""; generated by installer/make_package.py: the bridge from the old Setup to Velopack
[Setup]
AppName=Theme Mania
AppVersion={VERSION}
AppPublisher=Theme Library
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
OutputDir={os.path.join(OUT, 'Output')}
OutputBaseFilename=ThemeMania-Bridge
Compression=none
WizardStyle=modern
DisableWelcomePage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
{f'SetupIconFile={ico}' if ico else ''}

[Files]
Source: "{velo_setup}"; DestDir: "{{tmp}}"; DestName: "ThemeMania-Velopack-Setup.exe"; Flags: deleteafterinstall

[Code]
{BRIDGE}
""")
    return p


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if report_check() else 1)
    os.makedirs(OUT, exist_ok=True)
    if REHEARSAL:
        open(os.path.join(OUT, "REHEARSAL.txt"), "w").write(
            "A trial run of installer/make_package.py (--rehearsal). Not a release: never upload anything from here.\n")
    ico = app_icon()
    if "--no-freeze" not in sys.argv:
        freeze(ico)
    stage()
    if not report_check():
        sys.exit("the package check found problems: nothing was compiled (fix them, then run this again)")
    velo_setup = velopack(ico)
    os.makedirs(os.path.join(OUT, "Output"), exist_ok=True)
    out = os.path.join(OUT, "Output", "ThemeMania-Setup.exe")       # what people download for a first install
    shutil.copy2(velo_setup, out)
    subprocess.run([ISCC, "/Q", bridge_iss(ico, velo_setup)], check=True)
    bridge = os.path.join(OUT, "Output", "ThemeMania-Bridge.exe")
    # the bridge in parts, for the release (copies up to 2.1.0 download these); old versions' parts are cleared out
    sdir = os.path.join(PUBLISH, "setup")
    shutil.rmtree(sdir, ignore_errors=True)
    desc = assets.split(bridge, sdir, f"ThemeMania-Setup-{VERSION}")
    with open(os.path.join(sdir, "setup.json"), "w", encoding="utf-8") as f:
        json.dump(dict(desc, version=VERSION), f, indent=1)
    full = os.path.join(RELEASES, f"{PACK_ID}-{VERSION}-full.nupkg")
    delta = os.path.join(RELEASES, f"{PACK_ID}-{VERSION}-delta.nupkg")
    print(f"built {out} ({os.path.getsize(out) / 1e6:.0f} MB), full package {os.path.getsize(full) / 1e6:.0f} MB, "
          + (f"delta {os.path.getsize(delta) / 1e6:.0f} MB" if os.path.exists(delta) else "no delta (no earlier package in Releases)")
          + f", bridge for older copies {os.path.getsize(bridge) / 1e6:.0f} MB in {len(desc['parts'])} parts")
