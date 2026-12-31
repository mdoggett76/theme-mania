"""What an Apply ended with: read from Setup-Theme.ps1's output, and shown in a window.

    read_log(text)      -> Outcome: each part's result (done, by hand, skipped, failed) and the steps left to do
    ResultWindow(parent, colours, name, outcome, ...).show()

Setup-Theme.ps1 ends with a summary table (Part, Status, Note) and, under "Still to do by hand:", numbered steps.
A part whose status is "by hand" has NOT failed: it has put its files ready, and the program concerned (Google
Chrome, for one) only takes a theme from inside the program. The window says so in those words and shows the
steps in a box they can be selected in and copied from (Copy the steps puts them all on the clipboard); a step
can be several lines long.
"""
import re
import tkinter as tk
from collections import namedtuple
from tkinter import ttk

import ui_kit

STATUSES = ("would apply", "by hand", "skipped", "failed", "done")
Outcome = namedtuple("Outcome", "results failed by_hand steps prompt_blocked", defaults=("",))
#: results: [(part, status, note)]; failed, by_hand: part names; steps: the "Still to do by hand" items, in order;
#: prompt_blocked: where the coloured prompt line was left out for want of a Windows setting (prompt_ui.py), or ""


def read_log(text):
    """The outcome of a run, from everything Setup-Theme.ps1 printed (the main window's log)."""
    lines = text.splitlines()
    results, steps = [], []
    start = next((i for i, l in enumerate(lines) if "= Summary =" in l), None)
    if start is not None:
        row = re.compile(r"^(\S+)\s+(%s)\b\s*(.*)$" % "|".join(STATUSES), re.I)
        for l in lines[start + 1:]:
            if l.startswith(("Still to do by hand:", "Nothing to do by hand.")):
                break
            m = row.match(l)
            if m and m.group(1) not in ("Part", "----"):
                results.append([m.group(1), m.group(2).lower(), m.group(3).strip()])
            elif results and l.startswith(" ") and l.strip():          # a long note, wrapped by the table
                results[-1][2] = (results[-1][2] + " " + l.strip()).strip()
    try:
        i = lines.index("Still to do by hand:")
    except ValueError:
        i = None
    if i is not None:
        for l in lines[i + 1:]:
            if not l.strip() or l.startswith(("Good to know:", "Log and backups:")):
                break
            m = re.match(r"^\s+\d+\.\s+(.*)$", l)
            if m:
                steps.append(m.group(1).rstrip())
            elif steps:                                                # a step of several lines
                steps[-1] += "\n" + l.strip()
    results = [tuple(r) for r in results]
    import prompt_ui
    return Outcome(results, [p for p, s, _n in results if s == "failed"], [p for p, s, _n in results if s == "by hand"], steps,
                   prompt_ui.blocked_in_log(text))


def steps_text(steps):
    return "\n\n".join(f"{n}. {s}" for n, s in enumerate(steps, 1))


def headline(name, ok, outcome, missed=()):
    """(the sentence at the top of the window, is it good news)"""
    if not ok or outcome.failed or missed:
        return f"{name} finished with problems.", False
    n = len(outcome.steps)
    if n:
        return f"{name} has been applied. {'One thing is' if n == 1 else f'{n} things are'} left for you to do.", True
    return f"{name} has been applied.", True


