"""Lock screen picture for a theme: build\\<theme>\\lockscreen\\lockscreen_2560x1440.jpg (and lockscreen_3840x2160.jpg
when the source is large enough), plus lockscreen.json for the LockScreen part of Setup-Theme.ps1.

    $env:THEME = 'aqua'; python engine\\lockscreen.py

Where the picture comes from, first one found:
  1. LOCKSCREEN_STILL in the theme's theme.py (a file name in build\\<theme>\\backdrop\\), if the theme names one
  2. the theme's backdrop still (BACKDROP_STILL, the frame the app themes use)
  3. the same frame taken from the backdrop video with ffmpeg (THEME_FFMPEG, ffmpeg\\ffmpeg.exe in the library, or PATH).
     This is also used when the still is smaller than 2560x1440 (a still made as a quick preview) and the video is not.
  4. any other still_*.png in build\\<theme>\\backdrop\\
A theme made from a picture of 3840x2160 or more (the theme creator's themes\\my-<name>\\source\\) also gets the larger
size, cut from that picture. Nothing is ever enlarged: Windows scales the lock screen picture to the screen itself.
A source smaller than 2560x1440 gives one picture at its own size (cut to 16:9), named after that size.

A theme with no backdrop still and no video yet (its backdrop has not been rendered) gets no picture: the step prints
a WARNING and ends normally, and the LockScreen part is then skipped for that theme.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys

from PIL import Image

import theme as TH

SIZES = ((2560, 1440), (3840, 2160))
QUALITY = 92
FPS = 30


def cover(img, size):
    """The picture scaled to fill size exactly, keeping its shape (the overhang is cut off equally on both sides)."""
    w, h = size
    k = max(w / img.width, h / img.height)
    new = img.resize((max(w, round(img.width * k)), max(h, round(img.height * k))), Image.LANCZOS)
    x, y = (new.width - w) // 2, (new.height - h) // 2
    return new.crop((x, y, x + w, y + h))


def find_ffmpeg():
    for cand in (os.environ.get("THEME_FFMPEG"), os.path.join(TH.LIB, "ffmpeg", "ffmpeg.exe"), shutil.which("ffmpeg")):
        if cand and (os.path.isfile(cand) or shutil.which(cand)):
            return cand
    return None


def frame_of(name):
    m = re.search(r"(\d+)", os.path.basename(name))
    return int(m.group(1)) if m else 0


def video_frame(video, frame, out):
    """One frame of the video as a PNG (decoded on the processor, a single thread). True when it was made."""
    exe = find_ffmpeg()
    if not exe:
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    for at in (frame / FPS, 0):                    # the wanted frame; the first frame if the video is shorter than that
        subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-y", "-threads", "1", "-ss", f"{at:.3f}", "-i", video,
                        "-frames:v", "1", out], capture_output=True, creationflags=flags)
        if os.path.isfile(out) and os.path.getsize(out) > 0:
            return True
    return False


def source(out_dir):
    """(the picture to use as a PIL image, a few words saying where it came from), or (None, why not)."""
    bd = TH.build("backdrop")
    wanted = getattr(TH.T, "LOCKSCREEN_STILL", None)
    still = os.path.join(bd, wanted) if wanted else TH.still()
    small = None
    if os.path.isfile(still):
        img = Image.open(still).convert("RGB")
        if img.width >= SIZES[0][0] and img.height >= SIZES[0][1]:
            return img, "backdrop still " + os.path.basename(still)
        small = (img, "backdrop still " + os.path.basename(still))       # a quick small still: the video may be better
    video = os.path.join(bd, TH.BACKDROP_FILE)
    if os.path.isfile(video):
        tmp = os.path.join(out_dir, "_frame.png")
        if video_frame(video, frame_of(still), tmp):
            img = Image.open(tmp).convert("RGB")
            img.load()
            if small is None or img.width > small[0].width:
                return img, f"frame {frame_of(still)} of {TH.BACKDROP_FILE}"
    if small:
        return small
    others = sorted(glob.glob(os.path.join(bd, "still_*.png")))
    if others:
        pick = others[len(others) // 2]
        return Image.open(pick).convert("RGB"), "backdrop still " + os.path.basename(pick)
    return None, "no backdrop still or video yet"


def large_source():
    """A user theme's own picture when it is big enough for the 3840x2160 size, else None."""
    f = os.path.join(TH.DIR, "user_theme.json")
    if not os.path.isfile(f):
        return None
    try:
        b = json.load(open(f, encoding="utf-8")).get("backdrop") or {}
        if b.get("kind") != "picture":
            return None
        p = os.path.join(TH.DIR, *str(b.get("file", "")).split("/"))
        img = Image.open(p)
        if img.width >= SIZES[1][0] and img.height >= SIZES[1][1]:
            return img.convert("RGB")
    except (OSError, ValueError):
        pass
    return None


def main():
    out_dir = TH.build("lockscreen")
    os.makedirs(out_dir, exist_ok=True)
    img, where = source(out_dir)
    tmp = os.path.join(out_dir, "_frame.png")
    if img is None:
        for f in glob.glob(os.path.join(out_dir, "lockscreen*")):      # nothing stale from an earlier backdrop
            os.remove(f)
        print(f"WARNING: {TH.NAME}: {where}, so no lock screen picture was made (build the backdrop, then run this step again)")
        return 0
    files = []
    sizes = list(SIZES)
    if img.width < SIZES[0][0] or img.height < SIZES[0][1]:            # a small source: one picture at its own size, 16:9
        w = min(img.width, img.height * 16 // 9) // 2 * 2
        sizes = [(w, w * 9 // 16)]
        for f in glob.glob(os.path.join(out_dir, "lockscreen_*.jpg")):
            os.remove(f)
    for size in sizes:
        name = f"lockscreen_{size[0]}x{size[1]}.jpg"
        path = os.path.join(out_dir, name)
        src = img
        if size[0] > img.width or size[1] > img.height:              # never enlarged: only from a source that big
            src = large_source()
            if src is None:
                if os.path.exists(path):
                    os.remove(path)
                continue
        cover(src, size).save(path, "JPEG", quality=QUALITY, optimize=True, progressive=False, subsampling=0)
        files.append(dict(file=name, width=size[0], height=size[1]))
        print(f"lock screen {path} ({os.path.getsize(path) / 1e6:.2f} MB)")
    if os.path.exists(tmp):
        os.remove(tmp)
    info = dict(name=TH.NAME, slug=TH.SLUG, source=where, files=files)
    json.dump(info, open(os.path.join(out_dir, "lockscreen.json"), "w", encoding="utf-8"), indent=2)
    print(f"lock screen picture for {TH.NAME} from {where}: " + ", ".join(f["file"] for f in files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
