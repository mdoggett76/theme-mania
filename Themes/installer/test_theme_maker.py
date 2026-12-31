"""Tests for theme_maker.py.  Run with:  python -I installer/test_theme_maker.py

No AI service is called: a stand-in plays ai_engine.ask_json. The tests that write a theme use names starting
"Zz Maker Test" in the library's themes folder and remove them again; nothing is built or installed.
"""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile

# "python -I" leaves the script's own folder off the path, so add it.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image  # noqa: E402

import theme_maker as m  # noqa: E402

GOOD = dict(surface="#0C131D", primary="#56CEF6", secondary="#1C4CC4", alert="#EC4848", text="#F2F8FF")
PREFIX = "Zz Maker Test"


def picture(path, colours=((20, 30, 60), (240, 150, 30), (40, 160, 220)), size=(320, 180)):
    """a small test picture: vertical bands of the given colours"""
    im = Image.new("RGB", size)
    band = size[0] // len(colours)
    for i, c in enumerate(colours):
        im.paste(c, (i * band, 0, size[0] if i == len(colours) - 1 else (i + 1) * band, size[1]))
    im.save(path)
    return path


class Colours(unittest.TestCase):
    def test_reading(self):
        self.assertEqual(m.rgb("#1A2B3C"), (26, 43, 60))
        self.assertEqual(m.rgb("abc"), (170, 187, 204))
        self.assertEqual(m.rgb([1, 2, 3.4]), (1, 2, 3))
        for bad in ("", "#12", "red", "#GGGGGG", None, 5):
            with self.assertRaises(ValueError):
                m.rgb(bad)

    def test_contrast(self):
        self.assertAlmostEqual(m.contrast((0, 0, 0), (255, 255, 255)), 21, places=1)
        self.assertAlmostEqual(m.lum(m.to_lum((40, 80, 200), 0.006)), 0.006, delta=0.001)


