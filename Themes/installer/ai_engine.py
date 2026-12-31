"""Theme Mania's AI engine: one place that talks to whichever AI the user chose.

The theme creator uses it for two jobs:

* a text AI proposes a colour palette from a description (`ask_json`), and
* a picture model paints a wallpaper (`make_image`), which is offered only
  when the chosen engine is OpenAI or Google Gemini (`supports_images`).

It is modelled on the AI engine in the sister app Retro Mania
(RetroMania.Core/Ai): the same services, the same way of asking for JSON, and
the same plain-English messages when something goes wrong.

Only the Python standard library is used, so the module freezes with
PyInstaller without extra packages.  Every function may be called from a
worker thread; the settings file is guarded by a lock and written in one step.

API keys are encrypted with Windows DPAPI for the current Windows account and
are never printed, logged or put into an error message.
"""

from __future__ import annotations

import base64
import copy
import ctypes
import datetime
import http.client
import ipaddress
import json
import math
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from shared_ai import SharedAi, _locked, _patiently, start_ollama

__all__ = [
    "AiError", "SETUP", "BUSY", "THIS_REQUEST",
    "Provider", "PROVIDERS", "IMAGE_MODELS", "CLAUDE_MODELS", "OLLAMA_MODELS",
    "DEFAULT_CLAUDE_MODEL", "DEFAULT_OLLAMA_MODEL", "DEFAULT_IMAGE_QUALITY",
    "EngineConfig", "Settings", "default_settings",
    "protect", "unprotect", "endpoint",
    "ask_json", "list_models", "ollama_running", "check_login",
    "supports_images", "make_image", "picture_request_size", "image_kind",
]


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

#: Something to put right in Settings or with the service (key, model, credit,
#: address).  Asking again will not help.
SETUP = "setup"
#: Too many requests for now.  Asking again after a wait should work.
BUSY = "busy"
#: The service would not or could not do this one request (it refused the
#: content, took too long, or had a fault).  The next request may be fine.
THIS_REQUEST = "this_request"


class AiError(Exception):
    """Why the AI could not answer, in words that can be shown to the user.

    `kind` is one of `SETUP`, `BUSY` or `THIS_REQUEST` and says how far the
    failure reaches, so the caller can tell the user to open Settings, to wait
    a minute, or simply to try again.
    """

    def __init__(self, message: str, kind: str = SETUP):
        super().__init__(message)
        self.message = message
        self.kind = kind


# ---------------------------------------------------------------------------
# The services
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Provider:
    """One AI service the user can choose.

    id        what the settings file stores
    name      what the user sees
    base_url  where its API lives, up to but not including "/chat/completions"
              (empty for `custom`, whose address the user types)
    key_page  the web page where the user makes an API key, or None
    needs_key True when the service cannot be used without a key
    choice    the wording for the service in the list of engines
    hint      a line of help for the service's card in Settings
    """

    id: str
    name: str
    base_url: str
    key_page: str | None
    needs_key: bool
    choice: str
    hint: str


#: The same services, ids, addresses and key pages as Retro Mania.
PROVIDERS: dict[str, Provider] = {p.id: p for p in (
    Provider("ollama", "Ollama", "http://localhost:11434", None, False,
             "Ollama on this PC: free, private and works offline",
             "The model runs on your PC, so nothing you type leaves it. A model of about 5 GB "
             "needs around 8 GB of memory."),
    Provider("claude", "Claude", "https://api.anthropic.com/v1", "https://platform.claude.com/settings/keys", True,
             "Claude, with your own API key: better with tricky requests",
             "Claude for apps uses a Claude Console account, which is separate from a claude.ai chat "
             "account. Make a key in the Claude Console; use is billed to that account."),
    Provider("openai", "OpenAI", "https://api.openai.com/v1", "https://platform.openai.com/api-keys", True,
             "OpenAI, with your own API key",
             "Uses an OpenAI API account, which is separate from a ChatGPT subscription and is billed "
             "by use. Make a key, paste it here, then press Find models and pick one."),
    Provider("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
             "https://aistudio.google.com/apikey", True,
             "Google Gemini, with your own API key",
             "Uses a Gemini API key from Google AI Studio. Make a key, paste it here, then press "
             "Find models and pick one."),
    Provider("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "https://openrouter.ai/keys", True,
             "OpenRouter, with your own API key: one account for models from many makers",
             "One OpenRouter account and key reaches models from many makers, some of them free. "
             "Make a key, paste it here, then press Find models and pick one."),
    Provider("custom", "the other service", "", None, False,
             "Another service or program: Mistral, Groq, DeepSeek, xAI, LM Studio and others",
             "For any service or program with an OpenAI-compatible API: Mistral, Groq, DeepSeek, xAI, "
             "or a program on this PC such as LM Studio (http://localhost:1234/v1). Type its address, "
             "which usually ends in /v1, and its key if it needs one, then press Find models."),
)}

DEFAULT_ENGINE = "ollama"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"
DEFAULT_CLAUDE_MODEL = "claude-opus-5-6"

#: The services that can make pictures, and the picture model each is asked for
#: unless the user names another (the same defaults as Retro Mania's ImageModels).
IMAGE_MODELS: dict[str, str] = {
    "openai": "gpt-image-2.6-flare",
    "gemini": "gemini-2.5-flash-image",
}

#: OpenAI's picture quality when the user has not chosen one.  The docs allow
#: low, medium, high and auto, plus xhigh and max on the GPT Image 2.5/2.6
#: Sunburst and Flare models.  Gemini has no quality setting and ignores this.
DEFAULT_IMAGE_QUALITY = "high"

#: Claude's current models, best first, each with a line on its pros and cons.
CLAUDE_MODELS: list[tuple[str, str]] = [
    ("claude-opus-5-6", "Recommended. The newest and most capable Opus, best with tricky or vague requests. "
                        "The dearest, though a palette still costs well under a penny."),
    ("claude-sonnet-5-6", "The newest Sonnet. Quicker, and about half the cost of Opus. Very good for "
                          "palettes; only the trickiest requests show a difference."),
    ("claude-opus-5-5", "The Opus before 5.6, at the same price. Kept for anyone who prefers how it answers."),
    ("claude-sonnet-5-5", "The Sonnet before 5.6. Kept for anyone who prefers how it answers."),
    ("claude-haiku-5-5", "The fastest and by far the cheapest. Fine for simple requests, weaker when a "
                         "request is tricky or vague."),
]

#: Models that run on this PC in Ollama, the recommended one first.
OLLAMA_MODELS: list[tuple[str, str]] = [
    ("qwen3:8b", "Recommended. A 5.2 GB download. Follows the rules for a palette well. Wants about 8 GB "
                 "of memory and is much quicker with a graphics card."),
    ("llama3.2:3b", "A 2.0 GB download, the smallest here. Fastest, and runs on almost any PC, but the "
                    "most likely to misread a request."),
    ("qwen3:4b", "A 2.5 GB download. Quick and light, good for PCs with 8 GB of memory. Fine with simple "
                 "requests, makes more mistakes with tricky ones."),
    ("phi4-mini", "A 2.5 GB download. Microsoft's small model: light and quick, but weaker with long requests."),
    ("gemma3:4b", "A 3.4 GB download. Google's small model: quick, writes good names, a little looser "
                  "with the rules."),
    ("gemma3:12b", "An 8.2 GB download. Google's mid-size model: better answers, but slow without a "
                   "graphics card with 10 GB or more."),
    ("qwen3:14b", "A 9.3 GB download. The most careful here with tricky requests. Slow without a "
                  "graphics card with 12 GB or more."),
]

