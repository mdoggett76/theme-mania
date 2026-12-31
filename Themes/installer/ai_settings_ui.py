"""Settings > AI Engine: the window where the user chooses which AI the theme creator uses.

It follows the "AI Engine" tab of the sister app Retro Mania (Views/SettingsWindow.axaml): the same choice of
engines in the same words, then a card for the chosen one with its address (another service only), API key,
model, "Find models" and "Check login details". Theme Mania has ONE engine: there is no separate engine for
pictures, so the picture model and quality are shown only when the chosen engine is OpenAI or Google Gemini.

    AiSettingsWindow(parent, colours).show()        colours: the dict theme_mania.App.paint keeps

Nothing is saved until the window closes (OK, Escape or the X all save, as in Retro Mania). Every call to a
service runs on a worker thread; what it says, or the plain-English reason it failed (AiError.message), is shown
beside the button. Keys are shown masked and are never printed.
"""
import datetime
import tkinter as tk
import webbrowser
from tkinter import ttk

import ui_kit

OLLAMA_PAGE = "https://ollama.com/download"
QUALITIES = ("low", "medium", "high", "xhigh", "max", "auto")
INTRO = ("The theme creator uses an AI for two jobs: proposing a theme's colours from your description, and "
         "painting a wallpaper. Every engine can propose colours. Only OpenAI and Google Gemini make pictures; "
         "Claude, Ollama and the others write text only.")
USAGE_HINT = ("Counted by Theme Mania: each request, each picture, and the tokens the service says it read and wrote. "
              "Tokens are what paid services charge for; the price depends on the model, so the cost itself is on "
              "your account page with the service. Ollama runs on this PC and costs nothing.")
FOOTER = ("Use is billed by the service to your account with it. The key is stored encrypted for your Windows "
          "account. What you type for the AI is sent to the service; nothing else on this PC is.")
OLLAMA_NOT_RUNNING = ("Ollama isn't running on this PC. Start Ollama, then press Check again. If it isn't "
                      "installed yet, press Get Ollama… for its download page, install it, and come back here. Retro Mania can "
                      "also install it for all the Mania programs, in its Settings > AI Engine.")


def service_title(provider):
    return "ANOTHER SERVICE" if provider.id == "custom" else provider.name.upper()


def capital(text):
    return text[:1].upper() + text[1:]


