"""Which theme the engine's Python is working on, and where its files go.

The theme's definition is themes\\<theme>\\theme.jsonc (user_theme.json for one the user made). ThemeManiaBuilder reads it,
works out every colour, and writes them as build\\<theme>\\palette.json; that file is all the Python here reads. So the info
step comes first:

    Build-Theme.ps1 -Theme reactor -Only info
    $env:THEME = 'reactor'; python engine\\preview.py

THEME names the theme: a folder under themes\\.
"""
import json
import os
import sys
import types

ENGINE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(ENGINE)


def values(slug):
    """Every name and colour of a theme, as ThemeManiaBuilder wrote them, or None before it has."""
    def tuples(v):
        return tuple(tuples(x) for x in v) if isinstance(v, list) else v
    try:
        with open(os.path.join(LIB, "build", slug, "palette.json"), encoding="utf-8") as f:
            return {k: tuples(v) for k, v in json.load(f)["values"].items()}
    except (OSError, ValueError, KeyError):
        return None


SLUG = os.environ.get("THEME", "").strip().lower()
_values = values(SLUG) if SLUG else None
if _values is None:
    sys.exit(f"The colours of the theme '{SLUG}' have not been worked out yet. Run first:  Build-Theme.ps1 -Theme {SLUG} -Only info"
             if SLUG else "Set THEME to a folder under themes\\, e.g.  $env:THEME = 'reactor'")

DIR = os.path.join(LIB, "themes", SLUG)
T = types.SimpleNamespace(**_values)
NAME = T.NAME                                   # display name, also the installed folder / scheme name
BUILD = os.path.join(LIB, "build", SLUG)
BACKDROP_FILE = f"{NAME} Backdrop.mp4"


def build(*parts):
    """Path inside this theme's build folder."""
    return os.path.join(BUILD, *parts)