class Expand(unittest.TestCase):
    def check(self, seeds):
        p = m.expand(seeds)
        bad = [r for r in m.contrast_report(p) if not r[5]]
        self.assertEqual(bad, [], f"{seeds} -> {bad}")
        self.assertLessEqual(m.lum(p["BG_1"]), m.SURFACE_LUM[1] * 1.15)
        self.assertLess(m.lum(p["BG_0"]), m.lum(p["BG_1"]))
        self.assertLess(m.lum(p["BG_3"]), m.lum(p["BG_4"]))
        return p

    def test_good_seeds_are_left_alone(self):
        p = self.check(GOOD)
        self.assertEqual(p.seeds["primary"], GOOD["primary"])
        self.assertEqual(p.seeds["text"], GOOD["text"])
        self.assertEqual(p["GREEN"], m.rgb(GOOD["primary"]))

    def test_every_name_a_theme_needs(self):
        p = m.expand(GOOD)
        need = """BG_0 BG_1 BG_2 BG_3 BG_4 LINE LINE_DIM GREEN GREEN_HI GREEN_LO GRAD_END GRAD_END_HI GRAD_END_LO RED
            RED_HI RED_LO CAP_GREEN CAP_RED TITLE_TEXT TITLE_TEXT_INACTIVE UI_TEXT TEXT_ON_GREEN SKIN_SELECTION ACCENT
            TEXT_ON_RED WARN WARN_LO TINT_EDGE TINT_FAR CAPTION_STYLE TEXT TEXT_2 TEXT_INACTIVE TEXT_DISABLED
            SKIN_DISABLED_TEXT SCROLL_THUMB PROGRESS_SHEEN PREVIEW_BG CURSOR_FILL ACCENT_SHADES ACCENT_PALETTE_TAIL
            RECOLOR_WARM_HUE RECOLOR_COOL_HUE RECOLOR_COOL_SAT RECOLOR_SPLIT_HUE RECOLOR_DIRECTION EDGE_INACTIVE_LINE
            EDGE_BUTTON_TINT WT_SCHEME STEAM_BELL STEAM_SURFACE_TINT STEAM_SELECTION STEAM_EXTRA_CSS FENCES_NOTES
            BACKDROP_STILL FENCES""".split()
        self.assertEqual([k for k in need if k not in p], [])
        self.assertEqual(len(p["ACCENT_SHADES"]), 7)

    def test_light_surface_is_darkened_and_said(self):
        p = self.check(dict(GOOD, surface="#C0C8D0"))
        self.assertTrue(any("dark themes only" in n for n in p.notes))

    def test_awkward_seeds_still_pass(self):
        for seeds in (dict(surface="#C0C8D0", primary="#1010A0", secondary="#1010A0", alert="#400000", text="#202020"),
                      dict(surface="#000000", primary="#FFFFFF", secondary="#FFFFFF", alert="#FF0000", text="#FFFFFF"),
                      dict(surface="#300030", primary="#00FF00", secondary="#FF00FF"),
                      dict(primary="#FF0000"), dict(primary="#808080", secondary="#808080", alert="#808080"),
                      dict(surface="#FFFFFF", primary="#000000", secondary="#000000", alert="#000000", text="#000000"),
                      dict(surface="#201000", primary="#FFFF00", secondary="#FFE000", alert="#FFA000"), {}):
            self.check(seeds)

    def test_a_sweep_of_colours(self):
        for hue in range(0, 360, 30):
            for sat, val in ((1, 1), (0.6, 0.5), (0.2, 0.9), (1, 0.25)):
                self.check(dict(surface=m.hexs(m.from_hsv(hue + 180, 0.5, 0.1)), primary=m.hexs(m.from_hsv(hue, sat, val)),
                                secondary=m.hexs(m.from_hsv(hue + 90, sat, val)), alert=m.hexs(m.from_hsv(hue + 200, sat, val))))

    def test_theme_source_is_plain_assignments(self):
        src = m.theme_source("Zz Maker Test", "A 'quoted' \"author\"", 'He said """hi""" \\ and left', ["dark"], m.expand(GOOD))
        ns = {}
        exec(compile(src, "theme.py", "exec"), ns)  # noqa: S102  (our own generated text)
        self.assertEqual(ns["NAME"], "Zz Maker Test")
        self.assertEqual(ns["DESCRIPTION"], 'He said """hi""" \\ and left')
        self.assertEqual(ns["GREEN"], m.rgb(GOOD["primary"]))


class FromPicture(unittest.TestCase):
    def test_colourful_picture(self):
        with tempfile.TemporaryDirectory() as d:
            s = m.seeds_from_picture(picture(os.path.join(d, "p.png")))
        self.assertEqual(sorted(k for k in s if k in m.SEED_NAMES), sorted(m.SEED_NAMES))
        self.assertLess(m.lum(m.rgb(s["surface"])), 0.012)
        self.assertGreaterEqual(m.hue_gap(m.hsv(m.rgb(s["primary"]))[0], m.hsv(m.rgb(s["secondary"]))[0]), 30)
        self.assertGreater(m.hsv(m.rgb(s["primary"]))[1], 0.4)
        self.assertEqual(m.expand(s).notes, [])
        self.assertIn("dark", s["tags"])

    def test_grey_picture(self):
        with tempfile.TemporaryDirectory() as d:
            s = m.seeds_from_picture(picture(os.path.join(d, "p.png"), ((20, 20, 20), (120, 120, 120), (230, 230, 230))))
        self.assertTrue(s["notes"])
        self.assertEqual([r for r in m.contrast_report(m.expand(s)) if not r[5]], [])

    def test_not_a_picture(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "p.png")
            with open(p, "w") as f:
                f.write("not a picture")
            with self.assertRaises(m.ThemeError):
                m.seeds_from_picture(p)


