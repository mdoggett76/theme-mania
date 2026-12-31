"""Print selected .uis sections with the size of each referenced image.
Usage: python -I inspect_skin.py <skin_dir> [section ...]"""
import os
import re
import sys

from PIL import Image

skin = sys.argv[1]
want = [s.lower() for s in sys.argv[2:]]
if os.path.isfile(skin):  # a specific .xp / .uis file
    cfg, skin = skin, os.path.dirname(skin)
else:
    cfg = os.path.join(skin, [f for f in os.listdir(skin) if f.lower().endswith(".uis")][0])
root = os.path.dirname(skin)

sections, cur = {}, None
with open(cfg, encoding="latin-1") as fh:
    for line in fh:
        line = line.rstrip("\n")
        m = re.match(r"^\[(.+)\]\s*$", line)
        if m:
            cur = m.group(1)
            sections[cur] = []
        elif cur and line.strip() and not line.startswith(";"):
            sections[cur].append(line)


def img_info(val):
    p = os.path.join(root, val.strip().strip('"'))
    if not os.path.isfile(p):
        return "  (missing)"
    try:
        im = Image.open(p)
        return f"  [{im.width}x{im.height} {im.mode}]"
    except Exception as e:  # noqa: BLE001
        return f"  [{e.__class__.__name__}]"


for name, lines in sections.items():
    if want and name.lower() not in want:
        continue
    print(f"[{name}]")
    for l in lines:
        k, _, v = l.partition("=")
        extra = img_info(v) if re.search(r"\.(bmp|tga|png)\s*$", v, re.I) else ""
        print(f"  {k.strip()}={v.strip()}{extra}")
    print()
