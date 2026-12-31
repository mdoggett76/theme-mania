"""A picture of how a theme's Chrome, Firefox, VS Code and Notepad++ themes look, drawn from the built files only
(the manifests, the VS Code theme JSON, the Notepad++ XML) - so what is checked is what would be installed.

  python -I engine/app_preview.py [out folder]   ->  build/_v2/app_themes/<theme>.png   (THEME names the theme)

These are mock-ups: the layout is drawn here, only the colours come from the files.
"""
import json
import os
import re
import sys
import xml.dom.minidom

from PIL import Image, ImageDraw, ImageFont

ENGINE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(ENGINE)
SLUG = os.environ.get("THEME", "").strip().lower()
BUILD = os.path.join(LIB, "build", SLUG)
PW, PH, GAP = 940, 560, 20
FONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def font(size, mono=False, bold=False, italic=False):
    names = (["consolaz.ttf"] if bold and italic else ["consolab.ttf"] if bold else ["consolai.ttf"] if italic
             else ["consola.ttf"]) if mono else (["segoeuib.ttf"] if bold else ["segoeui.ttf"])
    for n in names + ["arial.ttf"]:
        try:
            return ImageFont.truetype(os.path.join(FONTS, n), size)
        except OSError:
            pass
    return ImageFont.load_default()


def col(v):
    if isinstance(v, (list, tuple)):
        return tuple(int(x) for x in v[:3])
    v = v.lstrip("#")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def over(bg, v):
    """A #RRGGBBAA colour laid over bg."""
    c = col(v)
    a = int(v[7:9], 16) / 255 if isinstance(v, str) and len(v) == 9 else 1.0
    return tuple(round(b + (x - b) * a) for b, x in zip(bg, c))


# ---------------------------------------------------------------- a small Python highlighter for the sample
CODE = '''# Count the words in a text file
import re
from pathlib import Path

LIMIT = 25


class Counter:
    """Counts words, most used first."""

    @staticmethod
    def count(path: Path, pattern=r"\\w+") -> dict:
        words = {}
        for word in re.findall(pattern, path.read_text()):
            words[word] = words.get(word, 0) + 1
        return words


top = sorted(Counter.count(Path("notes.txt")).items())[:LIMIT]
print(f"{len(top)} words, e.g. {top[0]!r}")  # done
'''
KEYWORDS = set("import from class def for in return if else not and or None True False pass with as while".split())
BUILTINS = set("dict print len sorted str int list staticmethod".split())
TOKEN = re.compile(r'''(?P<comment>\#.*)|(?P<doc>"""[\s\S]*?""")|(?P<str>[rfb]?"[^"\n]*"|[rfb]?'[^'\n]*')|(?P<dec>@\w+)'''
                   r'''|(?P<num>\b\d+\b)|(?P<name>[A-Za-z_]\w*)|(?P<op>[^\sA-Za-z_0-9])|(?P<ws>\s+)''')


def tokens():
    out, prev = [], ""
    for m in TOKEN.finditer(CODE):
        kind, text = m.lastgroup, m.group()
        if kind == "name":
            after = CODE[m.end():m.end() + 1]
            kind = ("kw" if text in KEYWORDS else "fn" if prev == "def" else "cls" if prev == "class" or text in ("Path", "Counter")
                    else "typ" if text in BUILTINS else "const" if text.isupper() else "call" if after == "(" else "txt")
            prev = text
        out.append((kind, text))
    return out


VS_SCOPE = dict(comment="comment", doc="string", str="string", dec="meta.decorator", num="constant.numeric",
                kw="keyword.control", fn="entity.name.function", cls="entity.name.class", typ="support.type",
                const="variable.other.constant", call="meta.function-call", txt="variable", op="punctuation")
NPP_STYLE = dict(comment="COMMENT LINE", doc="TRIPLE DOUBLE", str="STRING", dec="DECORATOR", num="NUMBER", kw="KEYWORDS",
                 fn="DEF NAME", cls="CLASS NAME", typ="BUILTINS", const="IDENTIFIER", call="IDENTIFIER", txt="IDENTIFIER",
                 op="OPERATOR")