class FromAi(unittest.TestCase):
    def fake(self, answer):
        calls = []

        def ask(system, user, schema, temperature=0, image_png=None, **kw):
            calls.append(dict(system=system, user=user, schema=schema, temperature=temperature, image_png=image_png, kw=kw))
            return answer
        return ask, calls

    def test_first_request(self):
        ask, calls = self.fake(dict(summary="A stormy look.", surface="#0c0e20", primary="#FFE230", secondary="#7046E8",
                                    alert="#BE7CFF", text="#F4F4FF", description="Thunderstorm theme.",
                                    tags=["Dark", "blue", "Sky!", "blue"]))
        s = m.seeds_from_ai("a night thunderstorm", ask=ask)
        self.assertEqual(s["surface"], "#0C0E20")
        self.assertEqual(s["tags"], ["dark", "blue", "sky"])
        self.assertEqual(s["description"], "Thunderstorm theme.")
        self.assertEqual(s["summary"], "A stormy look.")
        self.assertEqual(len(s["history"]), 1)
        c = calls[0]
        self.assertIn("Never answer null", c["system"])
        self.assertEqual(c["user"], "a night thunderstorm")
        self.assertIsNone(c["image_png"])
        self.assertEqual(sorted(c["schema"]["required"]), sorted(c["schema"]["properties"]))
        self.assertFalse(c["schema"]["additionalProperties"])

    def test_follow_up_changes_only_what_was_asked(self):
        first = dict(GOOD, description="Arctic theme.", tags=["dark", "blue"], history=[dict(request="arctic", summary="Icy.")])
        ask, calls = self.fake(dict(summary="Darker surfaces.", surface="#060A10", primary=None, secondary=None,
                                    alert=None, text=None, description=None, tags=[]))
        s = m.seeds_from_ai("a bit darker", previous=first, ask=ask)
        self.assertEqual(s["surface"], "#060A10")
        for k in ("primary", "secondary", "alert", "text"):
            self.assertEqual(s[k], GOOD[k])
        self.assertEqual(s["description"], "Arctic theme.")
        self.assertEqual(s["tags"], ["dark", "blue"])
        self.assertEqual([t["request"] for t in s["history"]], ["arctic", "a bit darker"])
        system = calls[0]["system"]
        self.assertIn("THE THEME NOW", system)
        self.assertIn(GOOD["primary"], system)
        self.assertIn('The user asked: "arctic"', system)

    def test_picture_is_sent_as_png(self):
        ask, calls = self.fake(dict(GOOD, summary="", description="", tags=[]))
        with tempfile.TemporaryDirectory() as d:
            m.seeds_from_ai("", picture=picture(os.path.join(d, "p.jpg"), size=(2000, 1000)), ask=ask)
        png = calls[0]["image_png"]
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertLessEqual(max(Image.open(io.BytesIO(png)).size), 768)

    def test_bad_answers(self):
        ask, _ = self.fake(dict(summary="x", surface="navy", primary="#56CEF6", secondary="", alert=None, text="#12",
                                description=7, tags="dark"))
        s = m.seeds_from_ai("anything", ask=ask)
        self.assertEqual(s["primary"], "#56CEF6")
        self.assertTrue(all(len(s[k]) == 7 for k in m.SEED_NAMES))
        self.assertTrue(s["notes"])
        with self.assertRaises(m.ThemeError):
            m.seeds_from_ai("anything", ask=self.fake("not a dict")[0])
        with self.assertRaises(m.ThemeError):
            m.seeds_from_ai("anything", ask=self.fake(dict(summary="none"))[0])
        with self.assertRaises(m.ThemeError):
            m.seeds_from_ai("   ", ask=self.fake({})[0])

    def test_settings_are_passed_on(self):
        ask, calls = self.fake(dict(GOOD, summary="", description="", tags=[]))
        marker = object()
        m.seeds_from_ai("x", settings=marker, ask=ask)
        self.assertIs(calls[0]["kw"]["settings"], marker)


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pic = picture(os.path.join(self.tmp.name, "wall.png"))
        self.clean()

    def tearDown(self):
        self.clean()
        self.tmp.cleanup()

    def clean(self):
        for t in m.list_user_themes():
            if t["name"].startswith(PREFIX):
                m.delete_theme(t["slug"])

    def test_names(self):
        self.assertEqual(m.slug_for("Creator Test"), "my-creator-test")
        for bad in ("", "x", "../etc", "Bad/Name", "a" * 50, "Semi;colon", " ", "Dot.Name"):
            with self.assertRaises(m.ThemeError):
                m.clean_name(bad)
        for name in m.builtin_themes().values():
            with self.assertRaises(m.ThemeError):
                m.create_theme(name, GOOD, {"picture": self.pic})
            with self.assertRaises(m.ThemeError):
                m.create_theme(name.upper(), GOOD, {"picture": self.pic})

    def test_create_list_delete(self):
        slug = m.create_theme(PREFIX, GOOD, {"picture": self.pic, "effects": "drift, snow:0.8", "seconds": 12},
                              "A test.", "Tester")
        self.assertEqual(slug, "my-zz-maker-test")
        d = os.path.join(m.THEMES, slug)
        self.assertEqual(sorted(os.listdir(d)), ["backdrop.py", "sounds.py", "source", "theme.py", "user_theme.json"])
        self.assertEqual(os.listdir(os.path.join(d, "source")), ["picture.png"])
        t = m.load_theme(slug)
        self.assertEqual(t["seeds"], GOOD)
        self.assertEqual(t["backdrop"], dict(kind="picture", file="source/picture.png", effects=["drift", "snow:0.8"],
                                             seconds=12.0, strength=0.5))
        self.assertTrue(m.is_user_theme(slug))
        self.assertIn(slug, [x["slug"] for x in m.list_user_themes()])
        self.assertFalse([x for x in m.list_user_themes() if x["slug"] == slug][0]["built"])
        with self.assertRaises(m.ThemeError):                       # the same name again
            m.create_theme(PREFIX, GOOD, {"picture": self.pic})
        # editing: new colours, the stored backdrop kept
        m.create_theme(PREFIX, dict(GOOD, primary="#FFB030"), None, replace=True)
        t2 = m.load_theme(slug)
        self.assertEqual(t2["seeds"]["primary"], "#FFB030")
        self.assertEqual(t2["backdrop"], t["backdrop"])
        self.assertEqual(t2["created"], t["created"])
        self.assertEqual(t2["author"], "Tester")
        m.delete_theme(slug)
        self.assertFalse(os.path.exists(d))

    def test_built_in_themes_cannot_be_deleted_or_built(self):
        for slug in ("glacial", "reactor", "..", "", "no-such-theme"):
            with self.assertRaises(m.ThemeError):
                m.delete_theme(slug)
            with self.assertRaises(m.ThemeError):
                m.build_theme(slug)
        self.assertTrue(os.path.isfile(os.path.join(m.THEMES, "glacial", "theme.py")))

    def test_bad_backdrops(self):
        for b in (None, {}, {"picture": os.path.join(self.tmp.name, "missing.png")}, {"video": self.pic},
                  {"picture": self.pic, "effects": ["explode"]}):
            with self.assertRaises(m.ThemeError):
                m.create_theme(PREFIX, GOOD, b)
        fake = os.path.join(self.tmp.name, "fake.png")
        with open(fake, "w") as f:
            f.write("not a picture")
        with self.assertRaises(m.ThemeError):
            m.create_theme(PREFIX, GOOD, {"picture": fake})
        self.assertFalse(m.is_user_theme(m.slug_for(PREFIX)))

    def test_export_and_import(self):
        slug = m.create_theme(PREFIX, GOOD, {"picture": self.pic, "effects": ["fog"]}, "A test.", "Tester")
        out = m.export_theme(slug, os.path.join(self.tmp.name, "t" + m.EXPORT_TYPE))
        with zipfile.ZipFile(out) as z:
            self.assertEqual(sorted(z.namelist()), ["source/picture.png", "user_theme.json"])
        with self.assertRaises(m.ThemeError):                       # still there: refused without replace
            m.import_theme(out)
        m.delete_theme(slug)
        self.assertEqual(m.import_theme(out), slug)
        t = m.load_theme(slug)
        self.assertEqual((t["name"], t["seeds"], t["author"]), (PREFIX, GOOD, "Tester"))
        self.assertEqual(t["backdrop"]["effects"], ["fog"])
        self.assertEqual(m._read(os.path.join(m.THEMES, slug, "backdrop.py")), m.BACKDROP_PY)

    def make(self, entries, info=None):
        """a theme file with the given extra entries; info=None gives a good description"""
        buf = io.BytesIO()
        Image.new("RGB", (64, 36), (10, 20, 30)).save(buf, "PNG")
        good = dict(format=1, name=PREFIX + " In", seeds=GOOD, backdrop=dict(kind="picture"))
        p = os.path.join(self.tmp.name, "in.tmtheme")
        with zipfile.ZipFile(p, "w") as z:
            if info is not False:
                z.writestr("user_theme.json", json.dumps(good if info is None else info))
            for name, data in entries:
                z.writestr(name, buf.getvalue() if data is None else data)
        return p

    def test_import_refuses_unsafe_files(self):
        evil = "import os\nopen(os.path.expanduser('~/tm_pwned.txt'), 'w').write('x')\n"
        cases = [
            [("source/picture.png", None), ("theme.py", evil)],
            [("source/picture.png", None), ("backdrop.py", evil)],
            [("source/picture.png", None), ("../outside.png", None)],
            [("source/../../outside.png", None)],
            [("/abs/picture.png", None)],
            [("C:/picture.png", None)],
            [("source/picture.png", None), ("source/second.png", None)],
            [("source/picture.exe", None)],
            [("source/sub/picture.png", None)],
            [],
        ]
        for entries in cases:
            with self.assertRaises(m.ThemeError, msg=str([n for n, _ in entries])):
                m.import_theme(self.make(entries))
        for info in (False, "text", dict(name=PREFIX + " In"), dict(name="../x", seeds=GOOD), dict(name="Glacial", seeds=GOOD),
                     dict(name=PREFIX + " In", seeds=dict(GOOD, primary="javascript:")),
                     dict(name=PREFIX + " In", seeds=GOOD, format=99)):
            with self.assertRaises(m.ThemeError, msg=str(info)):
                m.import_theme(self.make([("source/picture.png", None)], info))
        with self.assertRaises(m.ThemeError):                       # a "picture" that is not one
            m.import_theme(self.make([("source/picture.png", b"MZ not a picture")]))
        with self.assertRaises(m.ThemeError):
            p = os.path.join(self.tmp.name, "plain.tmtheme")
            with open(p, "w") as f:
                f.write("hello")
            m.import_theme(p)
        self.assertFalse(m.is_user_theme(m.slug_for(PREFIX + " In")))
        self.assertFalse(os.path.exists(os.path.join(m.LIB, "outside.png")))
        self.assertFalse(os.path.exists(os.path.join(m.THEMES, "outside.png")))

    def test_import_never_trusts_the_file_for_names_or_code(self):
        info = dict(format=1, name=PREFIX + " In", slug="glacial", seeds=GOOD, sounds="../../evil", author="x" * 500,
                    tags=["<script>", "ok"], description="line one\nline two",
                    backdrop=dict(kind="video", file="../../theme.py", effects=["snow"], seconds=99999))
        slug = m.import_theme(self.make([("source/anything at all.png", None)], info))
        self.assertEqual(slug, "my-zz-maker-test-in")
        t = m.load_theme(slug)
        self.assertEqual(t["backdrop"], dict(kind="picture", file="source/picture.png", effects=["snow"], seconds=120,
                                             strength=0.5))
        self.assertEqual(t["sounds"], m.DEFAULT_SOUNDS)
        self.assertLessEqual(len(t["author"]), 60)
        self.assertEqual(t["tags"], ["script", "ok"])
        self.assertNotIn("\n", t["description"])
        d = os.path.join(m.THEMES, slug)
        self.assertEqual(m._read(os.path.join(d, "sounds.py")), m.SOUNDS_PY)
        self.assertEqual(sorted(os.listdir(d)), ["backdrop.py", "sounds.py", "source", "theme.py", "user_theme.json"])


if __name__ == "__main__":
    unittest.main()