class ResultWindow(ui_kit.Window):
    def __init__(self, parent, colours, name, outcome, ok=True, missed=(), labels=None):
        """labels: {part: the name the main window's list gives it}, so the window uses the same words."""
        tall = 250 + (260 if outcome.steps else 0) + (40 if outcome.failed or missed else 0) + (
            370 if outcome.prompt_blocked else 0)
        super().__init__(parent, colours, "Theme Mania", (700, tall), (560, 240))
        self.outcome = outcome
        labels = labels or {}
        said = lambda parts: ", ".join(labels.get(p, p) for p in parts)      # noqa: E731
        w, c = self.win, self.c
        pad = self.frame(w)
        pad.pack(fill="both", expand=True, padx=24, pady=(18, 16))
        words, good = headline(name, ok, outcome, missed)
        self.head = self.label(pad, words, "title" if good else "warn", wrap=True)
        if not good:
            self.head.configure(font=(ui_kit.FONT + " Semibold", 15))
        self.head.pack(fill="x")
        buttons = self.frame(pad)
        buttons.pack(side="bottom", fill="x", pady=(12, 0))
        self.ok_btn = ttk.Button(buttons, text="OK", style="Main.TButton", command=self.close)
        self.ok_btn.pack(side="right")
        self.copy_btn = None
        self.copied = self.label(buttons, "", "hint")
        if outcome.steps:
            self.copy_btn = ttk.Button(buttons, text="Copy the steps", command=self.copy)
            self.copy_btn.pack(side="right", padx=(0, 8))
            self.copied.pack(side="right", padx=(0, 12))
        self.label(pad, "The full details are in the log in the main window.", "hint").pack(side="bottom", anchor="w", pady=(8, 0))
        done = [p for p, s, _n in outcome.results if s == "done"]
        skipped = [p for p, s, _n in outcome.results if s == "skipped"]
        if outcome.failed:
            self.label(pad, f"Did not work: {said(outcome.failed)}.", "warn", wrap=True).pack(fill="x", pady=(8, 0))
        if missed:
            self.label(pad, "Could not download: " + "; ".join(missed) + ". Check the internet connection, then tick "
                            "just those items and Apply again.", "warn", wrap=True).pack(fill="x", pady=(8, 0))
        if done:
            self.label(pad, f"Done: {said(done)}.", "text", wrap=True).pack(fill="x", pady=(8, 0))
        if skipped:
            self.label(pad, f"Left out: {said(skipped)}.", "dim", wrap=True).pack(fill="x", pady=(4, 0))
        self.prompt_box = self.prompt_copy = None
        if outcome.prompt_blocked:                       # the same explanation the main window gives before an Apply
            import prompt_ui
            self.label(pad, "The coloured prompt line", "head").pack(anchor="w", pady=(14, 4))
            self.prompt_box, self.prompt_copy, self.prompt_copied = prompt_ui.add_explanation(
                self, pad, outcome.prompt_blocked, after_apply=True)
        self.box = None
        if outcome.steps:
            self.label(pad, "To finish by hand", "head").pack(anchor="w", pady=(14, 2))
            if outcome.by_hand:
                names = [labels.get(p, p) for p in outcome.by_hand]
                both = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
                why = (f"{both} only take{'s' if len(names) == 1 else ''} a theme from "
                       "inside the program. Nothing went wrong: the files are ready, and these are the steps.")
            else:
                why = "Nothing went wrong: these are the steps only you can do."
            self.label(pad, why, "dim", wrap=True).pack(fill="x", pady=(0, 6))
            holder = self.frame(pad)
            holder.pack(fill="both", expand=True)
            bar = ttk.Scrollbar(holder, orient="vertical")
            self.box = self.text(holder, height=8, yscrollcommand=bar.set)
            bar.configure(command=self.box.yview)
            bar.pack(side="right", fill="y")
            self.box.pack(side="left", fill="both", expand=True)
            self.box.insert("1.0", steps_text(outcome.steps))
            # read-only, but the text can still be selected and copied (Ctrl+C, Ctrl+A)
            self.box.bind("<Key>", lambda e: None if (e.state & 0x4 and e.keysym.lower() in ("c", "a")) or e.keysym in (
                "Left", "Right", "Up", "Down", "Prior", "Next", "Home", "End") else "break")
            self.box.bind("<Control-a>", lambda e: (self.box.tag_add("sel", "1.0", "end-1c"), "break")[1])
        w.bind("<Return>", lambda e: self.close())

    def copy(self):
        self.win.clipboard_clear()
        self.win.clipboard_append(steps_text(self.outcome.steps))
        self.say(self.copied, "Copied.", "ok")
