"""What the theme creator needs beyond theme_maker.py and ai_engine.py, with no window of its own: getting ffmpeg, the
words sent to the picture model, keeping the picture that comes back, and what to say when the AI cannot be asked.

The creator's windows are in the Avalonia app (app/ThemeMania/Creator); it reaches these through engine_host.py.

    ensure_ffmpeg(progress)        ffmpeg.exe, downloading it into <library>\\ffmpeg\\ when theme_files.json has a
                                   "tools/ffmpeg" entry (the same download-in-parts mechanism as the theme files)
    wallpaper_prompt(description, seeds)   the words sent to the picture model
"""
import io
import json
import os

from PIL import Image, ImageOps

SETTINGS_PLACE = "Settings > AI Engine"
INSTALL_FFMPEG = (" Install it yourself (for example, type \u201cwinget install ffmpeg\u201d in a PowerShell window), "
                  "then try again.")


def _maker():
    import theme_maker
    return theme_maker


# ====================================================================== ffmpeg
def ffmpeg_items(theme_files=None, library=None):
    """The "tools/ffmpeg" entry of theme_files.json as a list of download items ([] when there is none).

    The entry may be written as {"tools/ffmpeg": item}, {"tools/ffmpeg": [items]} or {"tools": {"ffmpeg": ...}}.
    An item is what assets.install_item takes for a theme file: kind ("file" or "zip"), tag, size, sha256, parts
    and dest. Whatever dest says, the files go into <library>\\ffmpeg\\: a "file" item becomes
    ffmpeg\\<its file name> (ffmpeg.exe unless dest names another), a "zip" item is unpacked into ffmpeg\\ and
    must hold ffmpeg.exe at its top level.
    """
    if theme_files is None:
        path = os.path.join(library or _maker().LIB, "theme_files.json")
        try:
            with open(path, encoding="utf-8") as f:
                theme_files = json.load(f)
        except (OSError, ValueError):
            theme_files = {}
    entry = theme_files.get("tools/ffmpeg") if isinstance(theme_files, dict) else None
    if entry is None and isinstance(theme_files, dict) and isinstance(theme_files.get("tools"), dict):
        entry = theme_files["tools"].get("ffmpeg")
    items = [entry] if isinstance(entry, dict) else entry if isinstance(entry, list) else []
    out = []
    for item in items:
        if not (isinstance(item, dict) and item.get("parts") and item.get("tag") and item.get("sha256")
                and isinstance(item.get("size"), int)):
            continue
        if item.get("kind") == "zip":
            out.append(dict(item, dest="ffmpeg"))
        else:
            name = os.path.basename(str(item.get("dest") or "").replace("\\", "/")) or "ffmpeg.exe"
            out.append(dict(item, kind="file", dest=os.path.join("ffmpeg", name)))
    return out


def ensure_ffmpeg(progress=None, *, theme_files=None, library=None, repo=None, cancelled=None):
    """The path of ffmpeg.exe, downloading it first if it is not on this PC.

    progress(done_bytes, total_bytes) is called while it downloads. When ffmpeg is already here (THEME_FFMPEG,
    <library>\\ffmpeg\\ffmpeg.exe or PATH: theme_maker.find_ffmpeg) nothing is downloaded. Otherwise it comes
    through the app's own download mechanism (assets.py: published in checked parts on the app's GitHub releases)
    from the "tools/ffmpeg" entry of theme_files.json, into <library>\\ffmpeg\\. There is no other source: with no
    such entry a ThemeError says, in plain English, that ffmpeg has to be installed by hand.
    """
    maker = _maker()
    library = library or maker.LIB
    exe = os.path.join(library, "ffmpeg", "ffmpeg.exe")
    found = maker.find_ffmpeg()
    if found:
        return found
    if os.path.isfile(exe):
        return exe
    items = ffmpeg_items(theme_files, library)
    if not items:
        raise maker.ThemeError("ffmpeg, the free video program that makes the backdrop, is not on this PC, and this "
                               "version of Theme Mania cannot download it." + INSTALL_FFMPEG)
    import assets
    if repo is None:
        import release
        repo = release.load()["repo"]
    total = sum(i["size"] for i in items)
    before = 0
    for item in items:
        assets.install_item(repo, library, item,
                            (lambda d, t, b=before: progress(b + d, total)) if progress else None, cancelled)
        before += item["size"]
    if not os.path.isfile(exe):
        raise maker.ThemeError("ffmpeg was downloaded, but ffmpeg.exe was not in the download. Install ffmpeg "
                               "yourself (for example with \u201cwinget install ffmpeg\u201d), then try again.")
    return exe