#: Claude's Messages API.  Kept as a name of its own so tests can point it at a
#: fake server.
CLAUDE_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
CLAUDE_API_VERSION = "2023-06-01"

#: Seconds to wait for an answer or a picture.  This is the longest the
#: connection may stay silent, which for these one-reply calls is in practice
#: the whole wait.
TIMEOUT = 180
#: Seconds to wait for a list of models, and for Ollama to say it is running.
LIST_TIMEOUT = 20
OLLAMA_TIMEOUT = 4

_USER_AGENT = "ThemeMania/2.0"
_SETTINGS_PLACE = "Settings > AI Engine"

# Models that make pictures, sound or search indexes cannot write a palette, so
# they are hidden from the list of models (the same words as Retro Mania).
_NOT_CHAT = ("embedding", "embed-", "whisper", "tts", "dall-e", "image", "imagen", "moderation",
             "audio", "realtime", "transcribe", "veo", "sora", "rerank", "aqa")


# ---------------------------------------------------------------------------
# Secrets: Windows DPAPI, for the current Windows account only
# ---------------------------------------------------------------------------

_PREFIX = "dpapi:"
_ENTROPY = b"ThemeMania secrets v1"          # Theme Mania's own settings file
_SHARED_ENTROPY = b"Mania secrets v1"         # the file every Mania program reads
_CRYPTPROTECT_UI_FORBIDDEN = 0x1


class _Blob(ctypes.Structure):
    """Windows' DATA_BLOB: a length and a pointer to that many bytes."""

    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> tuple[_Blob, ctypes.Array]:
    """A DATA_BLOB for some bytes.  The buffer is returned too, to keep it alive."""
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _dpapi(data: bytes, encrypt: bool, entropy_text: bytes = _ENTROPY) -> bytes:
    """Encrypts or decrypts bytes with DPAPI.  Raises OSError when Windows refuses."""
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    call = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    call.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob), ctypes.c_void_p,
                     ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_Blob)]
    call.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    source, _keep1 = _blob(data)
    entropy, _keep2 = _blob(entropy_text)
    result = _Blob()
    if not call(ctypes.byref(source), None, ctypes.byref(entropy), None, None,
                _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result)):
        raise OSError(ctypes.get_last_error(), "DPAPI refused the data")
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(result.pbData, ctypes.c_void_p))


def protect(plain: str | None, entropy: bytes = _ENTROPY) -> str | None:
    """Encrypts a secret for the current Windows account: "dpapi:" then base64.

    The result can only be read back on this PC by this Windows account.
    Nothing (None or "") gives None.  Away from Windows, where DPAPI does not
    exist, the text is returned as it is, as Retro Mania does.
    """
    if not plain:
        return None
    if sys.platform != "win32":
        return plain
    return _PREFIX + base64.b64encode(_dpapi(plain.encode("utf-8"), True, entropy)).decode("ascii")


def unprotect(stored: str | None, entropy: bytes = _ENTROPY) -> str | None:
    """Reads a secret back.  None when it cannot be decrypted.

    That happens when the settings file was made on another account or PC; the
    user then types the key again.
    """
    if not stored:
        return None
    if not stored.startswith(_PREFIX) or sys.platform != "win32":
        return stored
    try:
        return _dpapi(base64.b64decode(stored[len(_PREFIX):], validate=True), False, entropy).decode("utf-8")
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

SETTINGS_ENV = "THEME_MANIA_SETTINGS"
_settings_lock = threading.RLock()


@dataclass(frozen=True)
class EngineConfig:
    """Everything needed to talk to one service: what is saved, or what is typed.

    The Settings window builds one from what the user has typed to check the
    login details before saving; everything else uses the saved one.
    The key is left out of the text shown when a config is printed.
    """

    service: str = DEFAULT_ENGINE
    key: str | None = field(default=None, repr=False)
    model: str = ""
    address: str = ""          # custom: the service's address.  ollama: empty for this PC.
    image_model: str = ""      # openai and gemini only
    image_quality: str = ""    # openai only; empty means DEFAULT_IMAGE_QUALITY

    @property
    def provider(self) -> Provider:
        return _provider(self.service)


def _provider(service: str) -> Provider:
    try:
        return PROVIDERS[service]
    except KeyError:
        raise AiError(f"Choose an AI engine in {_SETTINGS_PLACE}.") from None


