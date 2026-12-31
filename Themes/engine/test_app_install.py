"""Tests for engine/app_install.py against made-up profile folders in a temporary folder. Nothing real is touched:
every program's folders are pointed at the temporary folder through the THEME_* variables app_install.py reads.

    python -I engine/test_app_install.py            (needs build\\reactor built: Build-Theme.ps1 -Theme reactor -Only chrome,firefox,vscode,notepadpp)
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.dom.minidom

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import app_install as A  # noqa: E402

THEME = os.environ.get("TEST_THEME", "reactor")
BUILD = os.path.join(A.LIB, "build", THEME)

CONFIG_XML = """<?xml version="1.0" encoding="UTF-8" ?>\r
<NotepadPlus>\r
    <FindHistory nbMaxFindHistoryPath="10">\r
        <Find name="a &amp; b" />\r
    </FindHistory>\r
    <GUIConfigs>\r
        <GUIConfig name="ToolBar" visible="yes">small</GUIConfig>\r
        <GUIConfig name="stylerTheme" path="C:\\Users\\me\\AppData\\Roaming\\Notepad++\\stylers.xml" />\r
        <GUIConfig name="DarkMode" enable="no" colorTone="0" customColorTop="2105376" customColorMenuHotTrack="4210752" customColorActive="4210752" customColorMain="2105376" customColorError="176" customColorText="14737632" customColorDarkText="12632256" customColorDisabledText="8421504" customColorLinkText="65535" customColorEdge="6579300" customColorHotEdge="10197915" customColorDisabledEdge="4737096" enableWindowsMode="no" darkThemeName="DarkModeDefault.xml" darkToolBarIconSet="0" lightThemeName="" lightToolBarIconSet="4" />\r
        <GUIConfig name="ScintillaPrimaryView" lineNumberMargin="show" />\r
    </GUIConfigs>\r
    <History nbMaxFile="10">\r
        <File filename="D:\\notes\\todo.txt" />\r
    </History>\r