# ====================================================================== the wallpaper prompt, and what comes back
def wallpaper_prompt(description, seeds=None, name=""):
    """What the picture model is asked to paint: the theme's description as a calm 16:9 wallpaper in its colours."""
    maker = _maker()
    subject = " ".join(str(description or "").split()).rstrip(".")
    if not subject:
        subject = f"A scene to suit a desktop theme called \u201c{name.strip()}\u201d" if str(name or "").strip() \
            else "An atmospheric scene"
    s = maker.clean_seeds(seeds or maker.DEFAULT_SEEDS)

    def word(key):
        w = maker.colour_word(maker.rgb(s[key]))
        return {"black": "near-black", "grey": "charcoal", "white": "pale"}.get(w, w)
    if word("primary") == word("secondary"):
        accents = f"{word('primary')} ({s['primary']} and {s['secondary']})"
    else:
        accents = " and ".join(f"{word(k)} ({s[k]})" for k in ("primary", "secondary"))
    return (f"{subject}. A wide 16:9 desktop wallpaper. Colours: a dark {word('surface')} base ({s['surface']}) "
            f"with {accents} as the main colours. Calm, uncluttered composition, with the lower third darker and "
            "quieter so that a taskbar and desktop icons stay easy to read. No text, letters, numbers, logos, "
            "watermarks, borders or frames. Richly detailed and atmospheric.")


def keep_painted(data, dest, size=None):
    """Saves the picture the AI painted as a PNG. One smaller than the backdrop (2560 x 1440) is enlarged to fill
    it with Lanczos. Returns (path, (width, height) as painted, whether it was enlarged)."""
    size = size or _maker().SIZE
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        im.load()
    except Exception as e:  # noqa: BLE001
        raise _maker().ThemeError(f"The picture that came back could not be opened ({e}). Press Paint again.") from None
    im = im.convert("RGB")
    painted = im.size
    small = im.width < size[0] or im.height < size[1]
    if small:
        im = ImageOps.fit(im, size, Image.LANCZOS, centering=(0.5, 0.5))
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    im.save(dest, "PNG")
    return dest, painted, small


def painted_folder():
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "ThemeMania", "painted")


def engine_state(ai, settings):
    """(ready, name, why not): whether the chosen AI engine has what it needs to be asked."""
    try:
        cfg = settings.config()
        p = cfg.provider
    except Exception:  # noqa: BLE001
        return False, "the AI", "No AI engine has been chosen yet."
    name = "the service you set up" if p.id == "custom" else p.name
    if p.id == "custom" and not cfg.address:
        return False, name, "The other service has no address yet."
    if p.needs_key and not cfg.key:
        return False, name, f"{p.name} has no API key yet."
    if p.id not in ("ollama", "claude") and not cfg.model:
        return False, name, f"No model has been chosen for {name} yet."
    return True, name, ""


def ai_problem(ai, e):
    """an AiError (or anything else) as words for the user, with what to do next by its kind"""
    if isinstance(e, ai.AiError):
        text, low = e.message, e.message.lower()
        if e.kind == ai.BUSY and "minute" not in low and "wait" not in low:
            text += " Wait a minute, then ask again."
        elif e.kind == ai.THIS_REQUEST and "try" not in low:
            text += " Try again, or word it another way."
        elif e.kind == ai.SETUP and "settings" not in low:
            text += f" Put it right in {SETTINGS_PLACE}."
        return text
    if isinstance(e, _maker().ThemeError):
        return str(e)
    return f"Something went wrong: {e}"
