"""The look and plumbing shared by Theme Mania's extra windows (AI Engine settings and the theme creator).

The main window repaints itself in the selected theme's colours (theme_mania.App.paint). These windows take the
same colours (the dict App.paint keeps in App.colours) so that they match it:

    restyle(style, colours)      the ttk styles the extra windows use, on top of the ones App.paint sets
    Window                       a Toplevel in those colours, with a queue for results from worker threads:
                                 run(work, done, failed) does `work` off the Tk thread and calls back on it
    ScrollFrame                  a frame that scrolls when the window is too short for it

Tk is only ever touched from the Tk thread: worker threads hand their results over through Window.post().
"""
import queue
import threading
import tkinter as tk
from tkinter import ttk

FONT = "Segoe UI"
# the Glacial theme's colours, for when no theme's colours are given
FALLBACK = dict(bg="#070b11", panel="#0c131d", raised="#1d2b3d", line="#405874", accent="#56cef6",
                accentHi="#a0e8ff", text="#f2f8ff", dim="#a6b6c8", warn="#ffba3c", alert="#ff6b6b")

#: Set by the tests: windows are then made without a frame, fully transparent and behind every other window, so
#: that the person using the PC neither sees them nor loses the keyboard to them (they are still drawn, so the
#: tests can photograph them).
QUIET = False


def restyle(style, c):
    """The ttk styles for entries, radio buttons, sliders and the rest, in the colours `c`."""
    bg, panel, raised, line = c["bg"], c["panel"], c["raised"], c["line"]
    acc, acch, text, dim = c["accent"], c["accentHi"], c["text"], c["dim"]
    off = _blend(dim, bg, 0.5)           # the text of a control that is switched off: clearly fainter
    if style.theme_use() != "clam":      # the one ttk theme that takes colours (the main window uses it too)
        style.theme_use("clam")
    style.configure("TButton", background=raised, foreground=text, bordercolor=line, focuscolor=acc, padding=(14, 6))
    style.map("TButton", background=[("active", acc), ("disabled", bg)], foreground=[("active", bg), ("disabled", off)],
              bordercolor=[("disabled", raised)])
    style.configure("Small.TButton", background=raised, foreground=text, bordercolor=line, focuscolor=acc, padding=(10, 3))
    style.map("Small.TButton", background=[("active", acc), ("disabled", bg)],
              foreground=[("active", bg), ("disabled", off)], bordercolor=[("disabled", raised)])
    style.configure("Main.TButton", background=acc, foreground=bg, bordercolor=acch, focuscolor=bg, padding=(14, 6))
    style.map("Main.TButton", background=[("active", acch), ("disabled", bg)],
              foreground=[("active", bg), ("disabled", off)], bordercolor=[("disabled", raised)])
    style.configure("TEntry", fieldbackground=panel, foreground=text, insertcolor=text, bordercolor=line,
                    lightcolor=panel, darkcolor=panel, selectbackground=acc, selectforeground=bg, padding=4)
    style.map("TEntry", fieldbackground=[("disabled", bg), ("readonly", bg)], foreground=[("disabled", dim)],
              bordercolor=[("focus", acc)])
    style.configure("Card.TEntry", fieldbackground=bg, lightcolor=bg, darkcolor=bg)
    style.configure("TCombobox", fieldbackground=panel, background=raised, foreground=text, arrowcolor=acch,
                    bordercolor=line, lightcolor=panel, darkcolor=panel, insertcolor=text, selectbackground=acc,
                    selectforeground=bg, padding=4)
    style.map("TCombobox", fieldbackground=[("readonly", panel), ("disabled", bg)],
              foreground=[("readonly", text), ("disabled", dim)], selectbackground=[("readonly", panel)],
              selectforeground=[("readonly", text)], bordercolor=[("focus", acc)])
    style.configure("Card.TCombobox", fieldbackground=bg, lightcolor=bg, darkcolor=bg)
    style.map("Card.TCombobox", fieldbackground=[("readonly", bg), ("disabled", panel)],
              selectbackground=[("readonly", bg)])
    style.configure("TSpinbox", fieldbackground=panel, background=raised, foreground=text, arrowcolor=acch,
                    bordercolor=line, lightcolor=panel, darkcolor=panel, insertcolor=text, selectbackground=acc,
                    selectforeground=bg, padding=4)
    for name, back in (("TCheckbutton", bg), ("TRadiobutton", bg), ("Card.TCheckbutton", panel),
                       ("Card.TRadiobutton", panel)):
        style.configure(name, background=back, foreground=text, indicatorbackground=panel if back == bg else bg,
                        indicatorforeground=acch, focuscolor=acc, padding=(2, 3))
        style.map(name, background=[("active", back)], foreground=[("disabled", off)],
                  indicatorbackground=[("disabled", back), ("selected", acc)])
    style.configure("Horizontal.TScale", background=raised, troughcolor=panel, bordercolor=line, lightcolor=raised,
                    darkcolor=raised)
    style.map("Horizontal.TScale", background=[("active", acc)])
    style.configure("Horizontal.TProgressbar", background=acc, troughcolor=panel, bordercolor=line, lightcolor=acc,
                    darkcolor=acc)
    style.configure("Vertical.TScrollbar", background=raised, troughcolor=panel, bordercolor=panel, arrowcolor=text,
                    lightcolor=raised, darkcolor=raised)
    style.map("Vertical.TScrollbar", background=[("active", acc), ("disabled", panel)])


