"""Tests for the pictures the Preview window shows (previews.py).

    python -I installer/test_previews.py

They look at the built Glacial theme. THEME_MANIA_LIBRARY names another library that holds it.
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)                                    # "python -I" leaves the script's folder off the path
LIB = os.environ.get("THEME_MANIA_LIBRARY") or os.path.dirname(HERE)
TMP = tempfile.mkdtemp(prefix="tm_previews_test_")

from PIL import Image  # noqa: E402

import previews  # noqa: E402
import theme_maker  # noqa: E402


# ====================================================================== the preview's pieces
def glacial():
    return json.load(open(os.path.join(LIB, "build", "glacial", "theme.json"), encoding="utf-8"))


def packaged_copy(dest, slug="glacial", still=True, source=True, icons=True):
    """A library folder as the installed app has it before anything is downloaded: theme.json, the theme's
    definition, its system icons and one still; no video, no artwork, no cursor pictures."""
    t = json.load(open(os.path.join(LIB, "build", slug, "theme.json"), encoding="utf-8"))
    b = os.path.join(dest, "build", slug)
    os.makedirs(os.path.join(b, "backdrop"), exist_ok=True)
    json.dump(t, open(os.path.join(b, "theme.json"), "w", encoding="utf-8"))
    if source:
        os.makedirs(os.path.join(dest, "themes", slug), exist_ok=True)
        shutil.copy2(os.path.join(LIB, "themes", slug, "theme.py"), os.path.join(dest, "themes", slug, "theme.py"))
    if still:
        name = os.path.basename(previews.backdrop_still(t, LIB))
        shutil.copy2(os.path.join(LIB, "build", slug, "backdrop", name), os.path.join(b, "backdrop", name))
    if icons:
        shutil.copytree(os.path.join(LIB, "build", slug, "icons", "out", "system"), os.path.join(b, "icons", "out", "system"))
    files = {slug: {"DeskScapes": [dict(kind="file", what="backdrop", size=93_613_822, dest="backdrop\\x.mp4")]}}
    return t, files


@unittest.skipUnless(os.path.isfile(os.path.join(LIB, "build", "glacial", "theme.json")), "the Glacial theme is not built here")
class PreviewParts(unittest.TestCase):
    def test_palette_is_the_themes_own(self):
        p = previews.theme_palette(glacial(), LIB)
        self.assertEqual(p["GREEN"], (86, 206, 246))                   # themes\glacial\theme.py
        self.assertEqual(p["GRAD_END"], (28, 76, 196))
        self.assertEqual(p["TEXT_ON_RED"], (10, 24, 44))
        self.assertEqual(p["TINT_EDGE"], 34)
        self.assertTrue(all(k in p for k in previews.PALETTE_NAMES))

    def test_palette_without_the_definition(self):
        p = previews.theme_palette(glacial(), os.path.join(TMP, "nowhere"))
        self.assertEqual(p["BG_1"], (12, 19, 29))                      # from theme.json's own colours
        self.assertEqual(p["GREEN"], (86, 206, 246))
        self.assertEqual(p["GRAD_END"], (28, 76, 196))                 # the middle accent shade
        self.assertTrue(all(k in p for k in previews.PALETTE_NAMES))
        bare = previews.palette_from_ui({"slug": "x"})               # not even colours: still a whole palette
        self.assertTrue(all(k in bare for k in previews.PALETTE_NAMES))

    def test_everything_here(self):
        parts = previews.find_parts(glacial(), LIB, {})
        if not parts["video"]:
            self.skipTest("the Glacial backdrop video is not here")
        self.assertTrue(parts["video"].endswith("Glacial Backdrop.mp4"))
        self.assertTrue(parts["still"].endswith("still_0300.png"))     # the one theme.py names
        self.assertTrue(parts["emblem"].endswith(os.path.join("200", "start", "startbutton_normal.png")))
        self.assertIn("folder", parts["icons"])
        self.assertEqual(parts["missing"], [])

    def test_not_downloaded_yet(self):
        lib = os.path.join(TMP, f"lib-{time.monotonic_ns()}")
        t, files = packaged_copy(lib)
        parts = previews.find_parts(t, lib, files)
        self.assertIsNone(parts["video"])
        self.assertEqual(parts["video_mb"], 94)
        self.assertTrue(os.path.isfile(parts["still"]))
        self.assertEqual(parts["missing"], ["its Start button", "its cursors"])
        empty = os.path.join(TMP, f"lib-{time.monotonic_ns()}")
        t, files = packaged_copy(empty, still=False, source=False, icons=False)
        parts = previews.find_parts(t, empty, files)
        self.assertEqual((parts["video"], parts["still"], parts["icons"]), (None, None, {}))

    def test_pictures(self):
        im = previews.fit(Image.new("RGB", (400, 400)), (832, 468))
        self.assertEqual(im.size, (832, 468))
        folder = os.path.join(LIB, "build", "glacial", "icons", "out", "system", "folder.ico")
        self.assertEqual(previews.icon_image(folder, 27).size, (27, 27))
        row, arrow = previews.cursor_row(os.path.join(LIB, "build", "glacial", "cursors", "preview_1x.png"))
        self.assertEqual(row.size, (1260, 84))
        self.assertIsNotNone(arrow)
        self.assertEqual(arrow.getpixel((0, arrow.height - 1))[3], 0)   # the ground round the arrow is clear

    def test_frames_loop(self):
        ffmpeg = theme_maker.find_ffmpeg()
        video = previews.find_parts(glacial(), LIB, {})["video"]
        if not ffmpeg or not video:
            self.skipTest("ffmpeg or the Glacial backdrop video is not on this PC")
        out = previews.cache_folder(video, (320, 180), os.path.join(TMP, "frames"))
        frames = previews.extract_frames(ffmpeg, video, out, (320, 180), seconds=2, fps=6, fade=3)
        self.assertEqual(len(frames), 12)
        self.assertEqual(Image.open(frames[0]).size, (320, 180))
        self.assertEqual(len([f for f in os.listdir(out) if f.endswith(".jpg")]), 12)     # the blended extras are gone
        stamp = os.path.getmtime(frames[0])
        self.assertEqual(previews.extract_frames(ffmpeg, video, out, (320, 180), seconds=2, fps=6, fade=3), frames)
        self.assertEqual(os.path.getmtime(frames[0]), stamp)           # used again, not made again
        with self.assertRaises(OSError):
            previews.extract_frames(ffmpeg, os.path.join(TMP, "settings.json"), out + "x", (320, 180), seconds=1, fps=2)


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
