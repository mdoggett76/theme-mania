"""Tests for the theme creator's windows (creator_ui.py, ai_settings_ui.py, ui_kit.py).

    python -I installer/test_creator_ui.py            the unit tests, then every screen driven without a human
    python -I installer/test_creator_ui.py --build    the same, plus one whole wizard run to a finished build
    python -I installer/test_creator_ui.py --unit     the unit tests only (no windows)

No AI service is called and no real key is used: ai_engine's network functions are replaced by stand-ins, its
HTTP function is replaced by one that fails the test if anything reaches it, and the settings live in a temporary
file. The windows are made without a frame, fully transparent and behind every other window (ui_kit.QUIET), are
never clicked or typed into, and are photographed with PrintWindow into build\\_v2\\creator_ui\\*.png so that their layout can be looked at.
The --build run makes a theme called "Zz Creator UI Test" from a still of the Glacial backdrop with snow, checks
it is in the theme list, and deletes it and its build again. Nothing is ever applied to the PC.
"""
import ctypes
import ctypes.wintypes
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)                                    # "python -I" leaves the script's folder off the path
os.environ["MANIA_SHARED"] = os.path.join(tempfile.gettempdir(), "mania-creator-test")      # never the real suite folder
LIB = os.path.dirname(HERE)
SHOTS = os.path.join(LIB, "build", "_v2", "creator_ui")
STILL = os.path.join(LIB, "build", "glacial", "backdrop", "still_0000.png")
STILL2 = os.path.join(LIB, "build", "lava", "backdrop", "still_0000.png")
VIDEO = os.path.join(LIB, "build", "glacial", "backdrop", "Glacial Backdrop.mp4")
TEST_NAME = "Zz Creator UI Test"

from PIL import Image  # noqa: E402

import ai_engine  # noqa: E402
import assets  # noqa: E402
import theme_maker as m  # noqa: E402
import ui_kit  # noqa: E402
import creator_ui  # noqa: E402
import ai_settings_ui  # noqa: E402


# ====================================================================== stand-ins for the AI
class FakeAI:
    """Plays the AI services. `fail` (an exception) makes the next calls fail; `threads` records who called."""

    def __init__(self):
        self.fail = None
        self.calls = []
        self.threads = set()
        self.ollama = False
        self.picture_size = (1536, 1024)

    def _called(self, what, *detail):
        self.calls.append((what,) + detail)
        self.threads.add(threading.current_thread().name)
        time.sleep(0.05)
        if self.fail:
            raise self.fail

    def ask_json(self, system, user, schema, temperature=0, image_png=None, **kw):
        self._called("ask", user)
        if "THE THEME NOW" in system:
            return dict(summary="Made the window colour a little darker and left the rest alone.", surface="#060912",
                        primary=None, secondary=None, alert=None, text=None, description=None, tags=[])
        return dict(summary="Deep storm blues, a lightning-yellow highlight and violet at the far end of the gradient.",
                    surface="#0B1022", primary="#FFD84A", secondary="#6A4CF0", alert="#FF5A5A", text="#F4F6FF",
                    description="Thunderstorm theme in dark blues and purples with bright lightning-yellow highlights.",
                    tags=["dark", "blue", "purple", "yellow", "storm"])

    def list_models(self, *, config=None, settings=None):
        self._called("models", config.service if config else None)
        if config and config.service == "ollama":
            if not self.ollama:
                raise ai_engine.AiError("Ollama isn't running. Start Ollama, or set it up in Settings > AI Engine.")
            return ["qwen3:8b", "llama3.2:3b", "mistral:latest"]
        if config and config.service == "claude":
            return [name for name, _note in ai_engine.CLAUDE_MODELS]
        return ["gpt-5.5", "gpt-5.5-mini", "gpt-5.2-nano"]

    def check_login(self, *, config=None, settings=None):
        self._called("check", config.service, config.model)
        (settings or ai_engine.default_settings()).record_usage(config.provider.name, 31, 4)
        return f"The login details are valid. {config.provider.name} answered."

    def ollama_running(self, address=None):
        self._called("ollama?")
        return self.ollama

    def make_image(self, prompt, width, height, *, quality=None, config=None, settings=None):
        self._called("paint", prompt, width, height)
        im = Image.open(STILL2).convert("RGB").resize(self.picture_size, Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        (settings or ai_engine.default_settings()).record_usage("OpenAI", pictures=1)
        return buf.getvalue()


def no_network(*a, **k):
    raise AssertionError("a test tried to reach the network")


def install_fakes():
    fake = FakeAI()
    for name in ("ask_json", "list_models", "check_login", "ollama_running", "make_image"):
        setattr(ai_engine, name, getattr(fake, name))
    ai_engine._http = no_network
    return fake


def temp_settings(folder, engine=None, key=False, model=""):
    s = ai_engine.Settings(os.path.join(folder, f"settings-{time.monotonic_ns()}.json"))
    if engine:
        s.engine = engine
        if key:
            s.set_key(engine, "not-a-real-key-0000")        # made up for the tests; never sent anywhere
        if model:
            s.set_model(engine, model)
    return s


# ====================================================================== unit tests (no windows)
class Ffmpeg(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tm_ffmpeg_test_")
        self.lib = os.path.join(self.tmp, "library")
        os.makedirs(self.lib)
        self.served = os.path.join(self.tmp, "served")
        self._find, self._base, self._part = m.find_ffmpeg, assets.TEST_BASE, assets.PART_SIZE
        m.find_ffmpeg = lambda: None                        # this PC has ffmpeg on PATH: pretend it has not
        assets.TEST_BASE = "file:///" + self.served.replace("\\", "/")
        assets.PART_SIZE = 4096                             # small parts, so the test file comes in several

    def tearDown(self):
        m.find_ffmpeg, assets.TEST_BASE, assets.PART_SIZE = self._find, self._base, self._part
        shutil.rmtree(self.tmp, ignore_errors=True)

    def publish(self, name, data, tag="tools", kind="file", dest="ffmpeg.exe"):
        """what make_package.py does for a theme file: cut it into parts and describe it"""
        src = os.path.join(self.tmp, name)
        with open(src, "wb") as f:
            f.write(data)
        desc = assets.split(src, os.path.join(self.served, tag), f"ffmpeg-{hashlib.sha256(data).hexdigest()[:8]}")
        return dict(desc, tag=tag, kind=kind, dest=dest, what="ffmpeg")

    def test_already_here_downloads_nothing(self):
        m.find_ffmpeg = lambda: r"C:\somewhere\ffmpeg.exe"
        self.assertEqual(creator_ui.ensure_ffmpeg(theme_files={}, library=self.lib), r"C:\somewhere\ffmpeg.exe")

    def test_no_entry_says_so_plainly(self):
        with self.assertRaises(m.ThemeError) as e:
            creator_ui.ensure_ffmpeg(theme_files={"glacial": {"DeskScapes": []}}, library=self.lib, repo="x/y")
        self.assertIn("winget install ffmpeg", str(e.exception))
        self.assertEqual(creator_ui.ffmpeg_items({}), [])

    def test_downloads_a_file_in_parts(self):
        data = os.urandom(10000)
        item = self.publish("ffmpeg.bin", data)
        self.assertGreater(len(item["parts"]), 1)
        seen = []
        exe = creator_ui.ensure_ffmpeg(lambda d, t: seen.append((d, t)), theme_files={"tools/ffmpeg": item},
                                       library=self.lib, repo="owner/repo")
        self.assertEqual(exe, os.path.join(self.lib, "ffmpeg", "ffmpeg.exe"))
        self.assertEqual(open(exe, "rb").read(), data)
        self.assertEqual(seen[-1], (len(data), len(data)))
        self.assertTrue(all(a[0] <= b[0] for a, b in zip(seen, seen[1:])))
        # a second call finds it and downloads nothing (the served files are gone)
        shutil.rmtree(self.served)
        self.assertEqual(creator_ui.ensure_ffmpeg(theme_files={"tools/ffmpeg": item}, library=self.lib), exe)

    def test_downloads_a_zip(self):
        z = os.path.join(self.tmp, "z.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("ffmpeg.exe", b"MZ fake ffmpeg")
            zf.writestr("LICENSE.txt", b"licence")
        item = self.publish("ffmpeg.zip", open(z, "rb").read(), kind="zip", dest="anything/else")
        exe = creator_ui.ensure_ffmpeg(theme_files={"tools": {"ffmpeg": [item]}}, library=self.lib, repo="owner/repo")
        self.assertEqual(open(exe, "rb").read(), b"MZ fake ffmpeg")
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "ffmpeg", "LICENSE.txt")))

    def test_dest_cannot_leave_the_ffmpeg_folder(self):
        item = self.publish("f.bin", b"x" * 100, dest="..\\..\\Windows\\evil.exe")
        (got,) = creator_ui.ffmpeg_items({"tools/ffmpeg": item})
        self.assertEqual(got["dest"], os.path.join("ffmpeg", "evil.exe"))

    def test_a_damaged_download_is_refused(self):
        item = self.publish("ffmpeg.bin", os.urandom(6000))
        part = os.path.join(self.served, "tools", item["parts"][0]["name"])
        with open(part, "r+b") as f:
            f.write(b"\0\0\0\0")
        real_sleep, assets.time.sleep = assets.time.sleep, lambda s: None
        try:
            with self.assertRaises(Exception):
                creator_ui.ensure_ffmpeg(theme_files={"tools/ffmpeg": item}, library=self.lib, repo="owner/repo")
        finally:
            assets.time.sleep = real_sleep
        self.assertFalse(os.path.exists(os.path.join(self.lib, "ffmpeg", "ffmpeg.exe")))

    def test_a_download_without_ffmpeg_exe_says_so(self):
        item = self.publish("other.bin", b"y" * 500, dest="ffprobe.exe")
        with self.assertRaises(m.ThemeError):
            creator_ui.ensure_ffmpeg(theme_files={"tools/ffmpeg": item}, library=self.lib, repo="owner/repo")


