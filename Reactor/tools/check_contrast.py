"""Worst-case text contrast against every pixel of the tinted bars."""
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
from palette import TEXT, TEXT_2, TEXT_INACTIVE, contrast  # noqa: E402

ART = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "artwork", "100"))


def worst(path, rows, backdrop, fg):
    img = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", img.size, backdrop + (255,))
    img = Image.alpha_composite(bg, img).convert("RGB")
    w = img.width
    px = [img.getpixel((x, y)) for y in rows for x in range(w)]
    return min(contrast(fg, p) for p in px)


checks = [
    ("Title bar (active), title text", "frame/titlebar_active.png", range(3, 31), (0, 0, 0), TEXT),
    ("Title bar (active), secondary", "frame/titlebar_active.png", range(3, 31), (0, 0, 0), TEXT_2),
    ("Title bar (inactive), title", "frame/titlebar_inactive.png", range(3, 31), (0, 0, 0), TEXT_INACTIVE),
    ("Taskbar over black, clock text", "taskbar/taskbar_bottom.png", range(1, 48), (0, 0, 0), TEXT),
    ("Taskbar over WHITE, clock text", "taskbar/taskbar_bottom.png", range(1, 48), (255, 255, 255), TEXT),
    ("Taskbar over WHITE, date text", "taskbar/taskbar_bottom.png", range(1, 48), (255, 255, 255), TEXT_2),
]
ok = True
for name, f, rows, back, fg in checks:
    r = worst(os.path.join(ART, f), rows, back, fg)
    ok &= r >= 4.5
    print(f"{name:34s} worst {r:5.2f}:1  {'PASS' if r >= 4.5 else 'FAIL'}")
sys.exit(0 if ok else 1)