def _blend(a, b, t):
    """two '#rrggbb' colours mixed: t = 0 gives a, 1 gives b"""
    pa, pb = (tuple(int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for c in (a, b))
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(pa, pb))


class Window:
    """A Toplevel in the theme's colours. Subclasses build their widgets into self.win."""

    def __init__(self, parent, colours, title, size, minsize):
        self.parent = parent
        self.c = dict(FALLBACK, **(colours or {}))
        self.win = w = tk.Toplevel(parent)
        if QUIET:
            w.overrideredirect(True)
            w.attributes("-alpha", 0.0)
        else:
            w.withdraw()                 # shown by show(), once it is built
        w.title(title)
        w.configure(bg=self.c["bg"])
        w.minsize(*minsize)
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        width, height = min(size[0], sw - 60), min(size[1], sh - 110)
        if QUIET:
            x, y = 40, 40
        else:
            try:
                top = parent.winfo_toplevel()
                seen = top.winfo_viewable()
                x = top.winfo_rootx() + (top.winfo_width() - width) // 2 if seen else (sw - width) // 2
                y = top.winfo_rooty() + (top.winfo_height() - height) // 3 if seen else (sh - height) // 3
            except tk.TclError:
                x, y = (sw - width) // 2, (sh - height) // 3
            x, y = max(10, min(x, sw - width - 10)), max(10, min(y, sh - height - 90))
        w.geometry(f"{width}x{height}+{x}+{y}")
        if QUIET:
            w.lower()
        try:
            icon = parent.winfo_toplevel().iconbitmap()
            if icon:
                w.iconbitmap(icon)
        except tk.TclError:
            pass
        self.style = ttk.Style(w)
        restyle(self.style, self.c)
        self.q = queue.Queue()
        self.jobs = 0                    # worker threads still running (the tests wait for 0)
        self.closed = False
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", lambda e: self.close())
        self._tick()

    # -------------------------------------------------- showing and closing
    def show(self, focus=None):
        """Puts the window on the screen in front of its parent, which waits behind it."""
        w = self.win
        if QUIET:
            return self
        try:
            if self.parent.winfo_toplevel().winfo_viewable():
                w.transient(self.parent.winfo_toplevel())
        except tk.TclError:
            pass
        w.deiconify()
        w.lift()
        try:
            w.grab_set()
        except tk.TclError:
            pass
        try:                             # the keyboard goes to the control the window chose while it was built
            (focus or w.focus_lastfor() or w).focus_set()
        except tk.TclError:
            w.focus_set()
        return self

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.win.grab_release()
        except tk.TclError:
            pass
        self.win.destroy()

    # -------------------------------------------------- worker threads
    def run(self, work, done=None, failed=None):
        """Runs work() on a worker thread, then done(result) or failed(exception) on the Tk thread."""
        self.jobs += 1

        def go():
            try:
                result = work()
            except BaseException as e:  # noqa: BLE001
                self.q.put((self._finish, (failed, e)))
            else:
                self.q.put((self._finish, (done, result)))
        threading.Thread(target=go, daemon=True).start()

    def _finish(self, then, value):
        self.jobs -= 1
        if then:
            then(value)

    def post(self, fn, *args):
        """From a worker thread: call fn(*args) on the Tk thread."""
        self.q.put((fn, args))

    def _tick(self):
        if self.closed:
            return
        self.pump()
        if not self.closed:
            self.win.after(50, self._tick)

    def pump(self):
        try:
            while not self.closed:
                fn, args = self.q.get_nowait()
                fn(*args)
        except queue.Empty:
            pass

    # -------------------------------------------------- widgets in the theme's colours
    def frame(self, parent, card=False, **kw):
        return tk.Frame(parent, bg=self.c["panel" if card else "bg"], **kw)

    def label(self, parent, text="", kind="text", wrap=False, card=None, **kw):
        """kind: text, dim, hint (small and dim), head (a section heading), title, ok, warn"""
        c = self.c
        if card is None:
            try:
                card = str(parent.cget("bg")).lower() == c["panel"].lower() and c["panel"].lower() != c["bg"].lower()
            except tk.TclError:
                card = False
        fg = {"text": c["text"], "dim": c["dim"], "hint": c["dim"], "head": c["accentHi"], "title": c["accentHi"],
              "ok": c["accentHi"], "warn": c["warn"]}[kind]
        font = {"hint": (FONT, 9), "head": (FONT + " Semibold", 10), "title": (FONT + " Semibold", 15)}.get(kind, (FONT, 10))
        lab = tk.Label(parent, text=text, bg=c["panel" if card else "bg"], fg=fg, font=font, anchor="w", justify="left", **kw)
        if wrap:
            wrap_to_width(lab)
        return lab

    def text(self, parent, height=3, card=False, **kw):
        c = self.c
        return tk.Text(parent, height=height, wrap="word", font=(FONT, 10), relief="flat", borderwidth=6,
                       bg=c["bg" if card else "panel"], fg=c["text"], insertbackground=c["text"],
                       selectbackground=c["accent"], selectforeground=c["bg"], highlightthickness=1,
                       highlightbackground=c["line"], highlightcolor=c["accent"], undo=True, **kw)

    def say(self, label, text, kind="dim"):
        """Sets a status label's words and colour (dim, ok, warn or text)."""
        c = self.c
        label.configure(text=text, fg={"dim": c["dim"], "ok": c["accentHi"], "warn": c["warn"], "text": c["text"]}[kind])