</NotepadPlus>\r
"""
SETTINGS = """// my settings
{
    "editor.fontSize": 14, // size
    /* the theme */ "workbench.colorTheme": "Default Dark+",
    "files.exclude": { "**/.git": true, "a,b": "}{" },
    "editor.rulers": [80, 120,],
}
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.backup = os.path.join(self.root, "backups", "app_themes_test")
        self.env = dict(os.environ, THEME_APPS_PROGRAMS=os.path.join(self.root, "none"),
                        THEME_CHROME_USERDATA=os.path.join(self.root, "chrome"),
                        THEME_FIREFOX_ROOT=os.path.join(self.root, "firefox"),
                        THEME_VSCODE_HOME=os.path.join(self.root, "home"),
                        THEME_VSCODE_APPDATA=os.path.join(self.root, "appdata"),
                        THEME_NPP_APPDATA=os.path.join(self.root, "npp"))

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, text, newline=""):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline=newline) as f:
            f.write(text)
        return p

    def read(self, rel):
        return open(os.path.join(self.root, rel), encoding="utf-8", newline="").read()

    def run_app(self, app, *more):
        res = subprocess.run([sys.executable, "-I", os.path.join(HERE, "app_install.py"), app, "--theme", THEME,
                              "--backup", self.backup, *more], env=self.env, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        line = [ln for ln in res.stdout.splitlines() if ln.startswith("RESULT ")][-1]
        return json.loads(line[7:]), res.stdout

    def tree(self):
        out = {}
        for d, _dirs, files in os.walk(self.root):
            for f in files:
                p = os.path.join(d, f)
                out[os.path.relpath(p, self.root)] = open(p, "rb").read()
        return out


class Jsonc(unittest.TestCase):
    def test_replace_keeps_everything_else(self):
        new = A.jsonc_set(SETTINGS, "workbench.colorTheme", "Theme Mania X")
        self.assertEqual(new, SETTINGS.replace('"Default Dark+"', '"Theme Mania X"'))
        self.assertEqual(A.jsonc_get(new, "workbench.colorTheme"), "Theme Mania X")
        self.assertEqual(A.jsonc_get(new, "editor.fontSize"), 14)

    def test_add_when_missing(self):
        src = '{\r\n  // only this\r\n  "a": 1\r\n}\r\n'
        new = A.jsonc_set(src, "workbench.colorTheme", "T")
        self.assertEqual(new, '{\r\n  "workbench.colorTheme": "T",\r\n  // only this\r\n  "a": 1\r\n}\r\n')

    def test_empty_forms(self):
        self.assertEqual(json.loads(A.jsonc_set("", "k", "v")), {"k": "v"})
        self.assertEqual(json.loads(A.jsonc_set("{}", "k", "v")), {"k": "v"})
        self.assertEqual(json.loads(A.jsonc_set("{\n}\n", "k", "v")), {"k": "v"})
        self.assertIn("// c", A.jsonc_set("{ // c\n}", "k", "v"))

    def test_nested_key_of_the_same_name_is_not_touched(self):
        src = '{ "[python]": { "workbench.colorTheme": "inner" }, "x": "\\"workbench.colorTheme\\": 1" }'
        new = A.jsonc_set(src, "workbench.colorTheme", "T")
        self.assertIn('"inner"', new)
        self.assertEqual(A.jsonc_get(new, "workbench.colorTheme"), "T")
        self.assertEqual(new.count('"T"'), 1)

    def test_not_an_object(self):
        for bad in ("[1,2]", "hello", '{ "a" 1 }', '{ "a": 1'):
            with self.assertRaises(ValueError, msg=bad):
                A.jsonc_set(bad, "k", "v")

    def test_scalars_and_trailing_commas(self):
        src = '{"a":true,"b":12,"c":null,}'
        new = A.jsonc_set(src, "b", "T")
        self.assertEqual(new, '{"a":true,"b":"T","c":null,}')
        self.assertIs(A.jsonc_get(src, "a"), True)


class Chrome(Base):
    def test_not_installed(self):
        res, _ = self.run_app("chrome")
        self.assertEqual(res["status"], "skipped")

    def test_by_hand_steps_and_nothing_written(self):
        self.put("chrome/Default/Preferences", "{}")
        before = self.tree()
        res, _ = self.run_app("chrome")
        self.assertEqual(res["status"], "by hand")
        self.assertEqual(len(res["manual"]), 2)
        self.assertIn("chrome://extensions", res["manual"][0])
        self.assertIn(os.path.join(BUILD, "chrome_theme"), res["manual"][0])
        self.assertEqual(before, self.tree())

    def test_already_loaded(self):
        both = [os.path.join(BUILD, "chrome_theme"), os.path.join(A.LIB, "shared", "browser_fields")]
        self.put("chrome/Default/Secure Preferences", json.dumps({"extensions": {"settings": {"a": {"path": both[0]}, "b": {"path": both[1]}}}}))
        res, _ = self.run_app("chrome")
        self.assertEqual(res["status"], "done")
        self.assertFalse(res["manual"])


class Firefox(Base):
    INI = ("[Install308046B0AF4A39CB]\nDefault=Profiles/abcd1234.default-release\nLocked=1\n\n"
           "[Profile1]\nName=default\nIsRelative=1\nPath=Profiles/zzzz0000.default\nDefault=1\n\n"
           "[Profile0]\nName=default-release\nIsRelative=1\nPath=Profiles/abcd1234.default-release\n\n"
           "[Profile2]\nName=other\nIsRelative=1\nPath=Profiles/other\n\n[General]\nStartWithLastProfile=1\nVersion=2\n")

    def make(self):
        self.put("firefox/profiles.ini", self.INI)
        for p in ("abcd1234.default-release", "zzzz0000.default", "other"):
            self.put(f"firefox/Profiles/{p}/prefs.js", "// prefs\n")

    def test_no_profile(self):
        os.makedirs(os.path.join(self.root, "firefox"))
        res, _ = self.run_app("firefox")
        self.assertEqual(res["status"], "skipped")

    def test_install(self):
        self.make()
        rel = "firefox/Profiles/abcd1234.default-release"
        self.put(rel + "/user.js", 'user_pref("browser.startup.page", 3);\r\n', newline="")
        self.put(rel + "/chrome/userChrome.css", '@charset "UTF-8";\n#TabsToolbar { visibility: collapse; }\n')
        res, out = self.run_app("firefox", "--running", "firefox")
        self.assertEqual(res["status"], "done", out)
        self.assertIn("2 profiles", res["note"])
        self.assertTrue(any("close and reopen" in m for m in res["manual"]))
        js = self.read(rel + "/user.js")
        self.assertTrue(js.startswith('user_pref("browser.startup.page", 3);\r\n// >>> Theme Mania'))
        self.assertIn('user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\r\n', js)
        css = self.read(rel + "/chrome/userChrome.css")
        self.assertTrue(css.startswith('@charset "UTF-8";\n@import url("theme-mania.css");'))
        self.assertTrue(css.endswith("#TabsToolbar { visibility: collapse; }\n"))
        self.assertTrue(self.read(rel + "/chrome/userContent.css").startswith('@import url("theme-mania-content.css");'))
        self.assertIn("--toolbar-background-color", self.read(rel + "/chrome/theme-mania.css"))
        self.assertTrue(os.path.isfile(os.path.join(self.root, "firefox/Profiles/zzzz0000.default/chrome/theme-mania.css")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "firefox/Profiles/other/chrome")))   # not a default profile
        backups = os.listdir(self.backup)
        self.assertTrue(any(b.endswith("user.js") for b in backups) and any(b.endswith("userChrome.css") for b in backups))
        # again: nothing changes, and the block is not doubled
        before = self.tree()
        res, _ = self.run_app("firefox")
        self.assertIn("already", res["note"])
        self.assertEqual(before, self.tree())

    def test_switching_theme_replaces_the_block(self):
        self.make()
        rel = "firefox/Profiles/abcd1234.default-release"
        self.put(rel + "/user.js", '// >>> Theme Mania (old)\nuser_pref("x.old", 1);\n// <<< Theme Mania\nuser_pref("keep.me", true);\n')
        self.run_app("firefox")
        js = self.read(rel + "/user.js")
        self.assertNotIn("x.old", js)
        self.assertEqual(js.count(">>> Theme Mania"), 1)
        self.assertTrue(js.endswith('user_pref("keep.me", true);\n'))

    def test_dry_run_changes_nothing(self):
        self.make()
        before = self.tree()
        res, out = self.run_app("firefox", "--dry-run")
        self.assertEqual(res["status"], "done")
        self.assertIn("[dry run] would", out)
        self.assertEqual(before, self.tree())


