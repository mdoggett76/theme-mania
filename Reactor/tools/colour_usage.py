"""List ColourN / FontN slots and which sections reference them.
Usage: python -I colour_usage.py <file> [<file> ...]"""
import re
import sys
from collections import defaultdict

defs, uses, fdefs, fuses = {}, defaultdict(list), {}, defaultdict(list)
for path in sys.argv[1:]:
    cur = None
    with open(path, encoding="latin-1") as fh:
        for line in fh:
            line = line.strip()
            m = re.match(r"^\[(.+)\]$", line)
            if m:
                cur = m.group(1)
                continue
            if not cur or "=" not in line:
                continue
            k, v = (x.strip() for x in line.split("=", 1))
            cm = re.match(r"^Colour(\d+)$", cur)
            fm = re.match(r"^Font(\d+)$", cur)
            if cm:
                defs.setdefault(int(cm.group(1)), {})[k] = v
            elif fm:
                fdefs.setdefault(int(fm.group(1)), {})[k] = v
            elif re.search(r"Colou?r", k) and re.fullmatch(r"\d+", v):
                uses[int(v)].append(f"{cur}.{k}")
            elif re.search(r"Font$", k) and re.fullmatch(r"\d+", v):
                fuses[int(v)].append(f"{cur}.{k}")

print("== Colours")
for n in sorted(set(defs) | set(uses)):
    d = defs.get(n, {})
    rgb = d.get("Colour") or f"{d.get('R')} {d.get('G')} {d.get('B')}"
    print(f"Colour{n:<3} {rgb:12s} {d.get('Name', ''):40s} <- {', '.join(uses.get(n, []))}")
print("== Fonts")
for n in sorted(set(fdefs) | set(fuses)):
    d = fdefs.get(n, {})
    print(f"Font{n:<4} {d.get('FontName', d.get('Fontname', ''))} h={d.get('FontHeight')} w={d.get('FontWeight')} "
          f"{d.get('Name', ''):38s} <- {', '.join(fuses.get(n, []))}")
