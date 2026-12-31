"""release.json: this copy's version, and the GitHub repository its updates and theme files come from."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXE_DIR = os.path.dirname(os.path.abspath(sys.executable))


def load():
    """beside the program (packaged: the engine is in a folder of its own inside the program folder), or beside
    this file (run from the repository)"""
    here = [HERE]
    if getattr(sys, "frozen", False):
        here = [os.path.dirname(EXE_DIR), EXE_DIR, os.environ.get("THEME_MANIA_LIBRARY") or EXE_DIR]
    for folder in here:
        p = os.path.join(folder, "release.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
    return {"version": "0.0.0", "repo": "", "asset": "ThemeMania-Setup.exe"}


def vtuple(tag):
    """'v1.2.0' -> (1, 2, 0); anything odd in a part counts as 0"""
    parts = []
    for p in tag.strip().lstrip("vV").split("."):
        digits = ""
        for ch in p:
            if not ch.isdigit():
                break
            digits += ch
        parts.append(int(digits) if digits else 0)
    return tuple((parts + [0, 0, 0])[:3])
