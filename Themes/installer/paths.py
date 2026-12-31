"""Where Theme Mania keeps things, now that the program is installed and updated by Velopack.

Velopack puts the program in  %LOCALAPPDATA%\\ThemeManiaApp\\current  and replaces that whole folder at every update.
Nothing that has to last may live there, so the theme library (Setup-Theme.ps1, engine, themes, each theme's built
files, the downloaded backdrop videos and sounds, the user's own themes, the backups) lives in a folder of its own:

    the data folder      %LOCALAPPDATA%\\ThemeMania          (settings.json, the screensaver's settings, the log)
    the library          <data folder>\\library              for a new install
                         the folder named in <data folder>\\location.json ("library") when there is one: a copy
                         that was updated from the old Setup (2.1.0 or earlier) keeps its library where it was,
                         %LOCALAPPDATA%\\Programs\\Theme Mania, so nothing Windows uses from it moves

The program folder carries the library's shipped files (the "shipped library", beside ThemeMania.exe). When the
installed program starts and its version differs from the one the library was last filled from, sync_library copies
them over the library: shipped files are added or replaced, shipped files of the last version that are no longer
shipped are removed, and everything else (downloads, the user's themes, backups) is left alone.

Three ways to run:
    installed   frozen, with Velopack's Update.exe one folder up   -> the library as above, kept in step by sync
    portable    frozen, no Update.exe (the self-test's copy, a hand-copied folder) -> the folder of the exe itself
    script      python installer/theme_mania.py                    -> the repository
"""
import hashlib
import json
import os
import shutil
import sys

FROZEN = getattr(sys, "frozen", False)
EXE_DIR = os.path.dirname(sys.executable if FROZEN else os.path.abspath(__file__))
PACK_ID = "ThemeManiaApp"                     # Velopack's id for the program: its folder under %LOCALAPPDATA%
MARKER = ".theme_mania_library"               # written into a library this app filled: {"version", "files"}
NOT_LIBRARY = {"thememania.exe", "_internal", "sq.version", MARKER}      # in the program folder, not part of the library


def installed():
    """True for the program as Velopack installed it"""
    return FROZEN and os.path.isfile(os.path.join(os.path.dirname(EXE_DIR), "Update.exe"))


def data_dir():
    """the folder for settings and the log (THEME_MANIA_DATA names another, for tests)"""
    d = os.environ.get("THEME_MANIA_DATA")
    if not d:
        local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        d = os.path.join(local, "ThemeMania")
    return d


def library_dir():
    """where the installed program's library is: the folder location.json names, else <data folder>\\library"""
    try:
        with open(os.path.join(data_dir(), "location.json"), encoding="utf-8-sig") as f:
            named = json.load(f).get("library")
        if named and os.path.isdir(named):
            return named
    except (OSError, ValueError, AttributeError):
        pass
    return os.path.join(data_dir(), "library")


def log_dir():
    """where ThemeMania.log goes: the data folder when installed (the program folder is replaced by updates)"""
    if installed():
        os.makedirs(data_dir(), exist_ok=True)
        return data_dir()
    return EXE_DIR


def shipped_files(shipped):
    """the library files in a program folder, as paths relative to it with forward slashes"""
    out = []
    for name in sorted(os.listdir(shipped)):
        if name.lower() in NOT_LIBRARY:
            continue
        p = os.path.join(shipped, name)
        if os.path.isdir(p):
            for r, _, fs in os.walk(p):
                out += [os.path.relpath(os.path.join(r, f), shipped).replace(os.sep, "/") for f in fs]
        else:
            out.append(name)
    return out


def read_marker(lib):
    try:
        with open(os.path.join(lib, MARKER), encoding="utf-8") as f:
            m = json.load(f)
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError):
        return {}


def _same(a, b):
    """do two files hold the same bytes"""
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        ha, hb = hashlib.sha256(), hashlib.sha256()
        for path, h in ((a, ha), (b, hb)):
            with open(path, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
        return ha.digest() == hb.digest()
    except OSError:
        return False


def needs_sync(lib, version):
    return read_marker(lib).get("version") != version


def sync_library(shipped, lib, version, progress=None):
    """bring `lib` in step with the library files shipped in the program folder `shipped`.

    Returns the files that could not be put in place (in use by another program and different); when there are any,
    the marker keeps the old version so the next start tries again. progress(done, total) is called now and then."""
    files = shipped_files(shipped)
    old = read_marker(lib).get("files") or []
    os.makedirs(lib, exist_ok=True)
    failed = []
    for i, rel in enumerate(files):
        src, dst = os.path.join(shipped, rel), os.path.join(lib, rel)
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
        except OSError:
            if not _same(src, dst):                   # a file some program holds open is fine when it is the same
                failed.append(rel)
        if progress and i % 40 == 0:
            progress(i, len(files))
    now = set(files)
    for rel in old:                                   # shipped last time, not any more: remove (and empty folders)
        if rel in now or ".." in rel.split("/"):
            continue
        p = os.path.join(lib, rel)
        try:
            os.remove(p)
            d = os.path.dirname(p)
            while os.path.normcase(d) != os.path.normcase(lib) and not os.listdir(d):
                os.rmdir(d)
                d = os.path.dirname(d)
        except OSError:
            pass
    marker = {"version": version if not failed else read_marker(lib).get("version", ""), "files": sorted(now | set(old) if failed else now)}
    try:
        with open(os.path.join(lib, MARKER), "w", encoding="utf-8") as f:
            json.dump(marker, f)
    except OSError:
        pass
    if progress:
        progress(len(files), len(files))
    return failed


def remove_library():
    """uninstalling: remove the library this app filled (it carries the marker), as the old Setup's uninstaller did.
    The data folder with the settings stays."""
    lib = library_dir()
    if os.path.isfile(os.path.join(lib, MARKER)) and os.path.isfile(os.path.join(lib, "Setup-Theme.ps1")):
        shutil.rmtree(lib, ignore_errors=True)