class VSCode(Base):
    def test_not_installed(self):
        res, _ = self.run_app("vscode")
        self.assertEqual(res["status"], "skipped")

    def test_install_closed(self):
        self.put("home/.vscode/extensions/extensions.json", '[{"identifier":{"id":"ms-python.python"},"version":"1.0.0","relativeLocation":"ms-python.python-1.0.0"}]')
        self.put("appdata/Code/User/settings.json", SETTINGS)
        os.makedirs(os.path.join(self.root, "home/.vscode-oss"))          # VSCodium too, with no settings file yet
        res, out = self.run_app("vscode")
        self.assertEqual(res["status"], "done", out)
        self.assertIn("VS Code", res["note"]); self.assertIn("VSCodium", res["note"])
        info = json.load(open(os.path.join(BUILD, "vscode", "vscode.json")))
        ext = f"home/.vscode/extensions/{info['installFolder']}"
        pkg = json.loads(self.read(ext + "/package.json"))
        theme = json.loads(self.read(ext + "/" + pkg["contributes"]["themes"][0]["path"]))
        self.assertEqual(theme["name"], info["label"])
        idx = json.loads(self.read("home/.vscode/extensions/extensions.json"))
        self.assertEqual([e["identifier"]["id"] for e in idx], ["ms-python.python", info["id"]])
        self.assertEqual(idx[1]["relativeLocation"], info["installFolder"])
        self.assertEqual(self.read("appdata/Code/User/settings.json"), SETTINGS.replace("Default Dark+", info["label"]))
        self.assertEqual(json.loads(self.read("appdata/VSCodium/User/settings.json")), {"workbench.colorTheme": info["label"]})
        self.assertFalse(os.path.exists(os.path.join(self.root, "home/.vscode-oss/extensions/extensions.json")))
        self.assertTrue(any(b.endswith("settings.json") for b in os.listdir(self.backup)))
        self.assertTrue(any(b.endswith("extensions.json") for b in os.listdir(self.backup)))
        before = self.tree()
        res, _ = self.run_app("vscode")
        self.assertIn("already", res["note"])
        self.assertEqual(before, self.tree())

    def test_open_vscode_keeps_its_extension_list(self):
        idx = self.put("home/.vscode/extensions/extensions.json", "[]")
        res, _ = self.run_app("vscode", "--running", "Code")
        self.assertEqual(res["status"], "done")
        self.assertEqual(open(idx).read(), "[]")
        self.assertTrue(any("is open" in n for n in res["notes"]))

    def test_follows_windows_mode_and_bad_settings(self):
        self.put("appdata/Code/User/settings.json", '{\n  "window.autoDetectColorScheme": true\n}\n')
        self.put("appdata/Code - Insiders/User/settings.json", "not json at all")
        res, _ = self.run_app("vscode")
        s = self.read("appdata/Code/User/settings.json")
        self.assertIn('"workbench.preferredDarkColorTheme"', s); self.assertIn('"workbench.colorTheme"', s)
        self.assertEqual(self.read("appdata/Code - Insiders/User/settings.json"), "not json at all")
        self.assertTrue(any("Insiders" in m for m in res["manual"]))

    def test_dry_run_changes_nothing(self):
        self.put("appdata/Code/User/settings.json", SETTINGS)
        before = self.tree()
        res, out = self.run_app("vscode", "--dry-run")
        self.assertEqual(before, self.tree())
        self.assertIn("[dry run] would set", out)

    def test_vsix_is_a_package(self):
        import zipfile
        info = json.load(open(os.path.join(BUILD, "vscode", "vscode.json")))
        with zipfile.ZipFile(os.path.join(BUILD, "vscode", info["vsix"])) as z:
            names = z.namelist()
            self.assertIn("extension.vsixmanifest", names); self.assertIn("[Content_Types].xml", names)
            self.assertIn("extension/package.json", names)
            xml.dom.minidom.parseString(z.read("extension.vsixmanifest"))


