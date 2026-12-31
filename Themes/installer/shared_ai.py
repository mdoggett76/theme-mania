"""The AI settings and the Ollama that the Mania programs share (docs/suite-contract.md in mania-common).

SharedAi is `%LOCALAPPDATA%\\Mania\\ai.json` (MANIA_SHARED names another folder, for tests): the engine, and each
service's key, model and address. ai_engine.Settings reads and writes it; nothing else should. The C# programs do the
same through Mania.Common.Ai's AiSettings, so a change here needs the same change there.

Only the standard library is used. Keys arrive and leave encrypted: this file never sees one in the clear.
"""
import atexit
import contextlib
import datetime
import json
import os
import subprocess
import threading
import time

FORMAT = 1
PROGRAM = "theme-mania"


def shared_dir():
    named = os.environ.get("MANIA_SHARED")
    if named:
        return named
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(local, "Mania")


def _patiently(work):
    """tries again a few times when Windows refuses because another program has the file at that moment"""
    for left in range(5, -1, -1):
        try:
            return work()
        except FileNotFoundError:
            raise
        except OSError:
            if not left:
                raise
            time.sleep(0.02)


@contextlib.contextmanager
def _locked(path, wait=5.0):
    """The suite's lock: a file made beside the one being changed. One older than 30 seconds was abandoned."""
    held, until = path + ".lock", time.monotonic() + wait
    while True:
        try:
            os.close(os.open(held, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except (FileExistsError, PermissionError):        # PermissionError: Windows, while another program deletes it
            with contextlib.suppress(OSError):
                if time.time() - os.path.getmtime(held) > 30:
                    os.remove(held)
            if time.monotonic() >= until:
                raise TimeoutError(f"{path} is in use by another Mania program") from None
            time.sleep(0.05)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            os.remove(held)


def _child(parent, name):
    if not isinstance(parent.get(name), dict):
        parent[name] = {}
    return parent[name]


def _text(parent, name):
    value = parent.get(name) if isinstance(parent, dict) else None
    return value.strip() if isinstance(value, str) else ""


class SharedAi:
    def __init__(self, folder=None):
        self.folder = os.fspath(folder or shared_dir())
        self.path = os.path.join(self.folder, "ai.json")

    # -------------------------------------------------- the file
    def _load(self):
        """what the file holds; None when it is missing, damaged or from a newer suite"""
        def read():
            with open(self.path, encoding="utf-8-sig") as f:
                return json.load(f)
        try:
            data = _patiently(read)
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and self._known(data) else None

    @staticmethod
    def _known(data):
        found = data.get("format", FORMAT)
        return not isinstance(found, int) or found <= FORMAT

    def _change(self, change):
        """Changes the file and says whether it was saved. A damaged or newer file is left as it is."""
        try:
            os.makedirs(self.folder, exist_ok=True)
            with _locked(self.path):
                data = {}
                if os.path.exists(self.path):
                    data = self._load()
                    if data is None:
                        return False
                data["format"] = FORMAT
                change(data)
                new = f"{self.path}.{os.getpid()}.new"
                with open(new, "w", encoding="utf-8", newline="\n") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                    f.write("\n")
                _patiently(lambda: os.replace(new, self.path))
                return True
        except OSError:
            return False

    # -------------------------------------------------- bringing in the program's own settings
    @property
    def ready(self):
        """True once Theme Mania's own settings were brought in; until then, and when the file can't be used, it goes by its own"""
        return bool(_text((self._load() or {}).get("imported"), PROGRAM))

    def bring_in(self, engine, services, image_quality=""):
        """Fills in, once, what is missing from what Theme Mania had: services is {id: {name: value}}, keys encrypted."""
        def change(data):
            imported = _child(data, "imported")
            if _text(imported, PROGRAM):
                return
            if engine:
                shared = _text(data, "engine")
                if not shared:
                    data["engine"] = engine
                elif shared != engine:
                    _child(data, "engines")[PROGRAM] = engine
            for service, values in services.items():
                values = {name: value for name, value in values.items() if value}
                if values:
                    entry = _child(_child(data, "services"), service)
                    for name, value in values.items():
                        if not _text(entry, name):
                            entry[name] = value
            if image_quality and not _text(data, "imageQuality"):
                data["imageQuality"] = image_quality
            imported[PROGRAM] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return self.ready or self._change(change)

    # -------------------------------------------------- the engine and each service's details
    @property
    def engine(self):
        """the engine Theme Mania uses: the suite's, unless it kept its own when its settings were brought in; "" for none"""
        data = self._load() or {}
        return _text(data.get("engines"), PROGRAM) or _text(data, "engine")

    def set_engine(self, engine):
        """Chooses the engine for the suite. Saving the one already in use changes nothing."""
        def change(data):
            data["engine"] = engine
            own = data.get("engines")
            if isinstance(own, dict):
                own.pop(PROGRAM, None)
                if not own:
                    del data["engines"]
        return self.engine == engine or self._change(change)

    def get(self, service, name):
        services = (self._load() or {}).get("services")
        return _text(services.get(service) if isinstance(services, dict) else None, name)

    def set(self, service, name, value):
        def change(data):
            services = _child(data, "services")
            entry = _child(services, service)
            if value:
                entry[name] = value
            else:
                entry.pop(name, None)
            if not entry:
                del services[service]
        return self._change(change)

    @property
    def image_quality(self):
        return _text(self._load(), "imageQuality")

    def set_image_quality(self, quality):
        def change(data):
            if quality:
                data["imageQuality"] = quality
            else:
                data.pop("imageQuality", None)
        return self._change(change)

    # -------------------------------------------------- Ollama
    @property
    def ollama(self):
        """the shared Ollama's program, or None when no Mania program has installed one"""
        for folder in (_text((self._load() or {}).get("ollama"), "folder"), os.path.join(self.folder, "ollama")):
            exe = os.path.join(folder, "ollama.exe") if folder else ""
            if exe and os.path.isfile(exe):
                return exe
        return None


_started = None
_start_lock = threading.Lock()


def start_ollama(exe, running, wait=20.0):
    """Starts the shared Ollama and waits until running() says it answers. False when it didn't come up."""
    global _started
    with _start_lock:
        if running():
            return True
        if _started is None or _started.poll() is not None:
            folder = os.path.dirname(exe)
            models = os.path.join(folder, "models")
            try:
                os.makedirs(models, exist_ok=True)
                _started = subprocess.Popen(
                    [exe, "serve"], cwd=folder, env={**os.environ, "OLLAMA_MODELS": models}, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                return False
        until = time.monotonic() + wait
        while time.monotonic() < until:
            if running():
                return True
            if _started.poll() is not None:
                return False
            time.sleep(0.25)
        return False


@atexit.register
def stop_ollama():
    """Stops the Ollama Theme Mania started, with the models it is running, and only that one."""
    global _started
    process, _started = _started, None
    if process is None or process.poll() is not None:
        return
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            process.terminate()
        process.wait(5)
