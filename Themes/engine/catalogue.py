"""The theme catalogue: every theme's name and colours, for the other Mania programs.

    python -I engine/catalogue.py                      writes %LOCALAPPDATA%\\Mania\\themes.json
    python -I engine/catalogue.py --suite-theme lava   the same, and makes Lava the theme of the whole Mania suite
    python -I engine/catalogue.py --shipped --out <file>   only the themes Theme Mania ships, for the copy built
                                                       into the common library (mania-common, src/Mania.Common/Themes)

Retro Mania and System Mania read the file each time they start, so a new theme here needs no new version of them.
The format is set out in mania-common's docs/suite-contract.md: change that first, then this. The environment
variable MANIA_SHARED names another shared folder, for tests.
"""
import argparse
import contextlib
import datetime
import importlib.util
import json
import os
import sys
import time

LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEMES = os.path.join(LIB, "themes")
FORMAT = 1

# the catalogue's role -> the palette names in theme.py that give it, the first one the theme has
ROLES = {
    "surface0": ("BG_0",), "surface1": ("BG_1",), "surface2": ("BG_2",), "surface3": ("BG_3",), "surface4": ("BG_4",),
    "line": ("LINE",),
    "accent": ("GREEN",), "accentHigh": ("GREEN_HI",), "accentLow": ("GREEN_LO",),
    "gradientEnd": ("GRAD_END", "RED"),
    "alert": ("RED_HI",),
    "bad": ("STATUS_BAD", "RED_HI"),       # RED_HI is white, blue or violet in some themes: those set STATUS_BAD
    "warning": ("WARN",),
    "text": ("TEXT",), "textSecondary": ("TEXT_2",), "textControls": ("UI_TEXT",), "onAccent": ("TEXT_ON_GREEN",),
    "selection": ("SKIN_SELECTION",), "scrollThumb": ("SCROLL_THUMB",),
}


def shared_dir():
    named = os.environ.get("MANIA_SHARED")
    if named:
        return named
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "Mania")


def _load(slug):
    spec = importlib.util.spec_from_file_location("catalogue_" + slug.replace("-", "_"), os.path.join(THEMES, slug, "theme.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def entry(slug):
    """one theme as the catalogue holds it"""
    t = _load(slug)
    colours = {}
    for role, names in ROLES.items():
        value = next((getattr(t, n) for n in names if hasattr(t, n)), None)
        if value is not None:
            colours[role] = "#%02X%02X%02X" % tuple(value[:3])
    return {"id": slug, "name": t.NAME, "about": getattr(t, "ABOUT", t.DESCRIPTION), "author": t.AUTHOR,
            "userMade": bool(getattr(t, "USER_THEME", False)), "colours": colours}


def build(shipped_only=False):
    """the whole catalogue; a theme that cannot be read is left out and named on stderr"""
    themes = []
    for slug in sorted(os.listdir(THEMES)):
        if not os.path.isfile(os.path.join(THEMES, slug, "theme.py")):
            continue
        try:
            e = entry(slug)
        except Exception as x:  # noqa: BLE001        one damaged user theme must not lose the others
            print(f"catalogue: {slug} left out: {x}", file=sys.stderr)
            continue
        if not (shipped_only and e["userMade"]):
            themes.append(e)
    return {"format": FORMAT, "themes": themes}


def _swap_in(path, data):
    tmp = f"{path}.{os.getpid()}.new"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def write(path=None, shipped_only=False):
    """Writes the catalogue and returns its path. A file that already says the same is left alone."""
    path = path or os.path.join(shared_dir(), "themes.json")
    data = build(shipped_only)
    if not data["themes"]:
        raise RuntimeError(f"no themes found in {THEMES}")
    try:
        with open(path, encoding="utf-8") as f:
            if json.load(f) == data:
                return path
    except (OSError, ValueError):
        pass
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    _swap_in(path, data)
    return path


@contextlib.contextmanager
def _locked(path, wait=5.0):
    """The suite's lock: a file made beside the one being changed. One older than 30 seconds was abandoned."""
    held, until = path + ".lock", time.monotonic() + wait
    while True:
        try:
            os.close(os.open(held, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except (FileExistsError, PermissionError):        # PermissionError: Windows, while another program deletes it
            try:
                if time.time() - os.path.getmtime(held) > 30:
                    os.remove(held)
            except OSError:
                pass
            if time.monotonic() >= until:
                raise TimeoutError(f"{path} is in use by another Mania program") from None
            time.sleep(0.05)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            os.remove(held)


def _change_suite(change):
    path = os.path.join(shared_dir(), "suite.json")
    os.makedirs(shared_dir(), exist_ok=True)
    with _locked(path):
        data = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)                       # damaged: raises, and the file is left as it is
        if not isinstance(data, dict) or data.get("format", FORMAT) > FORMAT:
            raise ValueError(f"{path} was written by a newer Mania program")
        data["format"] = FORMAT
        change(data)
        _swap_in(path, data)


def set_suite_theme(slug):
    """the theme programs wear when they are set to follow the suite"""
    if not os.path.isfile(os.path.join(THEMES, slug, "theme.py")):
        raise ValueError(f"no theme called '{slug}'")
    _change_suite(lambda data: data.__setitem__("theme", slug))


def register(version, exe):
    """notes in the suite's register that Theme Mania is installed"""
    def change(data):
        programs = data.get("programs")
        if not isinstance(programs, dict):
            programs = data["programs"] = {}
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        old = programs.get("theme-mania")
        programs["theme-mania"] = dict(old if isinstance(old, dict) else {}, name="Theme Mania", version=version, exe=exe,
                                       lastStarted=now)
    _change_suite(change)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Write the theme catalogue the other Mania programs read.")
    ap.add_argument("--out", help="the file to write (default: the shared folder's themes.json)")
    ap.add_argument("--shipped", action="store_true", help="leave out the themes made on this PC")
    ap.add_argument("--suite-theme", metavar="THEME", help="also make this the theme of the whole suite")
    o = ap.parse_args()
    print("wrote", write(o.out, o.shipped))
    if o.suite_theme:
        set_suite_theme(o.suite_theme.strip().lower())
        print("suite theme:", o.suite_theme.strip().lower())
