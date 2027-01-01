"""The Python side of Theme Mania, with no window of its own: the AI, the device lighting, downloads, and running scripts.

The app and the theme engine are C# (app/ThemeMania, app/ThemeMania.Builder). The app carries this program as python\\ThemeManiaEngine.exe, so the PC needs no
Python, and uses it in two ways:

    ThemeManiaEngine.exe --run-script <script.py> [args...]     the Python for the sound scripts and Setup-Theme.ps1
    ThemeManiaEngine.exe -c <code> [args...]                    (THEME_PYTHON names this exe)
    ThemeManiaEngine.exe --serve                                the helper the app talks to while it is open

--serve reads one JSON object a line from standard input and writes one a line to standard output:

    app     {"id": 7, "call": "ai_check", "args": {...}}
    engine  {"id": 7, "event": "progress", "data": {...}}       any number of these while the call runs
            {"id": 7, "result": ...}                            or {"id": 7, "error": {"kind", "message"}}
    app     {"cancel": 7}                                       asks a call that can be stopped to stop

Each call runs on a thread of its own, so a slow answer never holds up another. An error's kind says whether its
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

import contextlib                                                # noqa: E402
import importlib                                                 # noqa: E402
import json                                                      # noqa: E402
import queue                                                     # noqa: E402
import threading                                                 # noqa: E402
import time                                                      # noqa: E402
import traceback                                                 # noqa: E402

if not getattr(sys, "frozen", False):                            # "python -I" leaves the script's folder off the path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PROTOCOL = 1
PICTURE = (2560, 1440)               # what the AI is asked to paint: the size of a backdrop

CALLS = {}


def call(fn):
    CALLS[fn.__name__] = fn
    return fn


class Cancelled(Exception):
    pass


class Problem(Exception):
    """Something the user can put right, said in plain English."""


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
def ai():
    return importlib.import_module("ai_engine")


_settings = None


def settings():
    global _settings
    if _settings is None:
        _settings = ai().default_settings()
    return _settings


# ====================================================================== starting
@call
def hello(ctx):
    """What the app needs to know once: the AI services, and the models they have."""
    a = ai()
    return dict(protocol=PROTOCOL,
                providers=[dict(id=p.id, name=p.name, key_page=p.key_page, needs_key=p.needs_key, choice=p.choice, hint=p.hint)
                           for p in a.PROVIDERS.values()],
                image_services=list(a.IMAGE_MODELS), default_ollama_model=a.DEFAULT_OLLAMA_MODEL,
                ollama_models=[list(x) for x in a.OLLAMA_MODELS], claude_models=[list(x) for x in a.CLAUDE_MODELS])


# ====================================================================== downloads
@call
def fetch(ctx, folder, item):
    """Installs one item of theme_files.json into a folder."""
    import assets
    import release
    try:
        assets.install_item(release.load()["repo"], folder, item, Paced(ctx), ctx.cancel)
    except assets.Cancelled:
        raise Cancelled() from None


# ====================================================================== the AI
SETTINGS_PLACE = "Settings > AI Engine"


def engine_state(ai, settings):
    """(ready, name, why not): whether the chosen AI engine has what it needs to be asked."""
    try:
        cfg = settings.config()
        p = cfg.provider
    except Exception:  # noqa: BLE001
        return False, "the AI", "No AI engine has been chosen yet."
    name = "the service you set up" if p.id == "custom" else p.name
    if p.id == "custom" and not cfg.address:
        return False, name, "The other service has no address yet."
    if p.needs_key and not cfg.key:
        return False, name, f"{p.name} has no API key yet."
    if p.id not in ("ollama", "claude") and not cfg.model:
        return False, name, f"No model has been chosen for {name} yet."
    return True, name, ""


def ai_problem(ai, e):
    """an AiError (or anything else) as words for the user, with what to do next by its kind"""
    if isinstance(e, ai.AiError):
        text, low = e.message, e.message.lower()
        if e.kind == ai.BUSY and "minute" not in low and "wait" not in low:
            text += " Wait a minute, then ask again."
        elif e.kind == ai.THIS_REQUEST and "try" not in low:
            text += " Try again, or word it another way."
        elif e.kind == ai.SETUP and "settings" not in low:
            text += f" Put it right in {SETTINGS_PLACE}."
        return text
    return f"Something went wrong: {e}"


@call
def ask_json(ctx, system, user, schema, temperature=0):
    """The AI's answer to the theme creator, in the form of `schema`."""
    try:
        return ai().ask_json(system, user, schema, temperature=temperature, settings=settings())
    except Exception as e:  # noqa: BLE001
        raise Problem(ai_problem(ai(), e)) from e


@call
def make_image(ctx, prompt, width, height, out):
    """A picture painted by the chosen AI, written to `out` as the service sent it."""
    try:
        data = ai().make_image(prompt, width, height, settings=settings())
    except Exception as e:  # noqa: BLE001
        raise Problem(ai_problem(ai(), e)) from e
    with open(out, "wb") as f:
        f.write(data)


@call
def ai_state(ctx):
    """Who will answer the theme creator, whether it can be asked, and whether it can paint."""
    a, s = ai(), settings()
    ready, name, why = engine_state(a, s)
    out = dict(engine=s.engine, ready=ready, name=name, why=why, can_paint=False)
    with contextlib.suppress(Exception):
        out["can_paint"] = bool(a.supports_images(settings=s))
    if out["can_paint"]:
        cfg = s.config()
        out.update(painter=cfg.provider.name, image_model=cfg.image_model,
                   image_size=a.picture_request_size(cfg.service, *PICTURE))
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

    def apply(self, colours):
        self.used = True

        def job():
            self.state = "on"
            for name, module in self.modules.items():    # each make by itself: one failing does not stop the next
                if not self.there(module):
                    self.states[name] = "absent"
                    continue
                self.states[name] = "starting"
                try:
                    self.keepers[name] = module.apply(colours)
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
def light(ctx, colours):
    """colours: primary, secondary and surface, each "#RRGGBB"."""
    lights().apply(colours)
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
        ae = sys.modules.get("ai_engine")
        if isinstance(e, Problem):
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
        for ctx in list(self.running.values()):          # the app has gone: stop downloads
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
