"""Enlarge template images onto a checkerboard so frame order can be read.
Usage: python -I sheet.py <out.png> <zoom> <img> [img ...]"""
import sys

from PIL import Image, ImageDraw

out, zoom, files = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
ims = [Image.open(f).convert("RGBA") for f in files]
W = max(i.width for i in ims) * zoom + 20
H = sum(i.height * zoom + 30 for i in ims) + 10
sheet = Image.new("RGBA", (W, H), (255, 255, 255, 255))
d = ImageDraw.Draw(sheet)
for x in range(0, W, 8):
    for y in range(0, H, 8):
        if (x // 8 + y // 8) % 2:
            d.rectangle([x, y, x + 7, y + 7], fill=(205, 205, 205, 255))
y = 10
for f, im in zip(files, ims):
    d.text((10, y), f"{f.split(chr(92))[-1]}  {im.width}x{im.height}", fill=(0, 0, 0, 255))
    y += 16
    big = im.resize((im.width * zoom, im.height * zoom), Image.NEAREST)
    sheet.alpha_composite(big, (10, y))
    y += big.height + 14
sheet.convert("RGB").save(out)