def draw_code(d, x, y, colour_of, size=15, line_h=21, line_no=None, current=None, sel=None):
    """colour_of(kind) -> (rgb, bold, italic). line_no = (x, rgb, active rgb); current = (line, rgb, x0, x1);
    sel = (line, first char, last char, rgb)."""
    cw = d.textlength("M", font=font(size, True))
    line, cx = 0, x
    if current:
        d.rectangle((current[2], y + current[0] * line_h, current[3], y + (current[0] + 1) * line_h - 1), fill=current[1])
    if sel:
        d.rectangle((x + sel[1] * cw, y + sel[0] * line_h, x + sel[2] * cw, y + (sel[0] + 1) * line_h - 1), fill=sel[3])
    n = CODE.count("\n")
    if line_no:
        for i in range(n):
            active = current and i == current[0]
            d.text((line_no[0], y + i * line_h), f"{i + 1:>2}", font=font(size, True), fill=line_no[2] if active else line_no[1])
    for kind, text in tokens():
        rgb, bold, italic = colour_of(kind) if kind != "ws" else ((0, 0, 0), False, False)
        for part in re.split("(\n)", text):
            if part == "\n":
                line, cx = line + 1, x
            elif part:
                if kind != "ws":
                    d.text((cx, y + line * line_h), part, font=font(size, True, bold, italic), fill=rgb)
                cx += cw * len(part)
    return n * line_h


def caption(d, x, y, text, fill):
    d.text((x, y), text, font=font(13), fill=fill)


