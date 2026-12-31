"""The coloured PowerShell prompt line and the one Windows setting it needs: the explanation, in one place.

The Windows Terminal part of a theme also gives PowerShell a prompt line in the theme's colours. That line lives
in PowerShell's own start-up script (its "profile"), and Windows only lets PowerShell run that script when its
"execution policy" allows scripts. Where it does not, Setup-Theme.ps1 leaves the prompt line out (the Terminal's
colours are applied all the same), and `Setup-Theme.ps1 -Check` says so beforehand in the Terminal row's
`promptBlocked` ("Windows PowerShell", "PowerShell 7" or both; empty when nothing is in the way).

    words(blocked, after_apply)          the explanation, as paragraphs of plain English
    add_explanation(window, parent, blocked, after_apply)   puts it, the command in a box that can be selected,
                                         and a Copy button into a ui_kit.Window (the result window uses this too)
    PromptHelpWindow(parent, colours, blocked).show()       the small window behind "see how" in the main window

THE APP NEVER CHANGES THE SETTING ITSELF: it shows the command, and the user runs it or does not.
"""
import re
import tkinter as tk
from tkinter import ttk

import ui_kit

COMMAND = "Set-ExecutionPolicy -Scope CurrentUser RemoteSigned"
ROW_NOTE = "The coloured prompt line needs one setting: see how"


def blocked_in_log(text):
    """Where the prompt line was left out, from Setup-Theme.ps1's output ("" when it was not)."""
    m = re.search(r"Prompt line not set for (.+?): PowerShell", text)
    return m.group(1).strip() if m else ""


def words(blocked, after_apply=False):
    """[paragraphs before the command], [paragraphs after it]"""
    where = blocked or "PowerShell"
    if after_apply:
        first = (f"The Windows Terminal colours were applied. The coloured prompt line was left out for {where}, "
                 "because one Windows setting does not allow it yet. Nothing went wrong.")
    else:
        first = (f"The Windows Terminal colours work as they are. The theme can also give {where} a prompt line in "
                 "its colours, and that part needs one Windows setting first. Without it only the prompt line is "
                 "left out.")
    before = [first,
              "The setting is PowerShell's \u201cexecution policy\u201d. The prompt line lives in PowerShell's own start-up "
              "script, and Windows does not let PowerShell run any script, even your own, until you allow it. The "
              "value used here, RemoteSigned, allows scripts made on this PC and still refuses unsigned scripts "
              "downloaded from the internet. It applies to your Windows account only.",
              "Theme Mania does not change this for you. To allow it, open PowerShell and run this once:"]
    after = [("Then tick Windows Terminal and press Apply again." if after_apply else
              "Then come back here and press Refresh: the note on the Windows Terminal row goes away."),
             "To undo it later, run the same command with Undefined in place of RemoteSigned."]
    return before, after


def add_explanation(window, parent, blocked, after_apply=False, card=False):
    """Packs the explanation into `parent` (a frame of the ui_kit.Window `window`). Returns (the command box, the
    Copy button, the label that says "Copied.")."""
    c = window.c
    before, after = words(blocked, after_apply)
    for i, text in enumerate(before):
        window.label(parent, text, "text" if i == 0 else "dim", wrap=True, card=card).pack(fill="x", pady=(0, 8))
    row = tk.Frame(parent, bg=c["panel" if card else "bg"])
    row.pack(fill="x", pady=(0, 10))
    box = tk.Text(row, height=1, wrap="none", font=("Cascadia Mono", 10), relief="flat", borderwidth=8,
                  bg=c["bg" if card else "panel"], fg=c["accentHi"], insertbackground=c["text"],
                  selectbackground=c["accent"], selectforeground=c["bg"], highlightthickness=1,
                  highlightbackground=c["line"], highlightcolor=c["accent"])
    box.insert("1.0", COMMAND)
    # read-only, but it can be selected and copied
    box.bind("<Key>", lambda e: None if (e.state & 0x4 and e.keysym.lower() in ("c", "a")) or e.keysym in (
        "Left", "Right", "Home", "End") else "break")
    box.bind("<Control-a>", lambda e: (box.tag_add("sel", "1.0", "end-1c"), "break")[1])
    copied = window.label(row, "", "hint", card=card)

    def copy():
        window.win.clipboard_clear()
        window.win.clipboard_append(COMMAND)
        window.say(copied, "Copied.", "ok")
    button = ttk.Button(row, text="Copy", style="Small.TButton", command=copy)
    button.pack(side="right", padx=(8, 0))
    copied.pack(side="right", padx=(8, 0))
    box.pack(side="left", fill="x", expand=True)
    for text in after:
        window.label(parent, text, "dim", wrap=True, card=card).pack(fill="x", pady=(0, 6))
    return box, button, copied


class PromptHelpWindow(ui_kit.Window):
    def __init__(self, parent, colours, blocked):
        super().__init__(parent, colours, "The coloured prompt line", (640, 470), (520, 420))
        pad = self.frame(self.win)
        pad.pack(fill="both", expand=True, padx=24, pady=(18, 16))
        self.label(pad, "The coloured prompt line", "title").pack(anchor="w", pady=(0, 8))
        buttons = self.frame(pad)
        buttons.pack(side="bottom", fill="x", pady=(8, 0))
        self.close_btn = ttk.Button(buttons, text="Close", style="Main.TButton", command=self.close)
        self.close_btn.pack(side="right")
        self.box, self.copy_btn, self.copied = add_explanation(self, pad, blocked)