class AiSettingsWindow(ui_kit.Window):
    def __init__(self, parent, colours, settings=None, ai=None, open_url=None, on_close=None):
        if ai is None:
            import ai_engine as ai
        self.ai = ai
        self.settings = settings or ai.default_settings()
        self.open_url = open_url or webbrowser.open
        self.on_close = on_close
        super().__init__(parent, colours, "Settings: AI Engine", (800, 860), (620, 480))
        self.engine = tk.StringVar(value=self.settings.engine)
        self.quality = tk.StringVar(value=self.settings.image_quality)
        self._quality_was = self.quality.get()
        self.fields = {}                 # service -> what is typed: key, model, address, image_model
        self.loaded = {}                 # the same, as it was read from the settings file
        self.found = {}                  # service -> the models it listed
        self.busy = False
        self.shown = None                # the service whose card is showing
        self.vars = {}
        self.widgets = {}
        self._build()
        self._show_card()
        self.refresh_usage()

    # -------------------------------------------------- layout
    def _build(self):
        w, c = self.win, self.c
        bar = self.frame(w)
        bar.pack(side="bottom", fill="x", padx=18, pady=(8, 14))
        self.ok_btn = ttk.Button(bar, text="OK", style="Main.TButton", command=self.close, width=10)
        self.ok_btn.pack(side="right")
        self.label(bar, "Saved when this window closes. Retro Mania uses the same engine, models and keys.", "hint").pack(side="left")
        scroll = ui_kit.ScrollFrame(w, c["bg"])
        scroll.pack(fill="both", expand=True, padx=(18, 6), pady=(14, 0))
        body = scroll.body
        self.scroll = scroll

        self.label(body, "AI ENGINE", "head").pack(anchor="w", fill="x")
        self.label(body, INTRO, "dim", wrap=True).pack(fill="x", pady=(2, 8), padx=(0, 12))
        self.radios = {}
        for p in self.ai.PROVIDERS.values():
            rb = ttk.Radiobutton(body, text=p.choice, value=p.id, variable=self.engine, command=self._engine_changed)
            rb.pack(anchor="w")
            self.radios[p.id] = rb

        self.card = self.frame(body, card=True, padx=14, pady=12)
        self.card.pack(fill="x", pady=(12, 0), padx=(0, 12))

        use = self.frame(body, card=True, padx=14, pady=12)
        use.pack(fill="x", pady=(12, 0), padx=(0, 12))
        self.usage_head = self.label(use, "", "head")
        self.usage_head.pack(anchor="w", fill="x")
        self.usage_text = self.label(use, "", "text", wrap=True)
        self.usage_text.pack(fill="x", pady=(4, 6))
        self.label(use, USAGE_HINT, "hint", wrap=True).pack(fill="x")

        self.label(body, FOOTER, "hint", wrap=True).pack(fill="x", pady=(12, 10), padx=(0, 12))
        w.bind("<Return>", self._enter)

    def _enter(self, e):
        if isinstance(e.widget, (ttk.Button, ttk.Combobox, tk.Text)):
            return None                  # Enter presses the button, or picks in the list, that has the keyboard
        self.close()
        return "break"

    # -------------------------------------------------- what is typed for each service
    def _fields(self, service):
        if service not in self.fields:
            s = self.settings
            got = dict(key=s.get_key(service) or "", model=s.get_model(service), address=s.get_address(service),
                       image_model=s.get_image_model(service) if service in self.ai.IMAGE_MODELS else "")
            self.fields[service] = got
            self.loaded[service] = dict(got)
        return self.fields[service]

    def _collect(self):
        """keeps what is typed in the card that is showing"""
        if self.shown:
            f = self._fields(self.shown)
            for name, var in self.vars.items():
                f[name] = var.get().strip()

    def config(self, service=None):
        """the typed values of a service as an EngineConfig (for the checks, before anything is saved)"""
        self._collect()
        service = service or self.engine.get()
        f = self._fields(service)
        return self.ai.EngineConfig(service=service, key=f["key"] or None, model=f["model"], address=f["address"],
                                    image_model=f["image_model"], image_quality=self.quality.get().strip())

    # -------------------------------------------------- the chosen engine's card
    def _engine_changed(self):
        self._collect()
        self._show_card()

    def _row(self, r, name, widget_maker, button=None):
        card = self.card
        self.label(card, name, "dim").grid(row=r, column=0, sticky="w", padx=(0, 12), pady=4)
        wid = widget_maker(card)
        wid.grid(row=r, column=1, columnspan=1 if button else 2, sticky="ew", pady=4)
        if button:
            button.grid(row=r, column=2, sticky="e", padx=(12, 0), pady=4)
        return wid

    def _show_card(self):
        for child in self.card.winfo_children():
            child.destroy()
        ai, card = self.ai, self.card
        service = self.engine.get()
        p = ai.PROVIDERS[service]
        f = self._fields(service)
        self.shown = service
        self.vars = {}
        self.widgets = {}
        card.columnconfigure(1, weight=1)
        r = 0
        self.label(card, service_title(p), "head").grid(row=r, column=0, columnspan=3, sticky="ew")
        r += 1

        def entry(name, **kw):
            self.vars[name] = tk.StringVar(value=f[name])
            return lambda parent: ttk.Entry(parent, textvariable=self.vars[name], style="Card.TEntry", **kw)

        def model_box(values):
            self.vars["model"] = tk.StringVar(value=f["model"])
            self.vars["model"].trace_add("write", lambda *a: self._model_note())

            def make(parent):
                box = ttk.Combobox(parent, textvariable=self.vars["model"], values=values, style="Card.TCombobox")
                self.widgets["model"] = box
                return box
            return make

        if service == "ollama":
            names = [m for m, _note in ai.OLLAMA_MODELS]
            self._row(r, "Model", model_box(names + [m for m in self.found.get(service, []) if m not in names]))
            r += 1
        else:
            self.label(card, p.hint, "hint", wrap=True).grid(row=r, column=0, columnspan=3, sticky="ew", pady=(2, 6))
            r += 1
            if service == "custom":
                self._row(r, "Address", entry("address"))
                r += 1
            key_btn = None
            if p.key_page:
                key_btn = ttk.Button(card, text="Get a key…", command=lambda: self.open_url(p.key_page))
            self.widgets["key"] = self._row(r, "API key", entry("key", show="\u25cf"), key_btn)
            r += 1
            listed = self.found.get(service) or ([m for m, _n in ai.CLAUDE_MODELS] if service == "claude" else [])
            self.widgets["find"] = ttk.Button(card, text="Find models", command=self.find_models)
            self._row(r, "Model", model_box(([f["model"]] if f["model"] and f["model"] not in listed else []) + listed),
                      self.widgets["find"])
            r += 1
        self.note = self.label(card, "", "dim", wrap=True)
        self.note.grid(row=r, column=0, columnspan=3, sticky="ew")
        r += 1

        row = self.frame(card, card=True)
        row.grid(row=r, column=0, columnspan=3, sticky="ew", pady=(6, 2))
        r += 1
        if service == "ollama":
            self.widgets["check"] = ttk.Button(row, text="Check again", command=self.check_ollama)
            self.widgets["check"].pack(side="left")
            ttk.Button(row, text="Get Ollama…", command=lambda: self.open_url(OLLAMA_PAGE)).pack(side="left", padx=(10, 0))
            self.status = self.label(card, "", "dim", wrap=True)
            self.status.grid(row=r, column=0, columnspan=3, sticky="ew", pady=(6, 2))
            r += 1
            self.label(card, p.hint, "hint", wrap=True).grid(row=r, column=0, columnspan=3, sticky="ew", pady=(6, 0))
            r += 1
        else:
            self.widgets["check"] = ttk.Button(row, text="Check login details", command=self.check_login)
            self.widgets["check"].pack(side="left")
            self.status = self.label(row, "", "dim", wrap=True)
            self.status.pack(side="left", fill="x", expand=True, padx=(12, 0))

        if service in ai.IMAGE_MODELS:
            tk.Frame(card, bg=self.c["line"], height=1).grid(row=r, column=0, columnspan=3, sticky="ew", pady=(10, 8))
            r += 1
            self._row(r, "Picture model", entry("image_model"))
            r += 1
            if service == "openai":
                box = self._row(r, "Picture quality", lambda parent: ttk.Combobox(
                    parent, textvariable=self.quality, values=QUALITIES, state="readonly", width=12,
                    style="Card.TCombobox"))
                box.grid_configure(sticky="w")
                r += 1
            self.label(card, f"Paints the wallpaper in the theme creator. Each picture is paid for from your account "
                             f"with {p.name}." + (" Higher quality costs more and takes longer."
                                                  if service == "openai" else ""),
                       "hint", wrap=True).grid(row=r, column=0, columnspan=3, sticky="ew", pady=(2, 0))
        else:
            self.label(card, "Theme Mania asks only OpenAI and Google Gemini for pictures, so with another service the "
                             "theme creator will not offer to paint a wallpaper." if service == "custom" else
                       capital(f"{p.name} writes text only, so the theme creator will not offer to paint a "
                               f"wallpaper. Choose OpenAI or Google Gemini to have that."),
                       "hint", wrap=True).grid(row=r, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        self._model_note()
        self._set_busy(self.busy)
        if service == "ollama":
            if self.busy:
                self.say(self.status, "Press Check again to look for Ollama on this PC.")
            else:
                self.check_ollama()

    def _model_note(self):
        model = self.vars["model"].get().strip() if "model" in self.vars else ""
        notes = dict(self.ai.OLLAMA_MODELS if self.shown == "ollama" else self.ai.CLAUDE_MODELS if self.shown == "claude" else ())
        try:
            self.note.configure(text=notes.get(model, ""))
            if notes.get(model):
                self.note.grid()
            else:
                self.note.grid_remove()
        except tk.TclError:
            pass

    def _set_busy(self, busy):
        self.busy = busy
        for name in ("check", "find"):
            if name in self.widgets:
                self.widgets[name].state(["disabled"] if busy else ["!disabled"])

    # -------------------------------------------------- talking to the services (worker threads)
    def _ask(self, waiting, work, done):
        """shows `waiting`, runs work() off the Tk thread, then done(result); a failure shows its plain message"""
        if self.busy:
            return
        service = self.shown
        self._set_busy(True)
        self.say(self.status, waiting, "dim")

        def finish(result):
            self._set_busy(False)
            self.refresh_usage()
            if self.shown == service:        # the user may have chosen another engine meanwhile
                done(result)

        def failed(e):
            self._set_busy(False)
            self.refresh_usage()
            if self.shown == service:
                self.say(self.status, e.message if isinstance(e, self.ai.AiError) else f"Something went wrong: {e}", "warn")
        self.run(work, finish, failed)

    def _ready(self, need_model):
        """says what is still missing before a service can be asked; True when nothing is"""
        cfg = self.config()
        p = cfg.provider
        missing = None
        if cfg.service == "custom" and not cfg.address:
            missing = "Type the service's address first. It usually ends in /v1."
        elif p.needs_key and not cfg.key:
            missing = "Paste your API key first. Get a key… opens the page where you make one."
        elif need_model and not cfg.model and cfg.service != "claude":
            missing = "Choose a model first: press Find models, then pick one from the Model box."
        if missing:
            self.say(self.status, missing, "warn")
        return cfg if not missing else None

    def find_models(self):
        cfg = self._ready(need_model=False)
        if not cfg:
            return

        def done(models):
            models = list(models)
            self.found[cfg.service] = models
            chosen = self.vars["model"].get().strip()
            self.widgets["model"].configure(values=([chosen] if chosen and chosen not in models else []) + models)
            if not chosen and len(models) == 1:
                self.vars["model"].set(models[0])
            self.say(self.status, "It listed no models, so there is nothing to choose from here. You can still type "
                                  "a model's name." if not models
                     else f"\u2713 One model found: {models[0]}." if len(models) == 1
                     else f"\u2713 {len(models):,} models found. Pick one from the Model box.",
                     "ok" if models else "warn")
        self._ask("Asking for its models…", lambda: self.ai.list_models(config=cfg, settings=self.settings), done)

    def check_login(self):
        cfg = self._ready(need_model=True)
        if not cfg:
            return
        self._ask("Asking it for a test answer…", lambda: self.ai.check_login(config=cfg, settings=self.settings),
                  lambda line: self.say(self.status, "\u2713 " + str(line), "ok"))

    def check_ollama(self):
        cfg = self.config("ollama")
        model = cfg.model or self.ai.DEFAULT_OLLAMA_MODEL

        def work():
            try:
                return self.ai.list_models(config=cfg, settings=self.settings)
            except self.ai.AiError:
                return None

        def done(have):
            if have is None:
                self.say(self.status, OLLAMA_NOT_RUNNING, "warn")
                return
            self.found["ollama"] = list(have)
            names = [m for m, _note in self.ai.OLLAMA_MODELS]
            self.widgets["model"].configure(values=names + [m for m in have if m not in names
                                                             and m.removesuffix(":latest") not in names])
            if model in have or model + ":latest" in have:
                self.say(self.status, f"\u2713 Ollama is running and has {model}.", "ok")
            else:
                self.say(self.status, f"Ollama is running but doesn't have {model} yet. To download it, use "
                                      f"Retro Mania's Settings > AI Engine, or type \"ollama pull {model}\" in a "
                                      f"PowerShell window if you installed Ollama yourself. Then press Check again.", "warn")
        self._ask("Looking for Ollama on this PC…", work, done)

    # -------------------------------------------------- this month's use
    def refresh_usage(self):
        try:
            lines = self.settings.describe_usage()
        except Exception:  # noqa: BLE001
            lines = []
        self.usage_head.configure(text="AI USE IN " + datetime.date.today().strftime("%B %Y").upper())
        self.usage_text.configure(text="\n".join(lines) if lines else "The AI hasn't been used yet this month.")

    # -------------------------------------------------- saving (when the window closes)
    def save(self):
        """Writes what changed: each service's details, the picture quality and the chosen engine."""
        self._collect()
        s, ai = self.settings, self.ai
        for service, f in self.fields.items():
            was = self.loaded[service]
            if f["key"] != was["key"]:
                s.set_key(service, f["key"])
            if f["model"] != was["model"]:
                s.set_model(service, f["model"])
            if f["address"] != was["address"]:
                s.set_address(service, f["address"])
            if service in ai.IMAGE_MODELS and f["image_model"] != was["image_model"]:
                s.set_image_model(service, f["image_model"])
            self.loaded[service] = dict(f)
        if self.quality.get().strip() != self._quality_was:
            s.image_quality = self.quality.get().strip()
            self._quality_was = self.quality.get().strip()
        if self.engine.get() != s.engine:
            s.engine = self.engine.get()

    def close(self):
        if self.closed:
            return
        try:
            self.save()
        except Exception as e:  # noqa: BLE001
            if not ui_kit.QUIET:
                from tkinter import messagebox
                messagebox.showwarning("Theme Mania", f"The AI settings could not be saved:\n\n{e}", parent=self.win)
        super().close()
        if self.on_close:
            self.on_close()