class NotepadPP(Base):
    def test_not_installed(self):
        res, _ = self.run_app("notepadpp")
        self.assertEqual(res["status"], "skipped")

    def test_install_closed(self):
        self.put("npp/config.xml", CONFIG_XML)
        self.put("npp/session.xml", "<NotepadPlus><Session/></NotepadPlus>")
        self.put("npp/backup/new 1@2026-12-29_010203", "unsaved words")
        res, out = self.run_app("notepadpp")
        self.assertEqual(res["status"], "done", out)
        info = json.load(open(os.path.join(BUILD, "notepadpp", "npp.json")))
        theme = os.path.join(self.root, "npp", "themes", info["file"])
        xml.dom.minidom.parse(theme)
        cfg = self.read("npp/config.xml")
        doc = xml.dom.minidom.parseString(cfg.encode("utf-8"))
        gui = {g.getAttribute("name"): g for g in doc.getElementsByTagName("GUIConfig")}
        self.assertEqual(gui["stylerTheme"].getAttribute("path"), theme)
        dm = gui["DarkMode"]
        self.assertEqual((dm.getAttribute("enable"), dm.getAttribute("colorTone"), dm.getAttribute("darkThemeName")), ("yes", "32", info["file"]))
        self.assertEqual(dm.getAttribute("customColorMain"), str(info["darkMode"]["customColorMain"]))
        self.assertEqual(dm.getAttribute("lightThemeName"), "")
        self.assertEqual(dm.getAttribute("darkToolBarIconSet"), "0")
        # every other line is byte for byte the same
        old, new = CONFIG_XML.split("\r\n"), cfg.split("\r\n")
        self.assertEqual(len(old), len(new))
        self.assertEqual([i for i, (a, b) in enumerate(zip(old, new)) if a != b], [7, 8])
        self.assertEqual(self.read("npp/session.xml"), "<NotepadPlus><Session/></NotepadPlus>")
        self.assertEqual(self.read("npp/backup/new 1@2026-12-29_010203"), "unsaved words")
        self.assertTrue(any(b.endswith("config.xml") for b in os.listdir(self.backup)))
        before = self.tree()
        res, _ = self.run_app("notepadpp")
        self.assertIn("already", res["note"])
        self.assertEqual(before, self.tree())

    def test_open_notepadpp_is_left_alone(self):
        self.put("npp/config.xml", CONFIG_XML)
        res, out = self.run_app("notepadpp", "--running", "notepad++,explorer")
        self.assertEqual(res["status"], "by hand")
        self.assertEqual(self.read("npp/config.xml"), CONFIG_XML)
        self.assertTrue(os.path.isdir(os.path.join(self.root, "npp", "themes")))
        self.assertTrue(any("Style Configurator" in m for m in res["manual"]))

    def test_windows_mode_and_old_version(self):
        self.put("npp/config.xml", CONFIG_XML.replace('enableWindowsMode="no"', 'enableWindowsMode="yes"'))
        self.run_app("notepadpp")
        cfg = self.read("npp/config.xml")
        self.assertIn('enable="no"', cfg); self.assertIn('lightThemeName="Theme Mania', cfg)
        old = "\r\n".join(ln for ln in CONFIG_XML.split("\r\n") if "DarkMode" not in ln and "stylerTheme" not in ln)
        self.put("npp/config.xml", old)
        res, _ = self.run_app("notepadpp")
        self.assertEqual(res["status"], "done")
        cfg = self.read("npp/config.xml")
        self.assertIn('<GUIConfig name="stylerTheme" path="', cfg)
        xml.dom.minidom.parseString(cfg.encode("utf-8"))

    def test_dry_run_and_no_config(self):
        self.put("npp/config.xml", CONFIG_XML)
        before = self.tree()
        res, out = self.run_app("notepadpp", "--dry-run")
        self.assertEqual(before, self.tree())
        self.assertIn("[dry run] would select the theme", out)
        os.remove(os.path.join(self.root, "npp", "config.xml"))
        res, _ = self.run_app("notepadpp")
        self.assertEqual(res["status"], "by hand")


if __name__ == "__main__":
    unittest.main(verbosity=1, warnings="ignore")