def wrap_to_width(label, margin=6):
    """Keeps a label's text wrapped to the width it is given (pack it with fill='x', or grid it sticky 'ew')."""
    def fit(e):
        want = max(60, e.width - margin)
        if abs(int(label.cget("wraplength") or 0) - want) > 2:
            label.configure(wraplength=want)
    label.bind("<Configure>", fit, add="+")


def text_tab_moves_on(widget):
    """In a multi-line box Tab normally types a tab; here it moves to the next control, as everywhere else."""
    def forward(e):
        e.widget.tk_focusNext().focus_set()
        return "break"

    def back(e):
        e.widget.tk_focusPrev().focus_set()
        return "break"
    widget.bind("<Tab>", forward)
    widget.bind("<Shift-Tab>", back)


class ScrollFrame(tk.Frame):
    """A frame whose contents (put them in .body) scroll up and down when they don't fit."""

    def __init__(self, parent, bg):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, borderwidth=0)
        self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._item = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=(0, 0, e.width, e.height)))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._item, width=e.width))
        self.bind_all("<MouseWheel>", _wheel)        # one handler for the app: it finds the frame under the pointer
        self._shown = False

    def _set(self, lo, hi):
        need = float(lo) > 0.0 or float(hi) < 1.0
        if need and not self._shown:
            self.bar.pack(side="right", fill="y")
        elif not need and self._shown:
            self.bar.pack_forget()
        self._shown = need
        self.bar.set(lo, hi)

    def wheel(self, delta):
        if self._shown:
            self.canvas.yview_scroll(-1 if delta > 0 else 1, "units")


def _wheel(e):
    """The mouse wheel scrolls the ScrollFrame the pointer is over (boxes that scroll themselves keep the wheel)."""
    try:
        w = e.widget.winfo_containing(e.x_root, e.y_root)
    except (tk.TclError, AttributeError, KeyError):
        return
    if isinstance(w, (tk.Text, ttk.Combobox, tk.Listbox)):
        return
    while w is not None:
        if isinstance(w, ScrollFrame):
            w.wheel(e.delta)
            return
        w = w.master
