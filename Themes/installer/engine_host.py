"""Theme Mania's engine: the Python side of the app, with no window of its own.

The app itself is C# (app/ThemeMania). It carries this program as python\\ThemeManiaEngine.exe, so the PC needs no
Python, and uses it in two ways:

    ThemeManiaEngine.exe --run-script <script.py> [args...]     the engine's Python for Setup-Theme.ps1, Build-Theme.ps1
    ThemeManiaEngine.exe -c <code> [args...]                    and the theme scripts (THEME_PYTHON names this exe)
    ThemeManiaEngine.exe --serve                                the helper the app talks to while it is open

--serve reads one JSON object a line from standard input and writes one a line to standard output:

    app     {"id": 7, "call": "seeds_from_picture", "args": {"path": "C:\\\\a.png"}}
    engine  {"id": 7, "event": "progress", "data": {...}}       any number of these while the call runs
            {"id": 7, "result": ...}                            or {"id": 7, "error": {"kind", "message"}}
    app     {"cancel": 7}                                       asks a call that can be stopped to stop

Each call runs on a thread of its own, so a long build never holds up a picture. An error's kind says whether its
message is plain English meant for the user ("theme", "ai", "cancelled") or something unexpected ("other"). Whatever
the modules print goes to standard error, which the app writes to its log. When standard input closes (the app has
gone, however it went), the lights are given back, the Ollama started here is stopped, and the engine ends.

THEME_MANIA_LIBRARY names the theme library to work on.
"""
import os
import runpy
import sys


def run_script_mode(argv):
    if argv[0] == "--run-script":
        script = argv[1]
        sys.argv = [script] + argv[2:]
        sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
        runpy.run_path(script, run_name="__main__")
    elif argv[0] == "-c":
        sys.argv = ["-c"] + argv[2:]
        exec(compile(argv[1], "<engine -c>", "exec"), {"__name__": "__main__"})  # noqa: S102


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] in ("--run-script", "-c"):
    _args = sys.argv[1:]
    if _args[0] == "--run-script" and _args[1] == "-c":          # Py -c "..." through the setup's Py helper
        _args = _args[1:]
    try:
        run_script_mode(_args)
    except SystemExit as _e:
        sys.exit(_e.code)
    sys.exit(0)

import base64                                                    # noqa: E402
import contextlib                                                # noqa: E402
import datetime                                                  # noqa: E402
import importlib                                                 # noqa: E402
import io                                                        # noqa: E402
import json                                                      # noqa: E402
import queue                                                     # noqa: E402
import subprocess                                                # noqa: E402
import threading                                                 # noqa: E402
import time                                                      # noqa: E402
import traceback                                                 # noqa: E402

if not getattr(sys, "frozen", False):                            # "python -I" leaves the script's folder off the path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PROTOCOL = 1
PREVIEW = (480, 270)                 # the theme creator's backdrop preview, 16:9
PREVIEW_FPS = 15
NO_WINDOW = 0x08000000 if os.name == "nt" else 0

CALLS = {}


def call(fn):
    CALLS[fn.__name__] = fn
    return fn


class Cancelled(Exception):
    pass


class Context:
    """One call being answered: what it says meanwhile, and whether it was asked to stop."""

    def __init__(self, host, number):
        self.host, self.number = host, number
        self.cancel = threading.Event()

    def event(self, name, **data):
        self.host.send({"id": self.number, "event": name, "data": data})

    def check(self):
        if self.cancel.is_set():
            raise Cancelled()


class Paced:
    """Progress that can come thousands of times a second, passed on five times a second (and at the end)."""

    def __init__(self, ctx):
        self.ctx, self.last = ctx, 0.0

    def __call__(self, done, total):
        now = time.monotonic()
        if done >= total or now - self.last > 0.2:
            self.last = now
            self.ctx.event("progress", done=done, total=total)


# ---------------------------------------------------------------------- the modules, loaded when first needed
def maker():
    return importlib.import_module("theme_maker")


def ai():
    return importlib.import_module("ai_engine")


def creator():
    return importlib.import_module("creator")


