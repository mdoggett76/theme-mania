"""Make Big Box's startup video (plays instead of its splash): the Reactor animated backdrop with a REACTOR
wordmark fading in, plus the Reactor "Sign in" sound.

  python -I tools/bigbox_startup_video.py      ->  D:\\LaunchBox\\Videos\\Startup.mp4

Delete that file to get Big Box's normal splash back.
"""
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import GREEN, RED, UI_TEXT  # noqa: E402

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKDROP = os.path.join(PROJ, "backdrop", "Reactor Backdrop.mp4")
SOUND = os.path.join(PROJ, "build", "sounds", "Reactor Sign in.wav")
WORK = os.path.join(PROJ, "build", "bigbox_startup")
OUT = os.path.join(os.environ.get("REACTOR_LAUNCHBOX", r"D:\LaunchBox"), "Videos", "Startup.mp4")
W, H, SECONDS = 2560, 1440, 6


def wordmark(path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    big = ImageFont.truetype(r"C:\Windows\Fonts\bahnschrift.ttf", 260)
    small = ImageFont.truetype(r"C:\Windows\Fonts\bahnschrift.ttf", 64)
    d = ImageDraw.Draw(img)
    text = "REACTOR"
    widths = [d.textlength(c, font=big) + 18 for c in text]
    x0, y = (W - sum(widths)) / 2, H / 2 - 210
    letters = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(letters)
    x = x0
    for i, ch in enumerate(text):                     # green -> red across the word
        t = i / (len(text) - 1)
        ld.text((x, y), ch, font=big, fill=tuple(round(g + (r - g) * t) for g, r in zip(GREEN, RED)) + (255,))
        x += widths[i]
    glow = letters.filter(ImageFilter.GaussianBlur(28))
    img = Image.alpha_composite(img, glow)
    img = Image.alpha_composite(img, glow)
    img = Image.alpha_composite(img, letters)
    d = ImageDraw.Draw(img)
    sub = "B I G   B O X"
    d.text(((W - d.textlength(sub, font=small)) / 2, y + 330), sub, font=small, fill=UI_TEXT + (230,))
    bar_y = int(y + 300)                              # thin gradient rule between word and subtitle
    for px in range(int(x0), int(x0 + sum(widths) - 18)):
        t = (px - x0) / (sum(widths) - 18)
        d.point((px, bar_y), fill=tuple(round(g + (r - g) * t) for g, r in zip(GREEN, RED)) + (255,))
        d.point((px, bar_y + 1), fill=tuple(round(g + (r - g) * t) for g, r in zip(GREEN, RED)) + (160,))
    img.save(path)


def main():
    os.makedirs(WORK, exist_ok=True)
    mark = os.path.join(WORK, "wordmark.png")
    wordmark(mark)
    fc = (f"[0:v]scale={W}:{H},trim=0:{SECONDS},setpts=PTS-STARTPTS,fade=in:0:15[bg];"
          f"[1:v]format=rgba,fade=in:st=0.8:d=1.2:alpha=1[wm];"
          f"[bg][wm]overlay=0:0,fade=out:st={SECONDS - 0.8}:d=0.8,format=yuv420p[v];"
          f"[2:a]apad,atrim=0:{SECONDS},afade=out:st={SECONDS - 0.8}:d=0.8[a]")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", BACKDROP, "-loop", "1", "-t", str(SECONDS), "-i", mark,
           "-i", SOUND, "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-r", "30",
           "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
           "-movflags", "+faststart", OUT]
    subprocess.run(cmd, check=True)
    print(f"{os.path.getsize(OUT) // 1024} KB -> {OUT}")


if __name__ == "__main__":
    main()