# ---------------------------------------------------------------- browsers
def browser(kind):
    img = Image.new("RGB", (PW, PH), (0, 0, 0))
    d = ImageDraw.Draw(img)
    if kind == "chrome":
        root = os.path.join(BUILD, "chrome_theme")
        t = json.load(open(os.path.join(root, "manifest.json"), encoding="utf-8"))["theme"]
        c = {k: col(v) for k, v in t["colors"].items()}
        frame, toolbar, tab_text, other_tab = c["frame"], c["toolbar"], c["tab_text"], c["tab_background_text"]
        toolbar_text, icons = c["toolbar_text"], c["toolbar_button_icon"]
        field, field_text, field_border = c["omnibox_background"], c["omnibox_text"], c["omnibox_background"]
        page, page_text, link = c["ntp_background"], c["ntp_text"], c["ntp_link"]
        tab_line = None
    else:
        t = json.load(open(os.path.join(BUILD, "firefox", "theme", "manifest.json"), encoding="utf-8"))["theme"]
        c = {k: col(v) for k, v in t["colors"].items()}
        css = open(os.path.join(BUILD, "firefox", "chrome", "theme-mania.css"), encoding="utf-8").read()
        for key, var in (("frame", "--lwt-accent-color"), ("toolbar", "--toolbar-background-color"),
                         ("toolbar_field", "--toolbar-field-background-color")):   # the CSS must say the same as the manifest
            m = re.search(re.escape(var) + r":\s*(#[0-9a-f]{6})", css)
            assert m and col(m.group(1)) == c[key], (var, key)
        frame, toolbar, tab_text, other_tab = c["frame"], c["toolbar"], c["tab_text"], c["tab_background_text"]
        toolbar_text, icons = c["toolbar_text"], c["icons"]
        field, field_text, field_border = c["toolbar_field"], c["toolbar_field_text"], c["toolbar_field_border_focus"]
        page, page_text, link = c["ntp_background"], c["ntp_text"], c["icons"]
        tab_line = c["tab_line"]
    # frame with tabs
    d.rectangle((0, 0, PW, 44), fill=frame)
    if kind == "chrome" and "theme_frame" in t.get("images", {}):
        f = Image.open(os.path.join(root, t["images"]["theme_frame"])).convert("RGB")
        img.paste(f.resize((PW, f.height)).crop((0, 0, PW, 44)), (0, 0))
    d.rounded_rectangle((10, 8, 250, 52), 9, fill=c.get("tab_selected", toolbar))
    if tab_line:
        d.rectangle((18, 8, 242, 9), fill=tab_line)
    d.text((26, 16), "Theme Mania - Home", font=font(14), fill=tab_text)
    d.text((228, 15), "x", font=font(14), fill=tab_text)
    d.text((276, 16), "Weather today", font=font(14), fill=other_tab)
    d.text((440, 16), "Inbox (3)", font=font(14), fill=other_tab)
    d.text((540, 12), "+", font=font(18), fill=other_tab)
    for i, s in enumerate("– □ ×"):
        d.text((PW - 110 + i * 36, 12), s, font=font(15), fill=other_tab)
    # toolbar
    d.rectangle((0, 44, PW, 88), fill=toolbar)
    for i in range(3):
        d.ellipse((16 + i * 34, 56, 36 + i * 34, 76), outline=icons, width=2)
    d.rounded_rectangle((124, 51, PW - 110, 81), 15, fill=field, outline=field_border)
    d.text((142, 57), "thememania.example/home", font=font(14), fill=field_text)
    for i in range(2):
        d.ellipse((PW - 92 + i * 36, 56, PW - 72 + i * 36, 76), outline=icons, width=2)
    # bookmarks bar
    d.rectangle((0, 88, PW, 116), fill=toolbar)
    for i, s in enumerate(("News", "Mail", "Maps", "Music", "Projects")):
        d.text((18 + i * 86, 93), s, font=font(13), fill=c.get("bookmark_text", toolbar_text))
    sep = c.get("toolbar_bottom_separator")
    if sep:
        d.line((0, 116, PW, 116), fill=sep)
    # page
    d.rectangle((0, 117, PW, PH), fill=page)
    if kind == "chrome" and "theme_ntp_background" in t.get("images", {}):
        p = Image.open(os.path.join(root, t["images"]["theme_ntp_background"])).convert("RGB")
        w = PW
        hgt = round(p.height * w / p.width)
        p = p.resize((w, hgt))
        top = max(0, (hgt - (PH - 117)) // 2)
        img.paste(p.crop((0, top, w, top + PH - 117)), (0, 117))
    if kind == "chrome":
        d.text((PW // 2 - 150, 200), "New Tab", font=font(40, bold=True), fill=c.get("ntp_header", page_text))
        d.rounded_rectangle((PW // 2 - 250, 280, PW // 2 + 250, 324), 22, fill=field)
        d.text((PW // 2 - 226, 291), "Search or type a web address", font=font(15), fill=field_text)
        d.text((PW // 2 - 226, 350), "Shortcut text on the New Tab page", font=font(15), fill=page_text)
        d.text((PW // 2 + 60, 350), "a link", font=font(15), fill=link)
    else:
        side, stext = c["sidebar"], c["sidebar_text"]
        d.rectangle((0, 117, 200, PH), fill=side)
        d.line((200, 117, 200, PH), fill=c["sidebar_border"])
        d.text((16, 130), "Bookmarks", font=font(14, bold=True), fill=stext)
        d.rectangle((8, 160, 192, 186), fill=c["sidebar_highlight"])
        d.text((16, 164), "Selected bookmark", font=font(13), fill=c["sidebar_highlight_text"])
        for i, s in enumerate(("Recipes", "Train times", "Work wiki")):
            d.text((16, 194 + i * 28), s, font=font(13), fill=stext)
        d.text((240, 150), "Firefox Home", font=font(30, bold=True), fill=page_text)
        for i in range(3):
            d.rounded_rectangle((240 + i * 150, 220, 370 + i * 150, 320), 10, fill=c["ntp_card_background"])
            d.text((254 + i * 150, 286), ("Mail", "News", "Maps")[i], font=font(14), fill=page_text)
        # an open menu panel
        d.rounded_rectangle((PW - 300, 96, PW - 20, 300), 8, fill=c["popup"], outline=c["popup_border"])
        d.rectangle((PW - 292, 140, PW - 28, 168), fill=c["popup_highlight"])
        for i, s in enumerate(("New tab", "New window", "History", "Downloads", "Settings")):
            d.text((PW - 280, 112 + i * 34), s, font=font(14),
                   fill=c["popup_highlight_text"] if i == 1 else c["popup_text"])
    caption(d, 10, PH - 22, ("Google Chrome" if kind == "chrome" else "Mozilla Firefox") + "  (mock-up, colours from the built theme)",
            page_text)
    return img


# ---------------------------------------------------------------- VS Code
def vscode():
    info = json.load(open(os.path.join(BUILD, "vscode", "vscode.json"), encoding="utf-8"))
    folder = os.path.join(BUILD, "vscode", info["folder"])
    pkg = json.load(open(os.path.join(folder, "package.json"), encoding="utf-8"))
    th = json.load(open(os.path.join(folder, pkg["contributes"]["themes"][0]["path"]), encoding="utf-8"))
    k = th["colors"]
    rules = th["tokenColors"]

    def token(kind):
        scope = VS_SCOPE[kind]
        best, hit = -1, None
        for r in rules:
            for s in r["scope"]:
                if (scope == s or scope.startswith(s + ".")) and len(s) >= best:
                    best, hit = len(s), r["settings"]
        if not hit:
            return col(k["editor.foreground"]), False, False
        st = hit.get("fontStyle", "")
        return col(hit["foreground"]), "bold" in st, "italic" in st

    img = Image.new("RGB", (PW, PH), col(k["editor.background"]))
    d = ImageDraw.Draw(img)
    ed = col(k["editor.background"])
    d.rectangle((0, 0, PW, 30), fill=col(k["titleBar.activeBackground"]))
    d.text((12, 6), "File   Edit   Selection   View   Go   Run", font=font(13), fill=col(k["titleBar.activeForeground"]))
    d.rounded_rectangle((PW // 2 - 110, 5, PW // 2 + 150, 25), 6, fill=col(k["commandCenter.background"]),
                        outline=col(k["commandCenter.border"]))
    d.text((PW // 2 - 40, 7), "theme-mania", font=font(12), fill=col(k["commandCenter.foreground"]))
    # activity bar
    d.rectangle((0, 30, 46, PH - 24), fill=col(k["activityBar.background"]))
    d.rectangle((0, 40, 2, 76), fill=col(k["activityBar.activeBorder"]))
    for i in range(5):
        d.rounded_rectangle((12, 46 + i * 44, 34, 68 + i * 44), 4, outline=col(k["activityBar.foreground"] if i == 0 else k["activityBar.inactiveForeground"]), width=2)
    d.ellipse((26, 120, 42, 136), fill=col(k["activityBarBadge.background"]))
    d.text((31, 121), "3", font=font(11, bold=True), fill=col(k["activityBarBadge.foreground"]))
    # side bar
    sb = col(k["sideBar.background"])
    d.rectangle((47, 30, 250, PH - 24), fill=sb)
    d.line((250, 30, 250, PH - 24), fill=col(k["sideBar.border"]))
    d.text((60, 38), "EXPLORER", font=font(11), fill=col(k["sideBarTitle.foreground"]))
    d.rectangle((47, 60, 250, 82), fill=col(k["sideBarSectionHeader.background"]))
    d.text((60, 63), "THEME-MANIA", font=font(11, bold=True), fill=col(k["sideBarSectionHeader.foreground"]))
    rows = [("engine", "sideBar.foreground"), ("  app_colors.py", "gitDecoration.modifiedResourceForeground"),
            ("  counter.py", None), ("  npp_theme.py", "gitDecoration.untrackedResourceForeground"),
            ("  old_notes.txt", "gitDecoration.ignoredResourceForeground"), ("themes", "sideBar.foreground"),
            ("README.md", "sideBar.foreground"), ("broken.json", "list.errorForeground")]
    for i, (s, key) in enumerate(rows):
        y = 88 + i * 24
        if key is None:
            d.rectangle((47, y - 2, 250, y + 20), fill=col(k["list.activeSelectionBackground"]))
            d.text((60, y), s, font=font(13), fill=col(k["list.activeSelectionForeground"]))
        else:
            d.text((60, y), s, font=font(13), fill=col(k[key]))
    d.rectangle((47, 290, 250, 312), fill=col(k["list.hoverBackground"]))
    d.text((60, 292), "hovered row", font=font(13), fill=col(k["list.hoverForeground"]))
    d.rectangle((60, 330, 150, 356), fill=col(k["button.background"]))
    d.text((72, 334), "Commit", font=font(13), fill=col(k["button.foreground"]))
    d.rectangle((60, 366, 236, 392), fill=col(k["input.background"]), outline=col(k["input.border"]))
    d.text((68, 370), "Search", font=font(13), fill=over(col(k["input.background"]), k["input.placeholderForeground"]))
    d.text((60, 404), "description text", font=font(12), fill=col(k["descriptionForeground"]))
    # tabs
    d.rectangle((251, 30, PW, 64), fill=col(k["editorGroupHeader.tabsBackground"]))
    d.rectangle((251, 30, 400, 64), fill=col(k["tab.activeBackground"]))
    d.rectangle((251, 30, 400, 31), fill=col(k["tab.activeBorderTop"]))
    d.text((266, 38), "counter.py", font=font(13), fill=col(k["tab.activeForeground"]))
    d.rectangle((401, 30, 560, 64), fill=col(k["tab.inactiveBackground"]))
    d.text((416, 38), "app_colors.py", font=font(13), fill=col(k["tab.inactiveForeground"]))
    d.text((270, 70), "engine  >  counter.py  >  Counter", font=font(12), fill=col(k["breadcrumb.foreground"]))
    # editor
    top = 94
    gut = 262
    draw_code(d, gut + 44, top, token, line_no=(gut, col(k["editorLineNumber.foreground"]), col(k["editorLineNumber.activeForeground"])),
              current=(13, over(ed, k["editor.lineHighlightBackground"]), 251, PW),
              sel=(14, 12, 43, over(ed, k["editor.selectionBackground"])))
    d.rectangle((gut + 44 + 8 * 24.75, top + 13 * 21, gut + 46 + 8 * 24.75, top + 14 * 21), fill=col(k["editorCursor.foreground"]))
    for ln, key in ((4, "editorGutter.modifiedBackground"), (11, "editorGutter.addedBackground")):
        d.rectangle((gut + 34, top + ln * 21, gut + 36, top + (ln + 1) * 21), fill=col(k[key]))
    # suggest widget
    x0, y0 = 620, 330
    d.rectangle((x0, y0, x0 + 290, y0 + 96), fill=col(k["editorSuggestWidget.background"]), outline=col(k["editorSuggestWidget.border"]))
    d.rectangle((x0 + 1, y0 + 1, x0 + 289, y0 + 24), fill=col(k["editorSuggestWidget.selectedBackground"]))
    d.text((x0 + 10, y0 + 3), "findall", font=font(14, True), fill=col(k["editorSuggestWidget.selectedForeground"]))
    d.text((x0 + 10, y0 + 27), "finditer", font=font(14, True), fill=col(k["editorSuggestWidget.foreground"]))
    d.text((x0 + 10, y0 + 51), "fullmatch", font=font(14, True), fill=col(k["editorSuggestWidget.foreground"]))
    d.text((x0 + 10, y0 + 51), "f", font=font(14, True), fill=col(k["editorSuggestWidget.highlightForeground"]))
    d.text((x0 + 10, y0 + 75), "flags", font=font(14, True), fill=col(k["editorSuggestWidget.foreground"]))
    # status bar
    d.rectangle((0, PH - 24, PW, PH), fill=col(k["statusBar.background"]))
    d.rectangle((0, PH - 24, 40, PH), fill=col(k["statusBarItem.remoteBackground"]))
    d.text((12, PH - 22), "><", font=font(12, bold=True), fill=col(k["statusBarItem.remoteForeground"]))
    d.text((52, PH - 21), "main*    0 errors  2 warnings          Ln 14, Col 9    Spaces: 4    UTF-8    Python    VS Code (mock-up)",
           font=font(12), fill=col(k["statusBar.foreground"]))
    return img


# ---------------------------------------------------------------- Notepad++
def notepadpp():
    info = json.load(open(os.path.join(BUILD, "notepadpp", "npp.json"), encoding="utf-8"))
    doc = xml.dom.minidom.parse(os.path.join(BUILD, "notepadpp", info["file"]))
    glob = {w.getAttribute("name"): (col(w.getAttribute("fgColor")), col(w.getAttribute("bgColor")))
            for w in doc.getElementsByTagName("WidgetStyle")}
    lex = {}
    for lt in doc.getElementsByTagName("LexerType"):
        lex[lt.getAttribute("name")] = {w.getAttribute("name"): (col(w.getAttribute("fgColor")), col(w.getAttribute("bgColor")),
                                                                 int(w.getAttribute("fontStyle") or 0))
                                        for w in lt.getElementsByTagName("WordsStyle")}

    def cref(n):
        n = info["darkMode"][n]
        return (n & 255, (n >> 8) & 255, (n >> 16) & 255)
    main, top_c, ctl, hot = cref("customColorMain"), cref("customColorTop"), cref("customColorActive"), cref("customColorMenuHotTrack")
    text, dtext, edge = cref("customColorText"), cref("customColorDarkText"), cref("customColorEdge")
    fg, bg = glob["Default Style"]
    img = Image.new("RGB", (PW, PH), bg)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, PW, 26), fill=main)
    d.text((10, 4), "File   Edit   Search   View   Encoding   Language   Settings   Tools   Macro   Run   Plugins   Window   ?",
           font=font(13), fill=text)
    x_edit = 10 + d.textlength("File   ", font=font(13))
    d.rectangle((x_edit - 5, 2, x_edit + d.textlength("Edit", font=font(13)) + 5, 24), fill=hot)
    d.text((x_edit, 4), "Edit", font=font(13), fill=text)
    d.rectangle((0, 26, PW, 56), fill=main)
    for i in range(14):
        d.rounded_rectangle((10 + i * 28, 32, 30 + i * 28, 50), 3, outline=dtext)
    d.line((0, 56, PW, 56), fill=edge)
    # tabs
    d.rectangle((0, 57, PW, 84), fill=main)
    d.rectangle((0, 57, 150, 84), fill=bg)
    d.rectangle((0, 57, 150, 59), fill=glob["Active tab focused indicator"][0])
    d.text((14, 63), "counter.py", font=font(13), fill=glob["Active tab text"][0])
    d.rectangle((151, 57, 300, 84), fill=glob["Inactive tabs"][1])
    d.text((165, 63), "settings.json", font=font(13), fill=glob["Inactive tabs"][0])
    d.rectangle((301, 57, 420, 84), fill=glob["Tab color dark mode 1"][1])
    d.text((315, 63), "new 3", font=font(13), fill=text)
    # margins
    lm_fg, lm_bg = glob["Line number margin"]
    d.rectangle((0, 85, 44, PH - 24), fill=lm_bg)
    d.rectangle((45, 85, 60, PH - 24), fill=glob["Fold margin"][1])
    py = lex["python"]

    def token(kind):
        f, _b, st = py[NPP_STYLE[kind]]
        return f, bool(st & 1), bool(st & 2)
    top = 92
    draw_code(d, 68, top, token, line_no=(10, lm_fg, lm_fg), current=(13, glob["Current line background colour"][1], 61, PW),
              sel=(14, 12, 43, glob["Selected text colour"][1]))
    cw = d.textlength("M", font=font(15, True))
    d.rectangle((68 + 8 * cw, top + 13 * 21, 69 + 8 * cw, top + 14 * 21), fill=glob["Caret colour"][0])
    for ln, name in ((4, "Change History modified"), (11, "Change History saved")):
        d.rectangle((46, top + ln * 21, 49, top + (ln + 1) * 21), fill=glob[name][0])
    # smart highlight and a mark, laid behind two words
    for (ln, a, b, name) in ((15, 15, 20, "Smart Highlighting"), (19, 6, 12, "Mark Style 1"), (18, 6, 12, "Find Mark Style")):
        box = (68 + a * cw, top + ln * 21 + 20, 68 + b * cw, top + ln * 21 + 22)
        d.rectangle(box, fill=glob[name][1])
    # a find box in dark-mode colours
    x0, y0 = 560, 300
    d.rectangle((x0, y0, x0 + 350, y0 + 150), fill=top_c, outline=edge)
    d.text((x0 + 12, y0 + 8), "Find", font=font(13, bold=True), fill=text)
    d.text((x0 + 12, y0 + 40), "Find what:", font=font(13), fill=text)
    d.rectangle((x0 + 90, y0 + 36, x0 + 330, y0 + 60), fill=ctl, outline=edge)
    d.text((x0 + 98, y0 + 39), "words", font=font(13), fill=text)
    d.rectangle((x0 + 90, y0 + 74, x0 + 200, y0 + 100), fill=ctl, outline=cref("customColorHotEdge"))
    d.text((x0 + 112, y0 + 78), "Find Next", font=font(13), fill=text)
    d.text((x0 + 214, y0 + 78), "Match case", font=font(13), fill=dtext)
    d.text((x0 + 12, y0 + 118), "Disabled option", font=font(13), fill=cref("customColorDisabledText"))
    d.text((x0 + 150, y0 + 118), "a link", font=font(13), fill=cref("customColorLinkText"))
    d.text((x0 + 214, y0 + 118), "Find: not found", font=font(13), fill=glob["Find status: Not found"][0])
    # status bar
    d.rectangle((0, PH - 24, PW, PH), fill=main)
    d.line((0, PH - 24, PW, PH - 24), fill=edge)
    d.text((10, PH - 21), "Python file          length : 512   lines : 20          Ln : 14   Col : 9          Windows (CR LF)   UTF-8   INS"
           "      Notepad++ (mock-up)", font=font(12), fill=text)
    return img


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(LIB, "build", "_v2", "app_themes")
    os.makedirs(out, exist_ok=True)
    sheet = Image.new("RGB", (PW * 2 + GAP * 3, PH * 2 + GAP * 3), (128, 128, 128))
    for i, panel in enumerate((browser("chrome"), browser("firefox"), vscode(), notepadpp())):
        sheet.paste(panel, (GAP + (i % 2) * (PW + GAP), GAP + (i // 2) * (PH + GAP)))
    p = os.path.join(out, f"{SLUG}.png")
    sheet.save(p)
    print("wrote", p)


if __name__ == "__main__":
    if not os.path.isdir(BUILD):
        sys.exit("Set THEME to a built theme")
    main()