class Settings:
    """The settings file: `%LOCALAPPDATA%\\ThemeMania\\settings.json`.

    It holds the chosen engine, each service's key (encrypted), model and
    address, the picture model where the user changed it, and a count of use
    per month.  Another path can be given here, or in the environment variable
    THEME_MANIA_SETTINGS, which the tests use.

    The engine and each service's details are shared with the other Mania
    programs (shared_ai.py).  What this file held before that is brought in
    once; from then on it keeps only the counts of use and the rest of the
    app's values.  While the shared file can't be used, this one is.  With
    another path there is no sharing, unless a SharedAi is given.

    The file looks like this::

        {"version": 1,
         "engine": "openai",
         "services": {"openai": {"key": "dpapi:...", "model": "...", "image_model": "..."},
                      "custom": {"address": "http://localhost:1234/v1", "model": "..."}},
         "image_quality": "high",
         "usage": {"2026-12": {"OpenAI": {"requests": 3, "pictures": 1,
                                         "tokens_in": 900, "tokens_out": 300}}}}

    Other parts of the app may keep their own values in the same file: only
    the names above are touched.
    """

    def __init__(self, path: str | os.PathLike | None = None, shared: SharedAi | None = None):
        if path is None:
            path = os.environ.get(SETTINGS_ENV) or None
        self.shared = shared or (SharedAi() if path is None else None)
        if path is None:
            local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
            path = Path(local) / "ThemeMania" / "settings.json"
        self.path = Path(path)

    # -- reading and writing the file -------------------------------------

    def _load(self, changing: bool = False) -> dict:
        try:
            data = json.loads(_patiently(lambda: self.path.read_text(encoding="utf-8-sig")))
            return data if isinstance(data, dict) else {}
        except FileNotFoundError:
            return {}
        except OSError:
            if changing:                 # it is there but cannot be read now: never write over it
                raise
            return {}
        except ValueError:
            # A damaged file is set aside, not lost, and the app starts afresh.
            try:
                os.replace(self.path, self.path.with_suffix(".damaged.json"))
            except OSError:
                pass
            return {}

    def _save(self, data: dict) -> None:
        data.setdefault("version", 1)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Written beside the file and swapped in, so a crash never leaves half a file.
        temp = self.path.with_name(f"{self.path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        _patiently(lambda: os.replace(temp, self.path))

    def _change(self, change) -> None:
        # The app itself keeps its own settings in this file, from another process: hence the file lock as well.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _settings_lock, _locked(str(self.path)):
            data = self._load(changing=True)
            change(data)
            self._save(data)

    def _service(self, service: str) -> dict:
        with _settings_lock:
            entry = self._load().get("services", {}).get(service, {})
        return entry if isinstance(entry, dict) else {}

    def _set(self, service: str, name: str, value: str | None) -> None:
        _provider(service)

        def change(data: dict) -> None:
            services = data.get("services")
            if not isinstance(services, dict):
                services = data["services"] = {}
            entry = services.get(service)
            if not isinstance(entry, dict):
                entry = services[service] = {}
            if value:
                entry[name] = value
            else:
                entry.pop(name, None)
            if not entry:
                services.pop(service, None)

        self._change(change)

    # -- the settings shared with the other Mania programs -------------------

    #: What the shared file calls each value of a service.
    _SHARED_NAMES = {"key": "key", "model": "model", "address": "address", "image_model": "imageModel"}

    def _suite(self) -> SharedAi | None:
        """The shared settings, with this file's brought in; None when they can't be used."""
        shared = self.shared
        if shared is None or shared.ready:
            return shared
        with _settings_lock:
            data = self._load()
        engine = data.get("engine")
        services = {}
        for service in PROVIDERS:
            own = self._service(service)
            values = {name: str(own.get(name) or "").strip() for name in ("model", "address", "image_model")}
            values["key"] = protect(unprotect(own.get("key")), _SHARED_ENTROPY)
            services[service] = {self._SHARED_NAMES[name]: value for name, value in values.items()}
        quality = data.get("image_quality")
        done = shared.bring_in(engine if engine in PROVIDERS else "", services,
                               quality.strip() if isinstance(quality, str) else "")
        return shared if done else None

    def _get(self, service: str, name: str) -> str:
        shared = self._suite()
        value = shared.get(service, self._SHARED_NAMES[name]) if shared else self._service(service).get(name)
        return str(value or "").strip()

    def _put(self, service: str, name: str, value: str | None) -> None:
        _provider(service)
        shared = self._suite()
        if not (shared and shared.set(service, self._SHARED_NAMES[name], value)):
            self._set(service, name, value)

    # -- the chosen engine -------------------------------------------------

    @property
    def engine(self) -> str:
        """The id of the chosen engine; Ollama until the user chooses."""
        shared = self._suite()
        if shared:
            chosen = shared.engine
        else:
            with _settings_lock:
                chosen = self._load().get("engine")
        return chosen if chosen in PROVIDERS else DEFAULT_ENGINE

    @engine.setter
    def engine(self, service: str) -> None:
        _provider(service)
        shared = self._suite()
        if not (shared and shared.set_engine(service)):
            self._change(lambda data: data.__setitem__("engine", service))

    # -- each service's details --------------------------------------------

    def get_key(self, service: str) -> str | None:
        """The service's API key, decrypted.  None when there is none, or it can't be read."""
        shared = self._suite()
        if shared:
            return unprotect(shared.get(service, "key"), _SHARED_ENTROPY)
        return unprotect(self._service(service).get("key"))

    def set_key(self, service: str, key: str | None) -> None:
        """Stores the key encrypted for this Windows account.  None or "" forgets it."""
        key = (key or "").strip()
        _provider(service)
        shared = self._suite()
        if shared and shared.set(service, "key", protect(key, _SHARED_ENTROPY)):
            if self._service(service).get("key"):
                self._set(service, "key", None)      # this file's older copy: a key taken out is gone
        else:
            self._set(service, "key", protect(key))

    def get_model(self, service: str) -> str:
        """The model chosen for the service, or its usual one (empty where there is none)."""
        saved = self._get(service, "model")
        if saved:
            return saved
        return {"ollama": DEFAULT_OLLAMA_MODEL, "claude": DEFAULT_CLAUDE_MODEL}.get(service, "")

    def set_model(self, service: str, model: str | None) -> None:
        self._put(service, "model", (model or "").strip())

    def get_address(self, service: str) -> str:
        """The address typed for `custom`, or another address for Ollama (empty: this PC)."""
        return self._get(service, "address")

    def set_address(self, service: str, address: str | None) -> None:
        self._put(service, "address", (address or "").strip())

    def get_image_model(self, service: str) -> str:
        """The picture model for OpenAI or Gemini: the user's, or the usual one."""
        saved = self._get(service, "image_model")
        return saved or IMAGE_MODELS.get(service, "")

    def set_image_model(self, service: str, model: str | None) -> None:
        """Stores the picture model only when it differs from the usual one."""
        model = (model or "").strip()
        self._put(service, "image_model", None if model == IMAGE_MODELS.get(service, "") else model)

    @property
    def image_quality(self) -> str:
        """OpenAI's picture quality: low, medium, high, xhigh, max or auto."""
        shared = self._suite()
        if shared:
            saved = shared.image_quality
        else:
            with _settings_lock:
                saved = self._load().get("image_quality")
        return saved.strip() if isinstance(saved, str) and saved.strip() else DEFAULT_IMAGE_QUALITY

    @image_quality.setter
    def image_quality(self, quality: str | None) -> None:
        quality = (quality or "").strip()

        def change(data: dict) -> None:
            if quality and quality != DEFAULT_IMAGE_QUALITY:
                data["image_quality"] = quality
            else:
                data.pop("image_quality", None)

        shared = self._suite()
        if not (shared and shared.set_image_quality("" if quality == DEFAULT_IMAGE_QUALITY else quality)):
            self._change(change)

    def config(self, service: str | None = None) -> EngineConfig:
        """The saved details of a service; of the chosen engine when none is named."""
        service = service or self.engine
        _provider(service)
        return EngineConfig(service=service, key=self.get_key(service), model=self.get_model(service),
                            address=self.get_address(service), image_model=self.get_image_model(service),
                            image_quality=self.image_quality)

    def save_config(self, config: EngineConfig, choose: bool = True) -> None:
        """Saves what the user typed for a service, and makes it the chosen engine."""
        self.set_key(config.service, config.key)
        self.set_model(config.service, config.model)
        self.set_address(config.service, config.address)
        if config.service in IMAGE_MODELS:
            self.set_image_model(config.service, config.image_model)
        if config.image_quality:
            self.image_quality = config.image_quality
        if choose:
            self.engine = config.service

    # -- the count of use ---------------------------------------------------

    @staticmethod
    def month(when: datetime.date | None = None) -> str:
        """The name a month's counts are kept under, such as "2026-12"."""
        return (when or datetime.date.today()).strftime("%Y-%m")

    def record_usage(self, engine: str, tokens_in: int = 0, tokens_out: int = 0, pictures: int = 0,
                     requests: int = 1) -> None:
        """Adds one request to this month's counts.  Counting never stops the work it counts."""
        def change(data: dict) -> None:
            usage = data.get("usage")
            if not isinstance(usage, dict):
                usage = data["usage"] = {}
            month = usage.get(self.month())
            if not isinstance(month, dict):
                month = usage[self.month()] = {}
            line = month.get(engine)
            if not isinstance(line, dict):
                line = month[engine] = {}
            for name, more in (("requests", requests), ("pictures", pictures),
                               ("tokens_in", tokens_in), ("tokens_out", tokens_out)):
                old = line.get(name)
                line[name] = (old if isinstance(old, int) else 0) + max(0, int(more))

        try:
            self._change(change)
        except (OSError, ValueError, TypeError):
            pass

    def usage(self, month: str | None = None) -> dict[str, dict[str, int]]:
        """A month's counts by engine name: requests, pictures, tokens_in and tokens_out."""
        with _settings_lock:
            usage = self._load().get("usage", {})
        found = usage.get(month or self.month(), {}) if isinstance(usage, dict) else {}
        result: dict[str, dict[str, int]] = {}
        for engine, line in (found.items() if isinstance(found, dict) else ()):
            if isinstance(line, dict):
                result[engine] = {name: line[name] if isinstance(line.get(name), int) else 0
                                  for name in ("requests", "pictures", "tokens_in", "tokens_out")}
        return result

    def describe_usage(self, month: str | None = None) -> list[str]:
        """A month's use in words, one line for each engine, the busiest first."""
        lines = []
        for engine, used in sorted(self.usage(month).items(), key=lambda item: -item[1]["requests"]):
            parts = ["1 request" if used["requests"] == 1 else f"{used['requests']:,} requests"]
            if used["pictures"]:
                parts.append("1 picture" if used["pictures"] == 1 else f"{used['pictures']:,} pictures")
            if used["tokens_in"] + used["tokens_out"]:
                parts.append(f"{used['tokens_in']:,} tokens read, {used['tokens_out']:,} written")
            lines.append(f"{engine}: {', '.join(parts)}")
        return lines


def default_settings() -> Settings:
    """The settings file the app uses (THEME_MANIA_SETTINGS, or the usual place)."""
    return Settings()


def _resolve(config: EngineConfig | None, settings: Settings | None) -> tuple[EngineConfig, Settings]:
    """The config to use (the saved one unless one was given) and where use is counted."""
    settings = settings or default_settings()
    return (config or settings.config()), settings


# ---------------------------------------------------------------------------
# Addresses and HTTP
# ---------------------------------------------------------------------------

def _is_local(host: str) -> bool:
    """True for this PC or a private network: localhost, loopback, 10.x, 172.16-31.x, 192.168.x."""
    if host.lower() == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    if ip.is_loopback:
        return True
    if ip.version != 4:
        return False
    a, b = ip.packed[0], ip.packed[1]
    return a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)