def theme_files():
    try:
        with open(os.path.join(maker().LIB, "theme_files.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def built_theme(slug):
    with open(os.path.join(maker().BUILD, slug, "theme.json"), encoding="utf-8") as f:
        return json.load(f)


_settings = None


def settings():
    global _settings
    if _settings is None:
        _settings = ai().default_settings()
    return _settings


# ====================================================================== starting
@call
def hello(ctx):
    """What the app needs to know once: the names, limits and choices the engine works with."""
    m, a = maker(), ai()
    return dict(protocol=PROTOCOL, library=m.LIB, seed_names=list(m.SEED_NAMES), default_seeds=dict(m.DEFAULT_SEEDS),
                picture_types=list(m.PICTURE_TYPES), video_types=list(m.VIDEO_TYPES), export_type=m.EXPORT_TYPE,
                effects=list(m.EFFECTS), size=list(m.SIZE), steps=[list(s) for s in m.STEPS],
                providers=[dict(id=p.id, name=p.name, key_page=p.key_page, needs_key=p.needs_key, choice=p.choice, hint=p.hint)
                           for p in a.PROVIDERS.values()],
                image_services=list(a.IMAGE_MODELS), default_ollama_model=a.DEFAULT_OLLAMA_MODEL,
                ollama_models=[list(x) for x in a.OLLAMA_MODELS], claude_models=[list(x) for x in a.CLAUDE_MODELS])


@call
def refresh_catalogue(ctx):
    """The catalogue of themes that Retro Mania and System Mania read (engine/catalogue.py in the library)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("catalogue", os.path.join(maker().LIB, "engine", "catalogue.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return str(mod.write())


# ====================================================================== downloads
@call
def download(ctx, slug, item):
    """One theme file (an entry of theme_files.json) into build\\<slug>\\."""
    import assets
    import release
    try:
        assets.install_item(release.load()["repo"], os.path.join(maker().BUILD, slug), item, Paced(ctx), ctx.cancel)
    except assets.Cancelled:
        raise Cancelled() from None
    return True


@call
def ffmpeg(ctx):
    """Is ffmpeg here, and if not, how much is there to download (0: it has to be installed by hand)."""
    items = creator().ffmpeg_items(None)
    return dict(path=maker().find_ffmpeg(), download=sum(i["size"] for i in items))


@call
def get_ffmpeg(ctx):
    import assets
    try:
        return creator().ensure_ffmpeg(Paced(ctx), cancelled=ctx.cancel)
    except assets.Cancelled:
        raise Cancelled() from None


# ====================================================================== the theme creator
@call
def expand(ctx, seeds):
    m = maker()
    clean = m.clean_seeds({k: (seeds or {}).get(k) for k in m.SEED_NAMES})
    p = m.expand(clean)
    colours = {k: list(v[:3]) for k, v in p.items() if isinstance(v, (tuple, list)) and len(v) >= 3
               and all(isinstance(x, (int, float)) for x in v[:3])}
    colours["TINT_EDGE"] = p["TINT_EDGE"]
    return dict(seeds=clean, corrected=dict(p.seeds), palette=colours, notes=list(p.notes))


@call
def check_name(ctx, name, mine=None):
    """The name tidied up, and its slug. A name already taken is refused, unless it is `mine`: the slug of the
    theme this same window has already written."""
    m = maker()
    name = m.clean_name(name)
    slug = m.slug_for(name)
    m._check_free(name, slug, slug == mine)
    return dict(name=name, slug=slug)


@call
def seeds_from_picture(ctx, path):
    return maker().seeds_from_picture(path)


@call
def seeds_from_ai(ctx, request, previous=None):
    try:
        return maker().seeds_from_ai(request, None, previous, settings())
    except Exception as e:  # noqa: BLE001
        raise maker().ThemeError(creator().ai_problem(ai(), e)) from e


@call
def load_theme(ctx, slug):
    """A user theme's definition, and where its picture or video is."""
    m = maker()
    t = m.load_theme(slug)
    src = os.path.join(m.THEMES, slug, *str((t.get("backdrop") or {}).get("file", "")).split("/"))
    t["source"] = src if os.path.isfile(src) else ""
    t["seeds"] = m.clean_seeds(t.get("seeds") or {})
    b = t.setdefault("backdrop", {})
    b["effects"] = [str(e).partition(":")[0] for e in b.get("effects") or []]
    return t


@call
def make_theme(ctx, name, seeds, backdrop, description="", tags=None, replace=False):
    """Writes the theme and builds it. Events: created {slug}, progress {done, total, text}, log {line}."""
    m = maker()
    slug = m.create_theme(name, seeds, backdrop, description, tags=tags, replace=replace)
    ctx.event("created", slug=slug)
    try:
        r = m.build_theme(slug, lambda done, total, text: ctx.event("progress", done=done, total=total, text=text),
                          lambda line: ctx.event("log", line=line), cancel=ctx.cancel)
    except m.BuildError as e:
        label = dict(m.STEPS).get(e.step, e.step)
        ctx.event("log", line="")
        ctx.event("log", line=f"The '{e.step}' step failed.")
        raise m.ThemeError(f"The build stopped at \u201c{label}\u201d. The details are in the log below. "
                           "Press Back to change something, or Build again.") from None
    return dict(slug=slug, missing=r["missing"], contrast_ok=r["contrast_ok"])


@call
def delete_theme(ctx, slug):
    maker().delete_theme(slug)


@call
def export_theme(ctx, slug, file):
    return maker().export_theme(slug, file)


@call
def import_theme(ctx, file, replace=False):
    return maker().import_theme(file, replace)


@call
def picture_size(ctx, path):
    from PIL import Image
    with Image.open(path) as im:
        return list(im.size)


@call
def small_picture(ctx, path, size, out):
    """The picture filling `size`, saved as `out`: for the mock desktop."""
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        ImageOps.fit(im.convert("RGB"), tuple(size), Image.BILINEAR).save(out)
    return out


def _motion():
    m = maker()
    if m.ENGINE not in sys.path:
        sys.path.insert(0, m.ENGINE)
    return importlib.import_module("motion")


def _jpeg(im):
    out = io.BytesIO()
    im.convert("RGB").save(out, "JPEG", quality=88)
    return base64.b64encode(out.getvalue()).decode("ascii")


@call
def video_still(ctx, path, out):
    """A frame of the video, a quarter of the way in, saved as `out`; None when it cannot be read."""
    from PIL import Image
    m = maker()
    info = m.probe_video(path)
    if not info:
        return None
    w, h = PREVIEW
    res = subprocess.run([m.find_ffmpeg(), "-v", "error", "-ss", f"{info['seconds'] * 0.25:.2f}", "-i", path, "-frames:v", "1",
                          "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}", "-f", "image2pipe",
                          "-vcodec", "png", "-"], capture_output=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    Image.open(io.BytesIO(res.stdout)).convert("RGB").save(out)
    return dict(width=info["width"], height=info["height"], seconds=info["seconds"])


@call
def backdrop_still(ctx, path, out, effects=(), seconds=20, strength=0.5):
    """The backdrop at preview size: the picture as it is, or one moment of it with the motion."""
    from PIL import Image, ImageOps
    if effects:
        mo = _motion().Motion(path, list(effects), seconds, PREVIEW_FPS, PREVIEW, strength)
        im = mo.frame(mo.N // 3)
    else:
        with Image.open(path) as im:
            im = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), PREVIEW, Image.LANCZOS)
    im.save(out)
    return out


@call
def play_motion(ctx, path, effects, seconds=20, strength=0.5):
    """Sends the loop's frames (event frame {jpeg}), at the preview's speed, until it is cancelled."""
    mo = _motion().Motion(path, list(effects), seconds, PREVIEW_FPS, PREVIEW, strength)
    i, due = 0, time.monotonic()
    while not ctx.cancel.is_set():
        ctx.event("frame", jpeg=_jpeg(mo.frame(i % mo.N)))
        i += 1
        due = max(due + 1 / PREVIEW_FPS, time.monotonic())           # a slow PC drops behind rather than piling up
        ctx.cancel.wait(max(0.0, due - time.monotonic()))
    raise Cancelled()


@call
def wallpaper_prompt(ctx, description, seeds, name=""):
    return creator().wallpaper_prompt(description, seeds, name)


@call
def paint(ctx, prompt, name="", folder=None):
    """A picture painted by the chosen engine, kept in the "painted" folder."""
    m, a, c = maker(), ai(), creator()
    try:
        stem = m.slug_for(name)
    except m.ThemeError:
        stem = "wallpaper"
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(folder or c.painted_folder(), f"{stem}-{stamp}.png")
    try:
        data = a.make_image(prompt, m.SIZE[0], m.SIZE[1], settings=settings())
        path, (w, h), enlarged = c.keep_painted(data, dest, m.SIZE)
    except Exception as e:  # noqa: BLE001
        raise m.ThemeError(c.ai_problem(a, e)) from e
    return dict(path=path, width=w, height=h, enlarged=enlarged)


# ====================================================================== previews of built themes
@call
def preview(ctx, slug, sizes, out):
    import previews
    r = previews.pieces(built_theme(slug), maker().LIB, theme_files(), sizes, out)
    r["ffmpeg"] = bool(maker().find_ffmpeg())
    return r


@call
def preview_frames(ctx, video, size, folder=None):
    import previews
    out = previews.cache_folder(video, size, folder)
    try:
        return previews.extract_frames(maker().find_ffmpeg(), video, out, tuple(size), cancel=ctx.cancel)
    except OSError:
        ctx.check()
        raise


# ====================================================================== the AI
@call
def ai_state(ctx):
    """Who will answer the theme creator, whether it can be asked, and whether it can paint."""
    a, c, s = ai(), creator(), settings()
    ready, name, why = c.engine_state(a, s)
    out = dict(engine=s.engine, ready=ready, name=name, why=why, can_paint=False)
    with contextlib.suppress(Exception):
        out["can_paint"] = bool(a.supports_images(settings=s))
    if out["can_paint"]:
        cfg = s.config()
        out.update(painter=cfg.provider.name, image_model=cfg.image_model,
                   image_size=a.picture_request_size(cfg.service, *maker().SIZE))
    return out


@call
def ollama_running(ctx):
    address = None
    with contextlib.suppress(Exception):
        address = settings().get_address("ollama") or None
    return bool(ai().ollama_running(address))


@call
def ai_settings(ctx):
    """Everything the AI settings window shows. The keys go to the app over this private pipe, never to a file."""
    a, s = ai(), settings()
    services = {}
    for service in a.PROVIDERS:
        services[service] = dict(key=s.get_key(service) or "", model=s.get_model(service), address=s.get_address(service),
                                 image_model=s.get_image_model(service) if service in a.IMAGE_MODELS else "")
    return dict(engine=s.engine, image_quality=s.image_quality, services=services)


@call
def save_ai_settings(ctx, services, engine=None, image_quality=None):
    """services: {service: {name: value}} holding only what changed."""
    s = settings()
    setters = dict(key=s.set_key, model=s.set_model, address=s.set_address, image_model=s.set_image_model)
    for service, values in services.items():
        for name, value in values.items():
            setters[name](service, value)
    if image_quality is not None:
        s.image_quality = image_quality
    if engine is not None:
        s.engine = engine


@call
def ai_usage(ctx):
    return settings().describe_usage()


def _config(service, fields, image_quality=""):
    return ai().EngineConfig(service=service, key=fields.get("key") or None, model=fields.get("model") or "",
                             address=fields.get("address") or "", image_model=fields.get("image_model") or "",
                             image_quality=image_quality)


@call
def ai_models(ctx, service, fields):
    return list(ai().list_models(config=_config(service, fields), settings=settings()))


@call
def ai_check(ctx, service, fields):
    return str(ai().check_login(config=_config(service, fields), settings=settings()))


# ====================================================================== device lighting (SteelSeries, Logitech)
RGB_BACKENDS = (("SteelSeries", "rgb_gamesense"), ("Logitech", "rgb_logitech"))


class Lights:
    """The lighting modules, asked one thing at a time and in order, from one thread."""

    def __init__(self):
        self.modules, self.keepers, self.states = {}, {}, {}
        self.state = "stopped"                           # the whole: "on", "stopped" or "error"
        self.jobs = queue.Queue()
        self.worker = None
        self.used = False
        for name, module in RGB_BACKENDS:
            try:
                self.modules[name] = importlib.import_module(module)
            except Exception:  # noqa: BLE001
                traceback.print_exc()

    @staticmethod
    def _ask(module, question):
        try:
            return bool(getattr(module, question)())
        except Exception:  # noqa: BLE001
            return False

    def there(self, module):
        """Is this make to be lit: its program is installed (it may be closed: the Keeper waits) or answering."""
        return self._ask(module, "installed") or self._ask(module, "available")

    def do(self, fn):
        """Runs fn() after whatever is already waiting, and waits for it."""
        done, problem = threading.Event(), []

        def job():
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                problem.append(e)
                self.state = "error"
                traceback.print_exc()
            finally:
                done.set()
        self.jobs.put(job)
        if self.worker is None:
            self.worker = threading.Thread(target=self._work, name="lights", daemon=True)
            self.worker.start()
        done.wait()

    def _work(self):
        while True:
            self.jobs.get()()

    def apply(self, slug):
        self.used = True

        def job():
            self.state = "on"
            for name, module in self.modules.items():    # each make by itself: one failing does not stop the next
                if not self.there(module):
                    self.states[name] = "absent"
                    continue
                self.states[name] = "starting"
                try:
                    self.keepers[name] = module.apply(slug)
                except ValueError as e:                  # the theme's colours could not be read
                    self.state = "error"
                    print(f"lighting ({name}): {e!r}", flush=True)
                except Exception as e:  # noqa: BLE001
                    self.states[name] = "error"
                    print(f"lighting ({name}): {e!r}", flush=True)
        self.do(job)

    def stop(self, remove=False):
        def job():
            self.state = "stopped"
            for name, module in self.modules.items():
                self.keepers.pop(name, None)
                self.states[name] = "stopped"
                try:
                    module.stop()
                    if remove and hasattr(module, "remove"):     # SteelSeries: leave GG's list of apps as well
                        module.remove()
                except Exception as e:  # noqa: BLE001
                    print(f"lighting ({name}): {e!r}", flush=True)
        self.do(job)

    def report(self):
        makes = {}
        for name in self.modules:
            state = self.states.get(name)
            if state == "starting":                      # apply() was called: the Keeper knows the rest
                state = getattr(self.keepers.get(name), "state", None) or state
            makes[name] = state
        return dict(state=self.state, makes=makes)


_lights = None
_lights_lock = threading.Lock()


def lights():
    global _lights
    with _lights_lock:
        if _lights is None:
            _lights = Lights()
        return _lights


@call
def lights_there(ctx):
    """Is any lighting this app can match on this PC?"""
    li = lights()
    return any(li._ask(m, "available") for m in li.modules.values())


@call
def lights_apply(ctx, slug):
    lights().apply(slug)
    return lights().report()


@call
def lights_stop(ctx, remove=False):
    if remove or (_lights and _lights.used):
        lights().stop(remove)
    return lights().report()


@call
def lights_state(ctx):
    return lights().report()


# ====================================================================== the conversation
class Host:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.lock = threading.Lock()
        self.running = {}

    def send(self, message):
        data = json.dumps(message, ensure_ascii=False, default=str).encode("utf-8") + b"\n"
        with self.lock:
            try:
                self.writer.write(data)
                self.writer.flush()
            except (OSError, ValueError):                # the app has gone: reading ends too, and with it the engine
                pass

    def answer(self, ctx, name, args):
        try:
            if name not in CALLS:
                raise LookupError(f"the engine has no call named {name}")
            reply = {"id": ctx.number, "result": CALLS[name](ctx, **args)}
        except Exception as e:  # noqa: BLE001
            reply = {"id": ctx.number, "error": self.problem(e)}
        finally:
            self.running.pop(ctx.number, None)
        self.send(reply)

    @staticmethod
    def problem(e):
        if isinstance(e, Cancelled):
            return dict(kind="cancelled", message="Stopped.")
        tm, ae = sys.modules.get("theme_maker"), sys.modules.get("ai_engine")
        if tm and isinstance(e, tm.ThemeError):
            return dict(kind="theme", message=str(e))
        if ae and isinstance(e, ae.AiError):
            return dict(kind="ai", message=e.message)
        traceback.print_exception(e)
        return dict(kind="other", message=str(e) or type(e).__name__)

    def run(self):
        for line in self.reader:
            try:
                message = json.loads(line)
            except ValueError:
                print(f"engine: not a message: {line[:200]!r}", flush=True)
                continue
            if "cancel" in message:
                ctx = self.running.get(message["cancel"])
                if ctx:
                    ctx.cancel.set()
                continue
            ctx = Context(self, message.get("id"))
            self.running[ctx.number] = ctx
            threading.Thread(target=self.answer, args=(ctx, message.get("call"), message.get("args") or {}), daemon=True).start()
        for ctx in list(self.running.values()):          # the app has gone: stop builds and downloads
            ctx.cancel.set()
        until = time.monotonic() + 5
        while self.running and time.monotonic() < until:
            time.sleep(0.05)
        if _lights and _lights.used and _lights.state != "stopped":
            ending = threading.Thread(target=_lights.stop, daemon=True)
            ending.start()
            ending.join(8)


def serve():
    # The talk gets handles of its own, and standard input becomes empty. On Windows, a library that is loaded while the
    # app's pipe is being read (numpy) looks at standard input as it starts, and would wait there for the next request.
    reader, writer = os.fdopen(os.dup(sys.stdin.fileno()), "rb"), os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    empty = os.open(os.devnull, os.O_RDONLY)
    os.dup2(empty, sys.stdin.fileno())
    os.close(empty)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())    # a stray print, here or in a child, is never part of the talk
    sys.stdout = sys.stderr
    with contextlib.suppress(Exception):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    Host(reader, writer).run()


def main(argv):
    if argv[:1] == ["--serve"]:
        serve()
        return 0
    print("Theme Mania's engine. It is run by Theme Mania (--serve) and by its scripts (--run-script, -c).")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