class Helpers(unittest.TestCase):
    def test_wallpaper_prompt(self):
        p = creator_ui.wallpaper_prompt("Thunderstorm theme in dark blues.", m.DEFAULT_SEEDS, "Storm")
        for must in ("Thunderstorm theme in dark blues.", "16:9", "No text", "lower third", "#56CEF6", "blue"):
            self.assertIn(must, p)
        self.assertIn("\u201cStorm\u201d", creator_ui.wallpaper_prompt("", None, "Storm"))
        self.assertTrue(creator_ui.wallpaper_prompt("", None, "").startswith("An atmospheric scene."))

    def test_small_paintings_are_enlarged(self):
        with tempfile.TemporaryDirectory() as d:
            buf = io.BytesIO()
            Image.new("RGB", (1536, 1024), (30, 60, 90)).save(buf, "PNG")
            path, painted, enlarged = creator_ui.keep_painted(buf.getvalue(), os.path.join(d, "a", "p.png"))
            self.assertEqual((painted, enlarged), ((1536, 1024), True))
            self.assertEqual(Image.open(path).size, (2560, 1440))
            buf = io.BytesIO()
            Image.new("RGB", (3840, 2160), (30, 60, 90)).save(buf, "JPEG")
            path, painted, enlarged = creator_ui.keep_painted(buf.getvalue(), os.path.join(d, "b.png"))
            self.assertEqual((painted, enlarged, Image.open(path).size), ((3840, 2160), False, (3840, 2160)))
            with self.assertRaises(m.ThemeError):
                creator_ui.keep_painted(b"not a picture", os.path.join(d, "c.png"))

    def test_engine_state(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(creator_ui.engine_state(ai_engine, temp_settings(d))[:2], (True, "Ollama"))
            ok, name, why = creator_ui.engine_state(ai_engine, temp_settings(d, "openai"))
            self.assertEqual((ok, why), (False, "OpenAI has no API key yet."))
            self.assertFalse(creator_ui.engine_state(ai_engine, temp_settings(d, "openai", key=True))[0])
            self.assertTrue(creator_ui.engine_state(ai_engine, temp_settings(d, "openai", True, "gpt-5.5"))[0])
            self.assertTrue(creator_ui.engine_state(ai_engine, temp_settings(d, "claude", True))[0])
            self.assertFalse(creator_ui.engine_state(ai_engine, temp_settings(d, "custom"))[0])

    def test_problems_in_words(self):
        say = lambda e: creator_ui.ai_problem(ai_engine, e)   # noqa: E731
        self.assertEqual(say(ai_engine.AiError("OpenAI is busy. Try again in a minute.", ai_engine.BUSY)),
                         "OpenAI is busy. Try again in a minute.")
        self.assertIn("Wait a minute", say(ai_engine.AiError("Too many requests.", ai_engine.BUSY)))
        self.assertIn("word it another way", say(ai_engine.AiError("OpenAI had a fault (500).", ai_engine.THIS_REQUEST)))
        self.assertIn("Settings > AI Engine", say(ai_engine.AiError("Your OpenAI account has no credit left.")))
        self.assertEqual(say(m.ThemeError("Plain words.")), "Plain words.")


# ====================================================================== the windows, driven without a human
user32 = ctypes.windll.user32 if os.name == "nt" else None


class Driver:
    def __init__(self):
        import tkinter as tk
        ui_kit.QUIET = True
        self.before = user32.GetForegroundWindow()
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-alpha", 0.0)                  # there, and drawn, but not seen
        self.root.geometry("300x200+40+40")
        self.root.lower()
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)          # as theme_mania.main does
        except Exception:  # noqa: BLE001
            pass
        self.tmp = tempfile.mkdtemp(prefix="tm_creator_ui_test_")
        # the user's real settings file is never read or written: "the saved settings" are a temporary file
        os.environ[ai_engine.SETTINGS_ENV] = os.path.join(self.tmp, "default-settings.json")
        self.shots = []
        self.stolen = 0
        os.makedirs(SHOTS, exist_ok=True)
        self.guard()

    def guard(self):
        """If one of our windows was given the keyboard, hand it straight back to the window that had it."""
        fg = user32.GetForegroundWindow()
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
        if pid.value == os.getpid() and self.before and user32.IsWindow(self.before):
            self.stolen += 1
            user32.SetForegroundWindow(self.before)
        elif pid.value != os.getpid() and fg:
            self.before = fg

    def settle(self, *windows, wait=0.35, timeout=60):
        """Runs the Tk loop until the windows' worker threads have finished and their results are shown."""
        limit = time.time() + timeout
        quiet_since = None                                   # idle for `wait` seconds: delayed work has had its turn
        while True:
            self.root.update()
            self.guard()
            busy = any((not w.closed) and (w.jobs or not w.q.empty()) for w in windows)
            now = time.time()
            if busy:
                quiet_since = None
            elif quiet_since is None:
                quiet_since = now
            elif now - quiet_since >= wait:
                break
            if now > limit:
                raise AssertionError("a window was still busy after %d seconds" % timeout)
            time.sleep(0.01)

    def spin(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            self.root.update()
            self.guard()
            time.sleep(0.005)

    def shot(self, widget, name, frame=False):
        """A picture of a window, taken with PrintWindow (the window is transparent and behind the others, but it
        is still drawn; nothing is brought to the front)."""
        for attempt in range(40):                            # a window just made may not have been drawn yet
            self.root.update()
            im = self._print(widget, frame)
            if im.getextrema() != ((0, 0), (0, 0), (0, 0)):
                break
            time.sleep(0.05)
        else:
            raise AssertionError(f"{name}: the picture of the window is blank")
        path = os.path.join(SHOTS, name + ".png")
        im.save(path)
        self.shots.append(path)
        return path

    @staticmethod
    def _print(widget, frame=False):
        hwnd = widget.winfo_id()
        w, h = widget.winfo_width(), widget.winfo_height()
        if frame:                                            # the whole window, with its title bar
            hwnd = user32.GetParent(hwnd)
            r = ctypes.wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            w, h = r.right - r.left, r.bottom - r.top
        gdi = ctypes.windll.gdi32
        dc = user32.GetWindowDC(hwnd)
        mdc = gdi.CreateCompatibleDC(dc)
        bmp = gdi.CreateCompatibleBitmap(dc, w, h)
        gdi.SelectObject(mdc, bmp)
        user32.PrintWindow(hwnd, mdc, 2)

        class Info(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("width", ctypes.c_long), ("height", ctypes.c_long),
                        ("planes", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("compression", ctypes.c_uint32),
                        ("image", ctypes.c_uint32), ("x", ctypes.c_long), ("y", ctypes.c_long),
                        ("used", ctypes.c_uint32), ("important", ctypes.c_uint32)]
        info = Info(ctypes.sizeof(Info), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(info), 0)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(mdc)
        user32.ReleaseDC(hwnd, dc)
        return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1).copy()

    def finish(self):
        self.root.destroy()
        shutil.rmtree(self.tmp, ignore_errors=True)


def text_of(label):
    return label.cget("text")


def check(cond, what):
    if not cond:
        raise AssertionError(what)
    print("  ok  ", what)


def colours_of(slug="glacial"):
    ui = json.load(open(os.path.join(LIB, "build", slug, "theme.json"), encoding="utf-8"))["ui"]
    hx = lambda c: "#%02x%02x%02x" % tuple(c[:3])     # noqa: E731
    return dict(bg=hx(ui["bg"]), panel=hx(ui["panel"]), raised=hx(ui["raised"]), line=hx(ui["line"]),
                accent=hx(ui["accent"]), accentHi=hx(ui["accentHi"]), text=hx(ui["text"]), dim=hx(ui["dim"]),
                warn=hx(ui["warn"]), alert=hx(ui["alert"]))


# ---------------------------------------------------------------------- Settings > AI Engine
def drive_settings(d, fake):
    print("Settings > AI Engine")
    c = colours_of()
    s = temp_settings(d.tmp)
    opened = []
    fake.ollama = False
    w = ai_settings_ui.AiSettingsWindow(d.root, c, s, ai_engine, open_url=opened.append)
    d.settle(w)
    check("isn't running" in text_of(w.status), "Ollama not running is said plainly: " + text_of(w.status)[:60])
    check(text_of(w.usage_text) == "The AI hasn't been used yet this month.", "no use yet this month is said")
    d.shot(w.win, "01_settings_ollama_not_running")
    fake.ollama = True
    w.check_ollama()
    d.settle(w)
    check(text_of(w.status) == "\u2713 Ollama is running and has qwen3:8b.", "Check again finds Ollama and the model")
    check("mistral:latest" in w.widgets["model"].cget("values"), "models already downloaded are offered")
    w.vars["model"].set("gemma3:12b")
    w.check_ollama()
    d.settle(w)
    check("ollama pull gemma3:12b" in text_of(w.status), "a model Ollama has not got is explained")
    d.shot(w.win, "02_settings_ollama_running")
    w.vars["model"].set("qwen3:8b")

    # OpenAI: nothing typed yet, then a key, Find models, Check login details
    w.engine.set("openai")
    w._engine_changed()
    d.settle(w)
    w.check_login()
    check(text_of(w.status).startswith("Paste your API key first"), "checking with no key asks for the key")
    w.widgets["find"].invoke()
    check(not [x for x in fake.calls if x[0] == "models" and x[1] == "openai"], "nothing is sent without a key")
    w.vars["key"].set("not-a-real-key-0000")
    check(w.widgets["key"].cget("show") == "\u25cf", "the key box is masked")
    w.check_login()
    check(text_of(w.status).startswith("Choose a model first"), "checking with no model asks for one")
    w.find_models()
    check(text_of(w.status) == "Asking for its models…" and "disabled" in w.widgets["find"].state(),
          "while asking, the status says so and the buttons are off (the window is not frozen)")
    d.settle(w)
    check(text_of(w.status) == "\u2713 3 models found. Pick one from the Model box.", "Find models lists them")
    w.vars["model"].set("gpt-5.5")
    w.check_login()
    d.settle(w)
    check(text_of(w.status) == "\u2713 The login details are valid. OpenAI answered.", "Check login details succeeds")
    check("MainThread" not in fake.threads, "every call to a service ran on a worker thread")
    check(text_of(w.usage_text).startswith("OpenAI: 1 request"), "this month's use is shown: " + text_of(w.usage_text))
    check(w.vars["image_model"].get() == ai_engine.IMAGE_MODELS["openai"], "the picture model is prefilled")
    w.quality.set("medium")
    w.card.winfo_children()[0].focus_set()
    d.shot(w.win, "03_settings_openai")
    for child in w.card.winfo_children():
        if str(child.cget("text") if "text" in child.keys() else "") == "Get a key…":
            child.invoke()
    check(opened == ["https://platform.openai.com/api-keys"], "Get a key… opens the service's key page")

    # an error from the service is shown in its own words
    fake.fail = ai_engine.AiError("OpenAI refused the API key. Check it in Settings > AI Engine.")
    w.check_login()
    d.settle(w)
    check(text_of(w.status) == fake.fail.message, "a refused key shows AiError.message")
    d.shot(w.win, "04_settings_openai_refused")
    fake.fail = None

    w.engine.set("gemini")
    w._engine_changed()
    d.settle(w)
    check("image_model" in w.vars and "Picture quality" not in [x.cget("text") for x in w.card.winfo_children()
                                                                if "text" in x.keys()],
          "Gemini has a picture model but no picture quality")
    d.shot(w.win, "05_settings_gemini")
    w.engine.set("claude")
    w._engine_changed()
    w.vars["key"].set("not-a-real-key-1111")
    d.settle(w)
    check("image_model" not in w.vars, "Claude has no picture settings")
    check(text_of(w.note).startswith("Recommended."), "Claude's model has its note")
    d.shot(w.win, "06_settings_claude")
    w.engine.set("openrouter")
    w._engine_changed()
    d.settle(w)
    d.shot(w.win, "07_settings_openrouter")
    w.engine.set("custom")
    w._engine_changed()
    d.settle(w)
    w.find_models()
    check(text_of(w.status).startswith("Type the service's address first"), "another service needs its address")
    w.vars["address"].set("http://localhost:1234/v1")
    d.shot(w.win, "08_settings_custom")

    # a short window scrolls
    w.win.geometry("700x500")
    d.settle(w)
    check(w.scroll._shown, "a short window gets a scroll bar")
    d.shot(w.win, "09_settings_small_window")

    # closing saves; nothing was saved before
    check(s.engine == "ollama" and s.get_key("openai") is None, "nothing is saved while the window is open")
    w.engine.set("openai")
    w._engine_changed()
    w.close()
    check(w.closed and s.engine == "openai", "closing saves the chosen engine")
    check(s.get_key("openai") == "not-a-real-key-0000" and s.get_model("openai") == "gpt-5.5", "…the key and the model")
    check(s.image_quality == "medium" and s.get_address("custom") == "http://localhost:1234/v1", "…quality and address")
    raw = open(s.path, encoding="utf-8").read()
    check("not-a-real-key" not in raw and "dpapi:" in raw, "the key is stored encrypted, never as typed")
    check(ai_engine.supports_images(settings=s), "with OpenAI chosen, pictures are offered")
    return s


# ---------------------------------------------------------------------- the wizard
def new_wizard(d, settings, **kw):
    w = creator_ui.CreatorWizard(d.root, colours_of(), ai=ai_engine, settings=settings,
                                 painted_dir=os.path.join(d.tmp, "painted"), **kw)
    w.confirm = lambda *a, **k: True
    w.ask_open = lambda **k: STILL
    w.ask_colour = lambda **k: ((250, 250, 250), "#fafafa")
    return w


def drive_wizard(d, fake, settings):
    print("Create a theme: name and colours")
    w = new_wizard(d, settings)
    d.settle(w)
    d.shot(w.win, "10_wizard_name_empty")
    w.next_clicked()
    check(w.page == 0 and "2 to 40 characters" in text_of(w.status), "an empty name is refused in plain words")
    w.name.set("Glacial")
    w.next_clicked()
    check(w.page == 0 and "one of Theme Mania's own themes" in text_of(w.status), "a built-in theme's name is refused")
    d.shot(w.win, "11_wizard_name_refused")
    w.name.set("  Zz   Creator UI Test ")
    w.next_clicked()
    check(w.page == 1 and w.name.get() == TEST_NAME, "a good name goes on to Colours (and is tidied)")
    d.settle(w)
    check(text_of(w.ai_who) == "Will be answered by OpenAI. Choose the AI in Settings > AI Engine.", text_of(w.ai_who))
    d.shot(w.win, "12_colours_start")

    # the AI: first answer, a follow-up, then each kind of failure
    w.ask_ai()
    check("Type what the theme should look like" in text_of(w.ai_status), "asking with nothing typed says so")
    w.ai_text.insert("1.0", "a thunderstorm in dark blues with lightning-yellow highlights")
    w.ask_ai()
    check(text_of(w.ai_status) == "Asking OpenAI…" and "disabled" in w.ask_btn.state(), "asking shows a note; Ask is off")
    d.settle(w)
    check(w.seeds["primary"] == "#FFD84A" and w.seeds["surface"] == "#0B1022", "the AI's colours are taken")
    check(text_of(w.ai_who) == "Answered by OpenAI. Choose the AI in Settings > AI Engine.", text_of(w.ai_who))
    check(w.description().startswith("Thunderstorm theme"), "an empty description takes the AI's")
    check(text_of(w.ai_status).startswith("Deep storm blues"), "the AI's summary is shown")
    d.shot(w.win, "13_colours_ai_answer")
    w.ai_text.insert("1.0", "a bit darker")
    w.ask_ai()
    d.settle(w)
    check(w.seeds["surface"] == "#060912" and w.seeds["primary"] == "#FFD84A", "a follow-up changes only what was asked")
    check(len(w.ai_result["history"]) == 2, "the follow-up refines the previous answer")
    d.shot(w.win, "14_colours_ai_follow_up")
    for kind, message, expect in (
            (ai_engine.BUSY, "OpenAI is busy, or your account has reached its limit. Try again in a minute.", None),
            (ai_engine.THIS_REQUEST, "OpenAI's answer wasn't understood. Try again, or try another model.", None),
            (ai_engine.THIS_REQUEST, "OpenAI took too long to answer.", "Try again, or word it another way."),
            (ai_engine.SETUP, "Your OpenAI account has no credit left.", "Put it right in Settings > AI Engine.")):
        fake.fail = ai_engine.AiError(message, kind)
        before = dict(w.seeds)
        w.ai_text.insert("1.0", "warmer highlights")
        w.ask_ai()
        d.settle(w)
        check(text_of(w.ai_status) == message + (" " + expect if expect else "") and w.seeds == before
              and "disabled" not in w.ask_btn.state(), f"a '{kind}' failure is said and nothing changes: {message[:40]}")
        w.ai_text.delete("1.0", "end")
    d.shot(w.win, "15_colours_ai_error")
    fake.fail = None
    w.ai_start_again()
    check(w.ai_result is None and not w.afresh_btn.winfo_manager(), "Start again forgets the earlier answers")

    # no engine set up: the AI part is off, with the reason
    bare = temp_settings(d.tmp, "gemini")
    w.settings = bare
    w.refresh_ai_state()
    d.settle(w)
    check(text_of(w.ai_who) == "Google Gemini has no API key yet. Choose the AI in Settings > AI Engine."
          and "disabled" in w.ask_btn.state() and str(w.ai_text.cget("state")) == "disabled",
          "with no key the AI part is off and says why")
    d.shot(w.win, "16_colours_no_engine")
    fake.ollama = False
    w.settings = temp_settings(d.tmp)                       # Ollama (the default), not running
    w.refresh_ai_state()
    d.settle(w)
    check(text_of(w.ai_who).startswith("Ollama isn't running on this PC") and "disabled" in w.ask_btn.state(),
          "Ollama not running turns the AI part off and says why")
    fake.ollama = True
    w.refresh_ai_state()
    d.settle(w)
    check(text_of(w.ai_who).startswith("Will be answered by Ollama.") and "disabled" not in w.ask_btn.state(),
          "Ollama running turns it on")
    # the AI Engine window opens from here and its changes are picked up when it closes
    sw = w.open_ai_settings()
    d.settle(w, sw)
    sw.engine.set("openai")
    sw._engine_changed()
    sw.vars["key"].set("not-a-real-key-0000")
    sw.vars["model"].set("gpt-5.5")
    sw.close()
    d.settle(w)
    check(text_of(w.ai_who).startswith("Will be answered by OpenAI."), "choosing an engine in Settings is picked up")
    w.settings = settings

    # from a picture, and by hand
    w.colours_from_picture()
    d.settle(w)
    check(text_of(w.from_pic_note).startswith("Colours taken from still_0000.png."), text_of(w.from_pic_note))
    check(w.picture_path == os.path.abspath(STILL), "the picture is offered as the backdrop too")
    check(text_of(w.notes_head) == "Nothing needed correcting", "good colours need no correction, and that is said")
    d.shot(w.win, "17_colours_from_picture")
    w.pick_colour("surface")                                # the stand-in chooser answers near white
    d.settle(w)
    check(w.seeds["surface"] == "#FAFAFA" and "darkened" in text_of(w.notes), "a light surface is corrected and said")
    w.ask_colour = lambda **k: ((20, 20, 30), "#14141e")
    w.pick_colour("primary")
    d.settle(w)
    check("lightened" in text_of(w.notes) and len(w.palette.notes) >= 2, "a dark accent is corrected and said")
    d.shot(w.win, "18_colours_by_hand_corrected")
    w.ask_colour = lambda **k: (None, None)
    before = dict(w.seeds)
    w.pick_colour("text")
    check(w.seeds == before, "cancelling the colour chooser changes nothing")
    w.colours_from_picture(STILL)
    d.settle(w)

    print("Create a theme: backdrop")
    w.next_clicked()
    d.settle(w)
    check(w.page == 2 and "disabled" not in w.kind_radios["ai"].state() and not w.painter_note.winfo_manager(),
          "with OpenAI chosen, the painted picture is offered")
    check(w.photo is not None and "as it will fill the desktop" in text_of(w.shot_note), "the picture is previewed")
    d.shot(w.win, "20_backdrop_picture")
    w.kind.set("motion")
    w.kind_changed()
    d.settle(w)
    check("disabled" in w.play_btn.state(), "Play preview is off until an effect is ticked")
    w.next_clicked()
    check(w.page == 2 and text_of(w.status).startswith("Tick at least one kind of motion"), "motion needs an effect")
    w.effects["snow"].set(True)
    w.effects["drift"].set(True)
    w.strength.set(0.8)
    w.motion_changed()
    d.settle(w)
    check("snow" in text_of(w.shot_note) and "disabled" not in w.play_btn.state(), "a still with the motion is shown")
    d.shot(w.win, "21_backdrop_motion_still")
    w.toggle_play()
    player = w.player
    d.spin(1.5)
    check(player.count >= 10 and player.error is None, f"Play preview shows moving frames ({player.count} in 1.5 s)")
    d.shot(w.win, "22_backdrop_motion_playing")
    w.toggle_play()
    check(w.player is None and player.stop.is_set() and text_of(w.play_btn) == "Play preview", "Stop preview stops it")
    d.settle(w)

    w.kind.set("video")
    w.kind_changed()
    d.settle(w)
    w.choose_video(STILL)
    check("not a video file" in text_of(w.video_note), "a picture is refused as a video")
    w.choose_video(VIDEO)
    d.settle(w, timeout=60)
    check("2560 \u00d7 1440" in text_of(w.shot_note) and w.photo is not None, "a frame of the video is shown")
    d.shot(w.win, "23_backdrop_video")

    # painted by the AI
    w.kind.set("ai")
    w.kind_changed()
    d.settle(w)
    prompt = w.prompt.get("1.0", "end").strip()
    check(prompt.startswith(w.description().rstrip(".")) and "16:9" in prompt and "No text" in prompt,
          "the description of the wallpaper is written from the theme's")
    check("paid for from your account with OpenAI" in text_of(w.cost_note) and "2560 × 1440" in text_of(w.cost_note),
          "the cost reminder and the size asked for are shown")
    check(text_of(w.paint_btn) == "Paint it", "the button says Paint it")
    w.next_clicked()
    check(w.page == 2 and text_of(w.status).startswith("Press Paint it first"), "Next waits for a painted picture")
    d.shot(w.win, "24_backdrop_ai_before")
    w.paint_picture()
    check("is painting" in text_of(w.paint_status) and "disabled" in w.paint_btn.state() and w.paint_bar.winfo_manager(),
          "painting shows a note and a moving bar; the button is off")
    d.settle(w)
    check(os.path.isfile(w.ai_picture) and Image.open(w.ai_picture).size == (2560, 1440), "the painting is kept at 2560 × 1440")
    check("Painted at 1536 \u00d7 1024" in text_of(w.paint_status) and "may look a little soft" in text_of(w.paint_status),
          "an enlarged painting is said to be perhaps soft")
    check(text_of(w.paint_btn) == "Paint again" and not w.paint_bar.winfo_manager() and w.photo is not None,
          "the result is shown and Paint again is offered")
    check(w.backdrop() == {"picture": w.ai_picture}, "the painting is then used like the user's own picture")
    w.ai_motion.set(True)
    w.kind_changed()
    w.effects["snow"].set(False)
    w.effects["drift"].set(False)
    w.effects["embers"].set(True)
    w.motion_changed()
    d.settle(w)
    check(w.backdrop()["effects"] == ["embers"], "…with motion too if wanted")
    d.shot(w.win, "25_backdrop_ai_painted_with_motion")
    first = w.ai_picture
    fake.fail = ai_engine.AiError("OpenAI refused to make the picture: it may break the content rules. "
                                  "Try wording the description another way.", ai_engine.THIS_REQUEST)
    w.paint_picture()
    d.settle(w)
    check(text_of(w.paint_status) == fake.fail.message and w.ai_picture == first and "disabled" not in w.paint_btn.state(),
          "a refusal is shown in the service's words and the earlier painting is kept")
    d.shot(w.win, "26_backdrop_ai_refused")
    fake.fail = None
    w.use_picture_colours()
    d.settle(w)
    check(w.colours_from == "taken from the backdrop picture" and "now come from this picture" in text_of(w.use_colours_note),
          "Use the picture's colours refreshes the palette from the painting")

    # an engine that cannot paint: the choice is greyed, with the reason
    w.settings = temp_settings(d.tmp, "claude", key=True)
    w.refresh_painter()
    w.kind_changed()
    d.settle(w)
    check("disabled" in w.kind_radios["ai"].state() and w.painter_note.winfo_manager()
          and "needs OpenAI or Google Gemini" in text_of(w.painter_note) and w.kind.get() != "ai",
          "with Claude chosen, the painted picture is greyed and says what it needs")
    d.shot(w.win, "27_backdrop_no_painter")
    w.settings = settings
    w.refresh_painter()

    # no ffmpeg: said plainly, Next waits, nothing crashes
    real = m.find_ffmpeg
    m.find_ffmpeg = lambda: None
    try:
        w.kind.set("picture")
        w.kind_changed()
        w.refresh_ffmpeg()
        d.settle(w)
        check(w.ffmpeg_box.winfo_manager() and "ffmpeg" in text_of(w.ffmpeg_note)
              and "winget install ffmpeg" in text_of(w.ffmpeg_note) and text_of(w.ffmpeg_btn) == "Check again",
              "a missing ffmpeg is said plainly, with what to do")
        w.next_clicked()
        check(w.page == 2 and "ffmpeg is needed" in text_of(w.status), "Next waits until ffmpeg is there")
        d.shot(w.win, "28_backdrop_no_ffmpeg")
        w.ffmpeg_clicked()
        check("still was not found" in text_of(w.status), "Check again says it is still missing")
        w.kind.set("video")
        w.kind_changed()
        d.settle(w)
        w.theme_files = {"tools/ffmpeg": dict(kind="file", tag="tools", size=95_000_000, sha256="0" * 64,
                                              parts=[dict(name="ffmpeg.part01", size=95_000_000, sha256="0" * 64)])}
        w.refresh_ffmpeg()
        d.settle(w)
        check(text_of(w.ffmpeg_btn) == "Download ffmpeg (95 MB)" and "can download it" in text_of(w.ffmpeg_note),
              "with a tools/ffmpeg entry the download is offered")
        d.shot(w.win, "29_backdrop_ffmpeg_download_offered")
        w.theme_files = None
    finally:
        m.find_ffmpeg = real
    w.ffmpeg_clicked()
    d.settle(w)
    check(not w.ffmpeg_box.winfo_manager(), "once ffmpeg is found the note goes away")

    print("Create a theme: build (with stand-ins for the build)")
    w.choose_picture(STILL)
    w.kind.set("motion")
    w.kind_changed()
    for e in w.effects.values():
        e.set(False)
    w.effects["snow"].set(True)
    w.seconds.set(4)
    w.motion_changed()
    d.settle(w)
    w.next_clicked()
    d.settle(w)
    check(w.page == 3 and text_of(w.next_btn) == "Build theme", "the last step offers Build theme")
    check("snow" in text_of(w.sum_labels["Backdrop"]) and "4 second loop" in text_of(w.sum_labels["Backdrop"]),
          "the summary names the backdrop: " + text_of(w.sum_labels["Backdrop"]))
    d.shot(w.win, "30_build_summary")

    real_create, real_build, real_delete = m.create_theme, m.build_theme, m.delete_theme
    gate = threading.Event()
    made = {}

    def fake_create(name, seeds, backdrop, description="", author="", **kw):
        made.update(name=name, seeds=seeds, backdrop=backdrop, description=description, kw=kw)
        return m.slug_for(name)

    def fake_build(slug, progress=None, log=None, *, only=None, render=False, cancel=None):
        for i, (step, text) in enumerate(m.STEPS[:4]):
            progress(i, len(m.STEPS), text)
            log(f"== {text}")
            log(f"   {step} ...")
        gate.wait(20)
        if cancel.is_set():
            raise m.ThemeError("The build was stopped.")
        raise m.BuildError("skin", "Traceback (most recent call last):\n  build_skin.py: something broke")
    deleted = []
    m.create_theme, m.build_theme, m.delete_theme = fake_create, fake_build, deleted.append
    try:
        w.next_clicked()
        d.spin(0.6)
        check(w.building and text_of(w.cancel_btn) == "Stop" and "disabled" in w.back_btn.state()
              and "disabled" in w.next_btn.state() and text_of(w.step_label).startswith(f"Step 4 of {len(m.STEPS)}"),
              "while building: a step name, a bar, Stop, and Back and Build are off: " + text_of(w.step_label))
        check(made["backdrop"] == {"picture": os.path.abspath(STILL), "effects": ["snow"], "seconds": 4, "strength": 0.8}
              and made["name"] == TEST_NAME and made["seeds"] == w.seeds, "create_theme is given what was chosen")
        d.shot(w.win, "31_build_running")
        gate.set()
        d.settle(w)
        check(not w.building and "stopped at" in text_of(w.step_label) and text_of(w.next_btn) == "Build again"
              and "disabled" not in w.back_btn.state(), "a failed step is named; Back and Build again are offered")
        check("The 'skin' step failed." in w.log.get("1.0", "end"), "the log says which step failed")
        d.shot(w.win, "32_build_failed")
        # Stop during a build stops it and keeps the window
        gate.clear()
        w.next_clicked()
        d.spin(0.4)
        w.cancel_clicked()
        check(w.cancel_build.is_set() and text_of(w.step_label) == "Stopping the build…", "Stop asks the build to stop")
        gate.set()
        d.settle(w)
        check(not w.closed and text_of(w.step_label) == "The build was stopped.", "…and says it was stopped")
        # closing an unfinished new theme leaves nothing behind
        w.close()
        check(w.closed and deleted == [m.slug_for(TEST_NAME)], "closing removes the half-made theme")
        check(not os.path.exists(w.tmp), "the wizard's temporary folder is removed")
    finally:
        m.create_theme, m.build_theme, m.delete_theme = real_create, real_build, real_delete
        gate.set()


# ---------------------------------------------------------------------- the main window
def fake_rows(self):
    """stands in for App.refresh, which runs Setup-Theme.ps1 -Check: the tests leave the PC's state alone"""
    self.show_rows(dict(name=self.theme["name"], parts=[
        dict(part="WindowBlinds", label="Window frames and taskbar", ready=True, installed=True, note=""),
        dict(part="DeskScapes", label="Animated backdrop", ready=True, installed=True, note=""),
        dict(part="CursorFX", label="Cursor", ready=False, installed=False, note="not on this PC")]))


class FakeBox:
    def __init__(self):
        self.said = []
        self.answer = True

    def askyesno(self, title, text, **k):
        self.said.append(("ask", text))
        return self.answer

    def showinfo(self, title, text, **k):
        self.said.append(("info", text))

    def showwarning(self, title, text, **k):
        self.said.append(("warning", text))


def open_main(d):
    import theme_mania as tm
    tm.App.refresh = fake_rows
    d.root.geometry("1000x900+40+40")
    app = tm.App(d.root)
    app.creator.box = FakeBox()
    return tm, app


def drive_main(d, tm, app):
    print("The main window")
    d.settle()
    hooks = app.creator
    check(hooks is not None and text_of(hooks.create_btn) == "Create a theme…", "the main window has Create a theme…")
    check(not hooks.mine.winfo_manager(), "a built-in theme has no Edit, Export or Delete")
    check(not any("(mine)" in n for n in hooks.names()[:3]), "built-in themes are not marked")
    d.shot(d.root, "40_main_window")
    s = hooks.settings()
    d.settle(s)
    check(not s.closed and s.win.winfo_exists(), "Settings… opens the AI Engine window")
    s.engine.set(s.settings.engine)
    ui_closed = s.win
    # leave the real settings exactly as they are: close without the saving step
    ui_kit.Window.close(s)
    check(not ui_closed.winfo_exists(), "…and it closes")
    wz = hooks.create()
    d.settle(wz)
    check(wz.page == 0 and not wz.closed, "Create a theme… opens the wizard at step 1")
    wz.confirm = lambda *a, **k: True
    wz.close()


def drive_build(d, fake, settings, tm, app):
    """One whole run: name, colours from the picture, a picture with snow, a real build, the theme in the list,
    then Edit, Export, Delete and Import, and everything removed again."""
    print("One whole run to a finished build (this takes a few minutes)")
    hooks = app.creator
    slug = m.slug_for(TEST_NAME)
    if m.is_user_theme(slug):
        m.delete_theme(slug)
    out = None
    try:
        w = creator_ui.CreatorWizard(d.root, app.colours, on_built=hooks.reload, ai=ai_engine, settings=settings,
                                     painted_dir=os.path.join(d.tmp, "painted"))
        w.confirm = lambda *a, **k: True
        w.name.set(TEST_NAME)
        w.desc.insert("1.0", "A test of the theme creator: snow over a glacier.")
        w.next_clicked()
        w.colours_from_picture(STILL)
        d.settle(w)
        w.next_clicked()
        w.kind.set("motion")
        w.effects["snow"].set(True)
        w.seconds.set(4)
        w.kind_changed()
        d.settle(w)
        w.next_clicked()
        check(w.page == 3, "the wizard reaches the build step")
        t0 = time.time()
        w.next_clicked()
        shot = False
        while w.building or w.jobs:
            d.root.update()
            d.guard()
            time.sleep(0.02)
            if not shot and time.time() - t0 > 25:
                d.shot(w.win, "33_real_build_running")
                shot = True
            if time.time() - t0 > 1500:
                w.cancel_clicked()
                raise AssertionError("the build took more than 25 minutes")
        d.settle(w)
        print(f"       the build took {time.time() - t0:.0f} seconds")
        print("       " + text_of(w.step_label))
        check(w.built and text_of(w.next_btn) == "Close", "the build finished: " + text_of(w.step_label)[:50])
        check("disabled" in w.back_btn.state() and "disabled" in w.cancel_btn.state(), "only Close is left to press")
        d.shot(w.win, "34_real_build_done")
        with open(os.path.join(d.tmp, "build_log.txt"), "w", encoding="utf-8") as f:
            f.write(w.log.get("1.0", "end"))
        shutil.copyfile(os.path.join(d.tmp, "build_log.txt"), os.path.join(SHOTS, "real_build_log.txt"))
        mine = [t for t in m.list_user_themes() if t["slug"] == slug]
        check(mine and mine[0]["built"], "theme_maker lists the theme as built")
        video = os.path.join(m.BUILD, slug, "backdrop", f"{TEST_NAME} Backdrop.mp4")
        check(os.path.isfile(video) and os.path.getsize(video) > 100_000, "the backdrop video was made")
        before = app.theme["slug"]
        w.next_clicked()                                     # Close
        d.settle()
        check(w.closed and app.theme["slug"] == slug and before != slug,
              "after closing, the new theme is selected in the main window's list")
        check(app.theme_box.get() == TEST_NAME + "  (mine)", "it is marked as the user's own: " + app.theme_box.get())
        check(hooks.mine.winfo_manager() != "", "Edit…, Export… and Delete are offered for it")
        check(not app.busy and app.log.get("1.0", "end").strip() == "", "nothing was applied")
        d.shot(d.root, "41_main_window_own_theme")

        # Edit: the wizard reopens with everything as it was made
        e = hooks.edit()
        e.confirm = lambda *a, **k: True
        d.settle(e)
        check(e.name.get() == TEST_NAME and "disabled" in e.name_entry.state(), "Edit… opens with the name, fixed")
        check(e.seeds == w.seeds and e.kind.get() == "motion" and e.chosen_effects() == ["snow"]
              and e.loop_seconds() == 4, "…and the colours, the backdrop choice and the motion")
        d.shot(e.win, "42_edit_name")
        e.next_clicked()
        e.next_clicked()
        d.settle(e)
        check(e.page == 2 and e.photo is not None and "The theme's own picture" in text_of(e.picture_note),
              "the theme's own picture is shown on the backdrop step")
        d.shot(e.win, "43_edit_backdrop")
        e.close()
        check(e.closed and m.is_user_theme(slug), "closing Edit without building leaves the theme as it was")

        # Export, Delete (with its warning), Import
        out = os.path.join(d.tmp, TEST_NAME + m.EXPORT_TYPE)
        hooks.dialogs = type("D", (), {"asksaveasfilename": staticmethod(lambda **k: out),
                                       "askopenfilename": staticmethod(lambda **k: out)})
        hooks.export()
        check(os.path.isfile(out) and hooks.box.said[-1][0] == "info", "Export… writes a .tmtheme file")
        hooks.box.answer = False
        hooks.delete()
        check(m.is_user_theme(slug) and "does not undo what is already applied" in hooks.box.said[-1][1],
              "Delete asks first and says it does not undo what is applied; No keeps the theme")
        hooks.box.answer = True
        hooks.delete()
        d.settle()
        check(not m.is_user_theme(slug) and not os.path.exists(os.path.join(m.BUILD, slug)),
              "Delete removes the theme and its build")
        check(app.theme["slug"] != slug and TEST_NAME + "  (mine)" not in app.theme_box.cget("values"),
              "…and it leaves the list")
        i = hooks.import_()
        i.confirm = lambda *a, **k: True
        d.settle(i)
        check(i is not None and i.page == 3 and m.is_user_theme(slug) and text_of(i.next_btn) == "Build theme"
              and "has been imported" in text_of(i.step_label) and "theme's own picture" in text_of(i.sum_labels["Backdrop"]),
              "Import… brings the theme in and opens the build step")
        d.shot(i.win, "44_import_ready_to_build")
        i.close()
        check(not m.is_user_theme(slug), "closing without building removes the imported theme again")
    finally:
        if m.is_user_theme(slug):
            m.delete_theme(slug)
        for base in (m.BUILD, m.THEMES):
            leftover = os.path.join(base, slug)
            if os.path.isdir(leftover):
                shutil.rmtree(leftover)
    check(not os.path.exists(os.path.join(m.THEMES, slug)) and not os.path.exists(os.path.join(m.BUILD, slug)),
          "the test theme and its build folder are gone")


def drive_framed(d):
    """The windows as the user gets them: with a title bar, in front of the main window, holding the keyboard.
    They are made fully transparent first, so nothing shows; the keyboard is handed straight back."""
    print("The windows as the user gets them (framed)")
    ui_kit.QUIET = False
    try:
        s = ai_settings_ui.AiSettingsWindow(d.root, colours_of(), temp_settings(d.tmp), ai_engine)
        s.win.attributes("-alpha", 0.0)
        s.show()
        d.settle(s)
        check(s.win.winfo_viewable() and s.win.title() == "Settings: AI Engine", "the AI Engine window opens with its title")
        check(s.win.grab_current() == s.win, "the main window waits behind it")
        check(s.win.minsize() == (620, 480) and s.win.resizable() == (True, True), "it can be resized, down to a sensible size")
        d.shot(s.win, "50_settings_framed", frame=True)
        check(s.win.bind("<Escape>") and s.win.bind("<Return>"), "Escape and Enter are wired to it")
        s.close()
        d.settle()
        check(s.closed, "it closes")
        w = creator_ui.CreatorWizard(d.root, colours_of(), ai=ai_engine, settings=temp_settings(d.tmp),
                                     painted_dir=os.path.join(d.tmp, "painted"))
        w.win.attributes("-alpha", 0.0)
        w.show()
        d.settle(w)
        check(w.win.winfo_viewable() and w.win.title() == "Create a theme", "the wizard opens with its title")
        check(w.win.focus_lastfor() == w.name_entry, "the keyboard starts in the Name box")
        check(w.win.minsize() == (940, 640) and w.win.resizable() == (True, True), "it can be resized, down to a sensible size")
        order = []
        wid = w.name_entry
        for _ in range(6):
            order.append(wid)
            wid = wid.tk_focusNext()
        check(order == [w.name_entry, w.desc, w.cancel_btn, w.next_btn, w.name_entry, w.desc],
              "Tab goes Name, Description, Cancel, Next (Back is off on the first step)")
        d.shot(w.win, "51_wizard_framed", frame=True)
        w.win.geometry("940x640")
        w.name.set(TEST_NAME)
        w.next_clicked()
        w.next_clicked()
        w.kind.set("ai") if w.can_paint else w.kind.set("motion")
        w.kind_changed()
        d.settle(w)
        d.shot(w.win, "52_wizard_smallest_size", frame=True)
        w.confirm = lambda *a, **k: True
        check(w.win.bind("<Escape>") and w.win.bind("<Return>"), "Escape and Enter are wired to it")
        w.close()
        d.settle()
        check(w.closed, "it closes (after asking)")
    finally:
        ui_kit.QUIET = True


def drive(build):
    fake = install_fakes()
    d = Driver()
    slug = m.slug_for(TEST_NAME)
    if m.is_user_theme(slug):                                # left by a run that was interrupted
        m.delete_theme(slug)
    try:
        settings = drive_settings(d, fake)
        drive_wizard(d, fake, settings)
        tm, app = open_main(d)
        drive_main(d, tm, app)
        drive_framed(d)
        if build:
            drive_build(d, fake, settings, tm, app)
        print(f"\n{len(d.shots)} pictures of the screens are in {SHOTS}")
        if d.stolen:
            print(f"(the keyboard was handed back to the window in front {d.stolen} time(s))")
    finally:
        d.finish()


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):                  # the ticks and dots print whatever the console's code page
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = [a for a in sys.argv[1:] if a.startswith("--")]
    sys.argv = [a for a in sys.argv if not a.startswith("--")]
    result = unittest.main(exit=False, verbosity=1, warnings="ignore").result
    if not result.wasSuccessful():
        sys.exit(1)
    if "--unit" not in args:
        drive("--build" in args)
        print("All the screens were driven without a problem.")