def endpoint(base_url: str, path: str = "") -> str | None:
    """The full address of an API call, or None when the address must not be used.

    https is allowed anywhere.  Plain http is allowed only for a program on
    this PC or the home network, because a key must never cross the internet
    unencrypted.
    """
    url = (base_url or "").strip().rstrip("/") + path
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname
    except ValueError:
        return None
    if not host:
        return None
    if parts.scheme == "https":
        return url
    return url if parts.scheme == "http" and _is_local(host) else None


class _Unreachable(Exception):
    """The service could not be reached at all."""


class _TooSlow(Exception):
    """The service did not answer in time."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuses to follow a redirect, so a key is never sent on to another address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http(method: str, url: str, headers: dict[str, str] | None = None, body: dict | None = None,
          timeout: float | None = None, follow: bool = False) -> tuple[int, bytes]:
    """Makes one HTTP call and returns the status and the body, whatever the status.

    Raises `_Unreachable` when there is no answer and `_TooSlow` when it takes
    too long.  Redirects are followed only when `follow` is set, which is used
    for fetching a finished picture (a call that carries no key).
    """
    handlers: list = [] if follow else [_NoRedirect()]
    if _is_local(urllib.parse.urlsplit(url).hostname or ""):
        # A program on this PC is reached directly, never through a web proxy.
        handlers.append(urllib.request.ProxyHandler({}))
    opener = urllib.request.build_opener(*handlers)
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("User-Agent", _USER_AGENT)
    request.add_header("Accept", "application/json" if not follow else "*/*")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    for name, value in (headers or {}).items():
        request.add_header(name, value)
    try:
        with opener.open(request, timeout=TIMEOUT if timeout is None else timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.read()
        except TimeoutError:
            raise _TooSlow() from None
        except OSError:
            return e.code, b""
    except TimeoutError:
        raise _TooSlow() from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, TimeoutError):
            raise _TooSlow() from None
        raise _Unreachable() from None
    except (OSError, ValueError, http.client.HTTPException):
        raise _Unreachable() from None


def _cap(text: str) -> str:
    """The text with a capital first letter, for a message that starts with a service's name."""
    return text[:1].upper() + text[1:]


def _scrub(text: str | None, key: str | None) -> str | None:
    """A service's own message with the key taken out, in case the service repeated it."""
    if text and key and len(key) >= 4:
        text = text.replace(key, "(your key)")
    return text


def _json(body: bytes):
    """The JSON in a reply, or None when it isn't JSON."""
    try:
        return json.loads(body.decode("utf-8", errors="replace"))
    except ValueError:
        return None


def _error_object(body: bytes) -> dict | str | None:
    """The "error" part of a failed reply, if it has one."""
    root = _json(body)
    if isinstance(root, list) and root:
        root = root[0]
    return root.get("error") if isinstance(root, dict) else None


def _problem(body: bytes, key: str | None = None) -> str | None:
    """The service's own words for what went wrong, shortened, with any key removed."""
    error = _error_object(body)
    message = error if isinstance(error, str) else error.get("message") if isinstance(error, dict) else None
    if not isinstance(message, str) or not message.strip():
        return None
    message = _scrub(message.strip(), key) or ""
    return message[:200] + "…" if len(message) > 200 else message


def _mentions(text: str | None, *words: str) -> bool:
    text = (text or "").lower()
    return any(word in text for word in words)


def _failure(name: str, model: str, status: int, problem: str | None) -> AiError:
    """A failed reply as an error in plain English (Retro Mania's table).

    "Too many requests" is a wait, unless the service says the account is out
    of credit (OpenAI answers both with the same code), which waiting won't
    cure.  A fault at the service's end affects this request only.
    """
    if status in (401, 403):
        return AiError(_cap(f"{name} refused the API key. Check it in {_SETTINGS_PLACE}."))
    if status == 404:
        return AiError(_cap(f"{name} doesn't know the model {model}. Choose another in {_SETTINGS_PLACE}."))
    if status == 402:
        return AiError(f"Your {name} account has no credit left.")
    if status == 429:
        if _mentions(problem, "quota", "billing", "credit"):
            return AiError(f"Your {name} account has no credit left, or has reached its spending limit: {problem}")
        return AiError(_cap(f"{name} is busy, or your account has reached its limit. Try again in a minute."), BUSY)
    if status == 529:
        return AiError(_cap(f"{name} is busy. Try again in a minute."), BUSY)
    text = _cap(f"{name} couldn't answer ({status})") + ("." if problem is None else ": " + problem)
    return AiError(text, THIS_REQUEST if status >= 500 else SETUP)


def _unreachable(name: str) -> AiError:
    return AiError(f"Couldn't reach {name}. Check the address and your connection.")


def _too_slow(name: str, doing: str = "answer") -> AiError:
    return AiError(_cap(f"{name} took too long to {doing}."), THIS_REQUEST)


def _bad_address(name: str) -> AiError:
    return AiError(f"The address for {name} isn't one Theme Mania can use. It must start with https://, "
                   f"or http:// for a program on this PC.")


def _base_url(config: EngineConfig) -> str:
    """Where the service's API lives: built in, or typed by the user."""
    provider = config.provider
    if provider.id == "custom":
        if not config.address.strip():
            raise AiError(f"Type the address of the AI service in {_SETTINGS_PLACE}.")
        return config.address
    if provider.id == "ollama" and config.address.strip():
        return config.address
    return provider.base_url


def _url(config: EngineConfig, path: str) -> str:
    url = endpoint(_base_url(config), path)
    if url is None:
        raise _bad_address(config.provider.name)
    return url


def _key(config: EngineConfig) -> str | None:
    """The key, trimmed.  Raises when the service needs one and there is none."""
    key = (config.key or "").strip() or None
    if key is None and config.provider.needs_key:
        raise AiError(_cap(f"{config.provider.name} needs your API key. Add it in {_SETTINGS_PLACE}."))
    return key


def _bearer(key: str | None) -> dict[str, str]:
    return {"Authorization": "Bearer " + key} if key else {}


def _count(settings: Settings, name: str, body: bytes, pictures: int = 0) -> None:
    """Counts a request from the service's own reply.

    Reads OpenAI-style "usage" (prompt_tokens and completion_tokens, or Claude's
    input_tokens and output_tokens), or Ollama's prompt_eval_count and
    eval_count.  A reply with no counts is still one request.
    """
    def number(source, *names: str) -> int:
        for item in names:
            value = source.get(item) if isinstance(source, dict) else None
            if isinstance(value, int) and not isinstance(value, bool):
                return value
        return 0

    root = _json(body)
    read = written = 0
    if isinstance(root, dict):
        if isinstance(root.get("usage"), dict):
            read = number(root["usage"], "prompt_tokens", "input_tokens")
            written = number(root["usage"], "completion_tokens", "output_tokens")
        else:
            read, written = number(root, "prompt_eval_count"), number(root, "eval_count")
    settings.record_usage(_cap(name), read, written, pictures)


# ---------------------------------------------------------------------------
# Asking for JSON
# ---------------------------------------------------------------------------

def _object_in(text: str | None) -> dict | None:
    """The JSON object inside an answer, whatever the model wrapped around it.

    Thinking models may put their reasoning first, in <think> tags, so
    everything up to the last </think> is dropped; then the text from the
    first "{" to the last "}" is read.
    """
    if not isinstance(text, str):
        return None
    thought = text.lower().rfind("</think>")
    if thought >= 0:
        text = text[thought + len("</think>"):]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        found = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


def _not_understood(name: str) -> AiError:
    return AiError(_cap(f"{name}'s answer wasn't understood. Try again, or try another model."), THIS_REQUEST)


def ask_json(system: str, user: str, schema: dict, temperature: float = 0, image_png: bytes | None = None,
             *, schema_name: str = "answer", config: EngineConfig | None = None,
             settings: Settings | None = None) -> dict:
    """Asks the chosen engine one question and returns its answer as a dict.

    system       what the AI is and how it should answer
    user         the request itself
    schema       the JSON Schema the answer must match (a dict)
    temperature  0 for the steadiest answer; some models take no temperature,
                 and Claude is never sent one
    image_png    a PNG for the AI to look at beside the words, if any
    config       typed values to use in place of the saved ones (for checks)

    Raises `AiError` in plain English when the engine can't answer.
    """
    config, settings = _resolve(config, settings)
    if config.service == "ollama":
        return _ask_ollama(config, settings, system, user, schema, temperature, image_png)
    if config.service == "claude":
        return _ask_claude(config, settings, system, user, schema, image_png)
    return _ask_openai(config, settings, system, user, schema, schema_name, temperature, image_png)


def _in_words(system: str, schema: dict) -> str:
    """The instructions with the schema said in words too, for services that can't be held to one."""
    return (system + "\n\nAnswer with one JSON object only, with no other text, matching this JSON schema:\n"
            + json.dumps(schema))


def _ask_openai(config: EngineConfig, settings: Settings, system: str, user: str, schema: dict,
                schema_name: str, temperature: float, png: bytes | None) -> dict:
    """OpenAI, Gemini, OpenRouter or the user's own service: POST {base}/chat/completions.

    Services differ in how strictly they can promise JSON, so the strictest
    form (json_schema) is tried first and looser ones (json_object, then
    nothing) follow when a service refuses it with a 400 or 422.
    """
    name, model = config.provider.name, config.model.strip()
    key = _key(config)
    if not model:
        raise AiError(f"Choose a model for {name} in {_SETTINGS_PLACE}.")
    url = _url(config, "/chat/completions")
    content: object = user
    if png is not None:
        # With a picture the content is in parts: the picture as a data address, then the words.
        content = [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode("ascii")}},
            {"type": "text", "text": user},
        ]
    formats = (
        {"type": "json_schema", "json_schema": {"name": schema_name, "schema": schema}},
        {"type": "json_object"},
        None,
    )
    refusal = None
    for wanted in formats:
        body: dict = {"model": model, "messages": [
            {"role": "system", "content": _in_words(system, schema)},
            {"role": "user", "content": content},
        ]}
        if wanted is not None:
            body["response_format"] = wanted
        # Some newer models take no temperature at all; the default is left alone unless one is wanted.
        if temperature and temperature > 0:
            body["temperature"] = temperature
        try:
            status, reply = _http("POST", url, _bearer(key), body)
        except _Unreachable:
            raise _unreachable(name) from None
        except _TooSlow:
            raise _too_slow(name) from None
        if 200 <= status < 300:
            _count(settings, name, reply)
            answer = _chat_answer(reply, name)
            if answer is None:
                raise _not_understood(name)
            return answer
        problem = _problem(reply, key)
        if status in (400, 422):
            # Google answers a bad key with 400, which no looser form will cure.
            if _mentions(problem, "api key", "api_key"):
                raise _failure(name, model, 401, problem)
            # A refused request may be the answer format or the temperature: try the next, looser form.
            refusal = problem
            if _mentions(problem, "temperature"):
                temperature = 0
            continue
        raise _failure(name, model, status, problem)
    raise AiError(_cap(f"{name} refused the request") + ("." if refusal is None else ": " + refusal), THIS_REQUEST)


def _chat_answer(reply: bytes, name: str) -> dict | None:
    """The JSON object in a chat completion's first choice.  None when there is none."""
    root = _json(reply)
    try:
        message = root["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return None
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if isinstance(content, list):
        # Some services answer in parts.
        content = "".join(part["text"] for part in content
                          if isinstance(part, dict) and isinstance(part.get("text"), str))
    if not content and isinstance(message.get("refusal"), str) and message["refusal"].strip():
        raise AiError(_cap(f"{name} wouldn't answer that. Try wording it another way."), THIS_REQUEST)
    return _object_in(content)


def _claude_schema(schema: dict) -> dict:
    """The schema as Claude's structured output accepts it.

    Claude refuses number limits (minimum, maximum, multipleOf) and array
    length limits other than a minItems of 0 or 1, and wants every object to
    say additionalProperties: false.  See
    https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules
    """
    def fix(node):
        if isinstance(node, dict):
            for word in ("maxItems", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"):
                node.pop(word, None)
            if node.get("minItems") not in (None, 0, 1):
                node.pop("minItems")
            if node.get("type") == "object" or "properties" in node:
                node["additionalProperties"] = False
            for child in node.values():
                fix(child)
        elif isinstance(node, list):
            for child in node:
                fix(child)

    result = copy.deepcopy(schema)
    fix(result)
    return result


def _ask_claude(config: EngineConfig, settings: Settings, system: str, user: str, schema: dict,
                png: bytes | None) -> dict:
    """Claude: POST https://api.anthropic.com/v1/messages with x-api-key.

    The answer is held to the schema with structured outputs
    (output_config.format of type json_schema), as documented at
    https://platform.claude.com/docs/en/build-with-claude/structured-outputs/raw-json-schema
    No temperature is sent: current Claude models refuse any value but their own.
    Should Claude refuse the effort setting or the schema with a 400, a plainer
    request follows, with the schema said in words.
    """
    name = "Claude"
    key = _key(config)
    model = config.model.strip() or DEFAULT_CLAUDE_MODEL
    url = endpoint(CLAUDE_MESSAGES_URL)
    if url is None:
        raise _bad_address(name)
    content: object = user
    if png is not None:
        # The picture comes before the words, which is how Claude reads it best.
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.b64encode(png).decode("ascii")}},
            {"type": "text", "text": user},
        ]
    headers = {"x-api-key": key or "", "anthropic-version": CLAUDE_API_VERSION}
    # The fullest request first; each flag is dropped only when Claude refuses that part.
    problem = None
    effort = structured = True
    for _attempt in range(3):
        body: dict = {
            "model": model,
            "max_tokens": 16000,
            "system": system if structured else _in_words(system, schema),
            "messages": [{"role": "user", "content": content}],
        }
        if structured:
            body["output_config"] = {"format": {"type": "json_schema", "schema": _claude_schema(schema)}}
            if effort:
                body["output_config"]["effort"] = "low"
        try:
            status, reply = _http("POST", url, headers, body)
        except _Unreachable:
            raise AiError("Couldn't reach Claude. Check your connection.") from None
        except _TooSlow:
            raise _too_slow(name) from None
        if 200 <= status < 300:
            _count(settings, name, reply)
            root = _json(reply)
            if not isinstance(root, dict):
                raise _not_understood(name)
            if root.get("stop_reason") == "refusal":
                raise AiError("Claude wouldn't answer that. Try wording it another way.", THIS_REQUEST)
            blocks = root.get("content") if isinstance(root.get("content"), list) else []
            text = "".join(b["text"] for b in blocks
                           if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
            answer = _object_in(text)
            if answer is None:
                raise _not_understood(name)
            return answer
        problem = _problem(reply, key)
        if _mentions(problem, "credit balance"):
            raise AiError("Your Claude Console account has no credits left. Add some under Billing in the Console.")
        if status == 400:
            if effort and _mentions(problem, "effort"):
                effort = False
                continue
            if structured and _mentions(problem, "output_config", "schema", "format", "structured"):
                effort = structured = False
                continue
            raise AiError("Claude couldn't answer" + ("." if problem is None else ": " + problem))
        if status == 429:
            raise AiError("Claude is busy. Try again in a minute.", BUSY)
        raise _failure(name, model, status, problem)
    raise AiError("Claude refused the request" + ("." if problem is None else ": " + problem), THIS_REQUEST)


_OLLAMA_TOO_SLOW = ("Ollama took too long to answer. Another program may be using the graphics card: try again "
                    f"when it has finished, or pick a smaller model in {_SETTINGS_PLACE}.")
_OLLAMA_NOT_RUNNING = f"Ollama isn't running. Start Ollama, or set it up in {_SETTINGS_PLACE}."


def _http_ollama(config: EngineConfig, settings: Settings, method: str, path: str, body: dict | None = None,
                 timeout: float | None = None) -> tuple[int, bytes]:
    """Asks Ollama; when nothing answers on this PC, starts the one the Mania programs share and asks again."""
    url = _url(config, path)
    try:
        return _http(method, url, None, body, timeout)
    except _Unreachable:
        exe = settings.shared.ollama if settings.shared and not config.address.strip() else None
        if exe is None or not start_ollama(exe, ollama_running):
            raise
    return _http(method, url, None, body, timeout)


def _ask_ollama(config: EngineConfig, settings: Settings, system: str, user: str, schema: dict,
                temperature: float, png: bytes | None) -> dict:
    """A model on this PC in Ollama: POST /api/chat with the schema as "format"."""
    model = config.model.strip() or DEFAULT_OLLAMA_MODEL
    message: dict = {"role": "user", "content": user}
    if png is not None:
        message["images"] = [base64.b64encode(png).decode("ascii")]
    body = {
        "model": model,
        "stream": False,
        "think": False,
        "format": schema,
        # Room for a whole palette: Retro Mania allows 900 tokens, which is too few here.
        "options": {"temperature": max(0, temperature or 0), "num_predict": 2000, "num_ctx": 8192},
        "messages": [{"role": "system", "content": system}, message],
    }
    try:
        status, reply = _http_ollama(config, settings, "POST", "/api/chat", body)
    except _Unreachable:
        raise AiError(_OLLAMA_NOT_RUNNING) from None
    except _TooSlow:
        raise AiError(_OLLAMA_TOO_SLOW, THIS_REQUEST) from None
    if not 200 <= status < 300:
        if b"not found" in reply.lower():
            raise AiError(f"Ollama doesn't have the model {model} yet. Download it with \"ollama pull {model}\", "
                          f"or choose another in {_SETTINGS_PLACE}.")
        if png is not None:
            raise AiError(f"The Ollama model {model} can't look at pictures. Choose one that can, such as "
                          f"gemma3:4b, in {_SETTINGS_PLACE}.")
        raise AiError(f"Ollama couldn't answer ({status}).", THIS_REQUEST if status >= 500 else SETUP)
    _count(settings, "Ollama", reply)
    root = _json(reply)
    try:
        text = root["message"]["content"]
    except (KeyError, TypeError):
        text = None
    answer = _object_in(text)
    if answer is None:
        raise AiError("Ollama's answer wasn't understood. Try again, or try another model.", THIS_REQUEST)
    return answer


# ---------------------------------------------------------------------------
# Models, and checking the login details
# ---------------------------------------------------------------------------

def _parse_models(reply: bytes) -> list[str]:
    """The chat models in a service's answer to /models, sorted, with the others hidden."""
    root = _json(reply)
    models = root if isinstance(root, list) else None
    if isinstance(root, dict):
        models = root.get("data") if "data" in root else root.get("models")
    found = set()
    for item in models if isinstance(models, list) else ():
        ident = item.get("id", item.get("name")) if isinstance(item, dict) else None
        if not isinstance(ident, str):
            continue
        # Gemini lists its models as "models/name"; the chat call takes the bare name.
        if ident.startswith("models/"):
            ident = ident[len("models/"):]
        if ident and not any(word in ident.lower() for word in _NOT_CHAT):
            found.add(ident)
    return sorted(found, key=str.lower)


def list_models(*, config: EngineConfig | None = None, settings: Settings | None = None) -> list[str]:
    """The models the chosen engine offers, by id, for the user to pick from.

    OpenAI-compatible services are asked (GET {base}/models) and models that
    can't write text are hidden.  Ollama gives the models already downloaded
    (GET /api/tags).  Claude's list is fixed.  Raises `AiError` when the
    service can't be asked; the user can still type a model's name.
    """
    config, settings = _resolve(config, settings)
    name = config.provider.name
    if config.service == "claude":
        models = [ident for ident, _note in CLAUDE_MODELS]
        chosen = config.model.strip()
        return models + ([chosen] if chosen and chosen not in models else [])
    if config.service == "ollama":
        try:
            status, reply = _http_ollama(config, settings, "GET", "/api/tags", timeout=OLLAMA_TIMEOUT)
        except (_Unreachable, _TooSlow):
            raise AiError(_OLLAMA_NOT_RUNNING) from None
        root = _json(reply) if 200 <= status < 300 else None
        if not isinstance(root, dict) or not isinstance(root.get("models"), list):
            raise AiError(f"Ollama couldn't list its models ({status}).")
        return [m["name"] for m in root["models"] if isinstance(m, dict) and isinstance(m.get("name"), str)]
    key = _key(config)
    try:
        status, reply = _http("GET", _url(config, "/models"), _bearer(key), timeout=LIST_TIMEOUT)
    except (_Unreachable, _TooSlow):
        raise _unreachable(name) from None
    if not 200 <= status < 300:
        if status in (401, 403) or (status == 400 and _mentions(_problem(reply, key), "api key", "api_key")):
            raise AiError(_cap(f"{name} refused the API key."))
        raise AiError(_cap(f"{name} couldn't list its models ({status}). You can still type a model's name."))
    return _parse_models(reply)


def ollama_running(address: str | None = None) -> bool:
    """True when Ollama answers on this PC (GET /api/version), or at the address given."""
    url = endpoint(address or PROVIDERS["ollama"].base_url, "/api/version")
    if url is None:
        return False
    try:
        status, _reply = _http("GET", url, timeout=OLLAMA_TIMEOUT)
    except (_Unreachable, _TooSlow):
        return False
    return 200 <= status < 300


_CHECK_SCHEMA = {"type": "object", "properties": {"reply": {"type": "string"}},
                 "required": ["reply"], "additionalProperties": False}


def check_login(*, config: EngineConfig | None = None, settings: Settings | None = None) -> str:
    """Proves the key, address and model work by asking one tiny real question.

    Meant for the "Check login details" button, with the values as typed and
    before they are saved.  Returns a line to show on success and raises
    `AiError` with the reason otherwise.  It is a real request, so a paid
    service charges a fraction of a penny for it.
    """
    config, settings = _resolve(config, settings)
    name = _cap(config.provider.name)
    if config.service == "ollama":
        model = config.model.strip() or DEFAULT_OLLAMA_MODEL
        have = list_models(config=config, settings=settings)
        if model not in have and model + ":latest" not in have:
            raise AiError(f"Ollama is running but doesn't have {model} yet. Download it with "
                          f"\"ollama pull {model}\".")
    ask_json("You are checking that a connection works.", "Reply with the single word ok.", _CHECK_SCHEMA,
             schema_name="login_check", config=config, settings=settings)
    if config.service == "ollama":
        return f"Ollama is running and {config.model.strip() or DEFAULT_OLLAMA_MODEL} answered."
    return f"The login details are valid. {name} answered."


# ---------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------

def supports_images(*, config: EngineConfig | None = None, settings: Settings | None = None) -> bool:
    """True only when the chosen engine is OpenAI or Google Gemini.

    Theme Mania has no separate engine for pictures: the AI wallpaper is
    offered only when the one chosen engine can paint.
    """
    try:
        config, _settings = _resolve(config, settings)
    except AiError:
        return False
    return config.service in IMAGE_MODELS


# OpenAI's limits for a custom "WIDTHxHEIGHT" size on the GPT Image 2.5 and 2.6
# Sunburst and Flare models (the default, gpt-image-2.6-flare, is one):
# both edges multiples of 16, neither above 3840, the shape between 1:3 and
# 3:1, and between 655,360 and 8,294,400 pixels in all.  So the largest
# landscape picture is 3840x2160 (4K).  Other GPT image models take the fixed
# sizes 1024x1024, 1536x1024 (landscape) and 1024x1536.  Quality is low,
# medium, high or auto, plus xhigh and max on Sunburst and Flare.  GPT image
# models always answer with base64 ("b64_json") and refuse response_format.
#   https://developers.openai.com/api/reference/resources/images
#   https://developers.openai.com/api/docs/guides/image-generation
_OPENAI_STEP = 16
_OPENAI_MAX_EDGE = 3840
_OPENAI_MIN_PIXELS = 655_360
_OPENAI_MAX_PIXELS = 8_294_400
_OPENAI_MAX_SHAPE = 3.0

# Gemini's OpenAI-compatible picture call takes prompt, model, n, size and
# response_format, and silently ignores anything else (it has no quality).
# The shape is asked for with extra_body.google.aspect_ratio, such as "16:9".
# The default model, gemini-2.5-flash-image, paints one size for each shape:
# 16:9 gives 1344x768 and 21:9 gives 1536x672, its largest landscape pictures.
#   https://ai.google.dev/gemini-api/docs/openai            (the images section)
#   https://ai.google.dev/gemini-api/docs/image-generation  (the table of shapes)
_GEMINI_SHAPES = ("1:1", "5:4", "4:3", "3:2", "16:9", "21:9", "4:5", "3:4", "2:3", "9:16")


def _openai_size(width: int, height: int) -> str:
    """The nearest size OpenAI's custom sizes allow to the one wanted, as "WIDTHxHEIGHT"."""
    w, h = float(max(1, width)), float(max(1, height))
    # Keep the shape within 1:3 to 3:1 by trimming the long side; the caller crops.
    if w / h > _OPENAI_MAX_SHAPE:
        w = h * _OPENAI_MAX_SHAPE
    elif h / w > _OPENAI_MAX_SHAPE:
        h = w * _OPENAI_MAX_SHAPE
    scale = min(1.0, _OPENAI_MAX_EDGE / max(w, h), math.sqrt(_OPENAI_MAX_PIXELS / (w * h)))
    if w * h * scale * scale < _OPENAI_MIN_PIXELS:
        scale = math.sqrt(_OPENAI_MIN_PIXELS / (w * h))
    step = _OPENAI_STEP
    w16 = min(_OPENAI_MAX_EDGE, max(step, round(w * scale / step) * step))
    h16 = min(_OPENAI_MAX_EDGE, max(step, round(h * scale / step) * step))
    # Rounding can tip a size just over a limit; nudge the long side back.
    for _ in range(64):
        wide = w16 >= h16
        if w16 * h16 > _OPENAI_MAX_PIXELS or max(w16, h16) / min(w16, h16) > _OPENAI_MAX_SHAPE:
            w16, h16 = (w16 - step, h16) if wide else (w16, h16 - step)
        elif w16 * h16 < _OPENAI_MIN_PIXELS:
            w16, h16 = (w16, h16 + step) if wide else (w16 + step, h16)
        else:
            break
    return f"{w16}x{h16}"


def _openai_fixed_size(width: int, height: int) -> str:
    """The fixed size every GPT image model takes, by the shape wanted."""
    if width > height * 1.1:
        return "1536x1024"
    return "1024x1536" if height > width * 1.1 else "1024x1024"


def _gemini_shape(width: int, height: int) -> str:
    """The shape Gemini offers that is nearest to the one wanted, such as "16:9"."""
    wanted = math.log(max(1, width) / max(1, height))

    def distance(shape: str) -> float:
        across, down = shape.split(":")
        return abs(math.log(int(across) / int(down)) - wanted)

    return min(_GEMINI_SHAPES, key=distance)


def picture_request_size(service: str, width: int, height: int) -> str:
    """What the service will be asked for, for a picture of the size wanted.

    For OpenAI a size such as "2560x1440"; for Gemini a shape such as "16:9".
    Useful for telling the user what to expect before they pay for a picture.
    """
    return _gemini_shape(width, height) if service == "gemini" else _openai_size(width, height)


def _picture_bodies(config: EngineConfig, model: str, prompt: str, width: int, height: int,
                    quality: str) -> list[dict]:
    """The requests to try, fullest first.  A plainer one follows only a refused parameter."""
    plain = {"model": model, "prompt": prompt, "n": 1}
    if config.service == "gemini":
        return [
            {**plain, "response_format": "b64_json",
             "extra_body": {"google": {"aspect_ratio": _gemini_shape(width, height)}}},
            {**plain, "response_format": "b64_json"},
            plain,
        ]
    custom, fixed = _openai_size(width, height), _openai_fixed_size(width, height)
    bodies = [{**plain, "size": custom, "quality": quality}]
    if fixed != custom:
        bodies.append({**plain, "size": fixed, "quality": quality})
    return bodies + [{**plain, "size": fixed}, plain]


# Words a service uses when it won't paint what was asked.  These are never retried.
_REFUSAL_CODES = ("moderation_blocked", "content_policy_violation", "image_generation_user_error")
_REFUSAL_WORDS = ("safety", "content policy", "content_policy", "moderation", "policy violation", "blocked",
                  "prohibited", "violat", "harm", "sexual", "responsible ai")
# Words that say a parameter was the trouble, so a plainer request is worth trying.
_SHAPE_WORDS = ("size", "quality", "response_format", "extra_body", "aspect", "param", "unknown name",
                "unknown field", "unrecognized", "unrecognised", "unsupported", "not supported", "invalid value",
                "invalid json", "invalid type", "unexpected", "extra inputs", "additional properties")


def _is_refusal(reply: bytes) -> bool:
    """True when a failed reply says the content was refused, not that the request was misshapen."""
    error = _error_object(reply)
    if isinstance(error, dict):
        if any(str(error.get(name) or "").lower() in _REFUSAL_CODES for name in ("code", "type")):
            return True
        # A reply that names a parameter other than the prompt is about the request's shape.
        if isinstance(error.get("param"), str) and error["param"] not in ("", "prompt"):
            return False
        return _mentions(str(error.get("message") or ""), *_REFUSAL_WORDS)
    return _mentions(error if isinstance(error, str) else "", *_REFUSAL_WORDS)


def _is_shape_error(reply: bytes) -> bool:
    """True when a failed reply blames a parameter, so a plainer request may work."""
    error = _error_object(reply)
    if isinstance(error, dict):
        if isinstance(error.get("param"), str) and error["param"] not in ("", "prompt"):
            return True
        if _mentions(str(error.get("code") or ""), "param", "invalid_value", "invalid_size", "unknown"):
            return True
        return _mentions(str(error.get("message") or ""), *_SHAPE_WORDS)
    return _mentions(error if isinstance(error, str) else "", *_SHAPE_WORDS)


def image_kind(data: bytes) -> str | None:
    """What kind of picture some bytes are: "png", "jpeg", "webp" or "gif".  None when they aren't one."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None


def _base64_picture(text: str) -> bytes | None:
    """The bytes of a base64 picture, bare or as a data address ("data:image/png;base64,....")."""
    if text.startswith("data:"):
        comma = text.find(",")
        if comma < 0:
            return None
        text = text[comma + 1:]
    try:
        return base64.b64decode(text, validate=False) or None
    except ValueError:
        return None


def _picture_in(reply: bytes, name: str) -> bytes:
    """The picture in a successful reply: {"data": [{"b64_json": "..."}]} or {"data": [{"url": "..."}]}.

    Raises a clear error when the reply has no picture in it.
    """
    root = _json(reply)
    first = None
    if isinstance(root, dict) and isinstance(root.get("data"), list) and root["data"]:
        first = root["data"][0]
    data = None
    if isinstance(first, dict):
        if isinstance(first.get("b64_json"), str) and first["b64_json"]:
            data = _base64_picture(first["b64_json"])
        elif isinstance(first.get("url"), str) and first["url"]:
            address = first["url"]
            if address.startswith("data:"):
                data = _base64_picture(address)
            else:
                data = _download_picture(address, name)
    if data is None:
        why = _problem(reply)
        raise AiError(_cap(f"{name} answered without a picture") + ("." if why is None else ": " + why)
                      + " Try again, or word the description another way.", THIS_REQUEST)
    if image_kind(data) is None:
        raise AiError(_cap(f"{name} sent something that isn't a picture. Try again."), THIS_REQUEST)
    return data


def _download_picture(address: str, name: str) -> bytes | None:
    """Fetches a finished picture from the address a service gave.  The key is never sent to it."""
    url = endpoint(address)
    if url is None:
        return None
    try:
        status, data = _http("GET", url, follow=True)
    except _Unreachable:
        raise AiError(f"Couldn't fetch the picture {name} made. Check your connection and try again.",
                      THIS_REQUEST) from None
    except _TooSlow:
        raise _too_slow(name, "send the picture") from None
    return data if 200 <= status < 300 and data else None


def make_image(prompt: str, width: int, height: int, *, quality: str | None = None,
               config: EngineConfig | None = None, settings: Settings | None = None) -> bytes:
    """Asks the chosen engine's picture model for one picture and returns its bytes.

    prompt         what to paint
    width, height  the size wanted in pixels, normally the screen's.  The
                   service is asked for the nearest size or shape it offers
                   (see `picture_request_size`); the bytes come back
                   untouched, so the caller crops and scales.
    quality        OpenAI only: low, medium, high, xhigh, max or auto.  Left
                   out, the saved setting is used ("high" unless changed).

    The bytes are usually a PNG, sometimes a JPEG (`image_kind` tells which).
    Works only when the chosen engine is OpenAI or Google Gemini; each picture
    is paid for from the user's account with the service.

    Raises `AiError`.  A refusal to paint the content is reported at once,
    with the service's reason; only a refused parameter (a size or setting
    the picture model doesn't take) is followed by a plainer request.
    """
    config, settings = _resolve(config, settings)
    name = config.provider.name
    if config.service not in IMAGE_MODELS:
        raise AiError(_cap(f"{name} can't make pictures. Choose OpenAI or Google Gemini in {_SETTINGS_PLACE} "
                           f"to have the AI paint a wallpaper."))
    key = _key(config)
    model = config.image_model.strip() or IMAGE_MODELS[config.service]
    quality = (quality or config.image_quality or DEFAULT_IMAGE_QUALITY).strip()
    url = _url(config, "/images/generations")
    refusal = None
    for body in _picture_bodies(config, model, prompt, width, height, quality):
        try:
            status, reply = _http("POST", url, _bearer(key), body)
        except _Unreachable:
            raise _unreachable(name) from None
        except _TooSlow:
            raise _too_slow(name, "make a picture") from None
        if 200 <= status < 300:
            try:
                picture = _picture_in(reply, name)
            except AiError:
                _count(settings, name, reply)
                raise
            _count(settings, name, reply, pictures=1)
            return picture
        problem = _problem(reply, key)
        if status in (400, 422):
            if _mentions(problem, "api key", "api_key"):
                raise _failure(name, model, 401, problem)
            if _is_refusal(reply):
                raise AiError(_cap(f"{name} refused to make the picture") + ("." if problem is None else ": " + problem)
                              + " Try wording the description another way.", THIS_REQUEST)
            if _is_shape_error(reply):
                refusal = problem
                continue
            raise AiError(_cap(f"{name} couldn't make the picture ({status})")
                          + ("." if problem is None else ": " + problem), THIS_REQUEST)
        if status == 404:
            raise AiError(_cap(f"{name} doesn't know the picture model {model}. Type another in {_SETTINGS_PLACE}."))
        raise _failure(name, model, status, problem)
    raise AiError(_cap(f"{name} refused to make the picture") + ("." if refusal is None else ": " + refusal),
                  THIS_REQUEST)
