"""Put a built theme into Chrome, Firefox, VS Code or Notepad++ (the work behind those parts of Setup-Theme.ps1).

  python -I engine/app_install.py <chrome|firefox|vscode|notepadpp> --theme <slug> --backup <folder>
                                  [--dry-run] [--running "name,name"]

  --backup    where a copy of every file goes before it is changed (made only if something is changed)
  --dry-run   say what would be done, change nothing
  --running   process names that are open now (Setup-Theme.ps1 passes them): firefox, Code, notepad++ ...
              Nothing is ever closed. Notepad++ rewrites config.xml when it exits, so while it is open only the
              theme file is copied; VS Code's extension list is left alone while VS Code is open.

Prints what it does, then one last line:  RESULT {"status": ..., "note": ..., "manual": [...], "notes": [...]}
status is done, by hand, skipped or failed.

Where each program keeps its files can be pointed somewhere else (tests use this; nothing else should):
  THEME_CHROME_USERDATA   instead of %LOCALAPPDATA%\\Google\\Chrome\\User Data
  THEME_FIREFOX_ROOT      instead of %APPDATA%\\Mozilla\\Firefox (the folder holding profiles.ini)
  THEME_VSCODE_HOME       instead of %USERPROFILE% (holds .vscode\\extensions)
  THEME_VSCODE_APPDATA    instead of %APPDATA% (holds Code\\User\\settings.json)
  THEME_NPP_APPDATA       instead of %APPDATA%\\Notepad++
  THEME_APPS_PROGRAMS     instead of the Program Files folders, when looking for the programs themselves
                          (a ';' list; an empty folder means "none of them is installed")
"""
import argparse
import configparser
import glob
import json
import os
import re
import shutil
import sys
import time

ENGINE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(ENGINE)
E = os.environ


class Run:
    def __init__(self, a):
        self.dry = a.dry_run
        self.backup_dir = a.backup
        self.running = {x.strip().lower() for x in (a.running or "").split(",") if x.strip()}
        self.slug = a.theme.lower()
        self.build = os.path.join(LIB, "build", self.slug)
        self.manual, self.notes, self.backed = [], [], set()

    def say(self, what):
        print(("    [dry run] would " if self.dry else "    ") + what, flush=True)

    def backup(self, path):
        """Copy a file that is about to be changed or replaced into the backup folder (once per run)."""
        if not os.path.exists(path) or path in self.backed:
            return
        self.backed.add(path)
        name = re.sub(r"[:\\/]", "_", os.path.abspath(path)).strip("_")
        if self.dry:
            self.say(f"copy {path} to the backup folder first")
            return
        os.makedirs(self.backup_dir, exist_ok=True)
        dst = os.path.join(self.backup_dir, name)
        if os.path.isdir(path):
            shutil.copytree(path, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(path, dst)
        print(f"    backup: {dst}", flush=True)

    def write(self, path, data, what):
        """Replace a file's bytes (after a backup). Written beside it first, so a failure leaves the old file whole."""
        if os.path.isfile(path) and open(path, "rb").read() == data:
            return False
        self.backup(path)
        self.say(what)
        if not self.dry:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".thememania.tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
        return True

    def copy(self, src, dst, what):
        return self.write(dst, open(src, "rb").read(), what)

    def result(self, status, note):
        print("RESULT " + json.dumps(dict(status=status, note=note, manual=self.manual, notes=self.notes)), flush=True)
        return 0


def program_dirs():
    if E.get("THEME_APPS_PROGRAMS") is not None:
        return [d for d in E["THEME_APPS_PROGRAMS"].split(";") if d]
    out = [E.get("ProgramFiles", r"C:\Program Files"), E.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
           E.get("LOCALAPPDATA", ""), os.path.join(E.get("LOCALAPPDATA", ""), "Programs")]
    return [d for d in out if d]


def find_program(*relative):
    for d in program_dirs():
        for r in relative:
            p = os.path.join(d, r)
            if os.path.isfile(p):
                return p
    return None


def read_text(path):
    """A text file as (text, had a byte-order mark, its line ending)."""
    raw = open(path, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig", errors="surrogateescape")
    return text, bom, ("\r\n" if "\r\n" in text else "\n")


def to_bytes(text, bom):
    return (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8", errors="surrogateescape")


# ====================================================================== Chrome
def chrome(r):
    exe = find_program(r"Google\Chrome\Application\chrome.exe")
    data = E.get("THEME_CHROME_USERDATA") or os.path.join(E.get("LOCALAPPDATA", ""), r"Google\Chrome\User Data")
    if not exe and not os.path.isdir(data):
        return r.result("skipped", "Chrome not installed")
    folder = os.path.join(r.build, "chrome_theme")
    if not os.path.isfile(os.path.join(folder, "manifest.json")):
        return r.result("skipped", f"no Chrome theme built (Build-Theme.ps1 -Theme {r.slug} -Only chrome)")
    fields = os.path.join(LIB, "shared", "browser_fields")
    if not os.path.isfile(os.path.join(fields, "manifest.json")):
        fields = None
    version = ""
    if exe:
        versions = [d for d in os.listdir(os.path.dirname(exe)) if re.match(r"^\d+\.\d+\.\d+\.\d+$", d)]
        if versions:
            version = max(versions, key=lambda v: [int(x) for x in v.split(".")])

    def loaded(path):                              # Chrome records an unpacked add-on's folder in its Preferences
        needle = path.replace("\\", "\\\\").encode("utf-8")
        for prof in glob.glob(os.path.join(data, "*")):
            for name in ("Secure Preferences", "Preferences"):
                f = os.path.join(prof, name)
                try:
                    if os.path.isfile(f) and needle.lower() in open(f, "rb").read().lower():
                        return True
                except OSError:
                    pass
        return False

    have_theme = loaded(folder)
    have_fields = fields is None or loaded(fields)
    if have_theme and have_fields:
        return r.result("done", "theme and field colours add-on already loaded")
    # Google Chrome 137 and later ignores --load-extension, and has no other way to load an unpacked theme or
    # add-on without the Web Store or a managed-PC policy: it is done by hand, once.
    steps = "open chrome://extensions, turn on Developer mode (top right), click Load unpacked and choose"
    if not have_theme:
        r.manual.append(f"Chrome: {steps} {folder}  (if another Theme Mania theme is listed there, remove it first; "
                        "keep the folder where it is and leave Developer mode on - Chrome turns unpacked add-ons off without it).")
    if not have_fields:
        r.manual.append(f"Chrome: to keep text in web page fields readable, load {fields} the same way (once; it is the same for every theme).")
    r.say("leave Chrome alone: it only takes an unpacked theme by hand")
    v = f"Chrome {version}: " if version else ""
    return r.result("by hand", v + ("theme folder ready" if not have_theme else "theme loaded")
                    + ("" if have_fields else "; field colours add-on ready") + " - load by hand (see below)")


# ====================================================================== Firefox
def firefox_roots():
    if E.get("THEME_FIREFOX_ROOT"):
        return [E["THEME_FIREFOX_ROOT"]]
    roots = [os.path.join(E.get("APPDATA", ""), r"Mozilla\Firefox")]
    roots += glob.glob(os.path.join(E.get("LOCALAPPDATA", ""), r"Packages\Mozilla.Firefox_*\LocalCache\Roaming\Mozilla\Firefox"))
    return roots


def firefox_profiles(root):
    """The profile folders Firefox starts with: every install's default, plus the one marked Default=1.
    None of those -> every profile listed."""
    ini = os.path.join(root, "profiles.ini")
    if not os.path.isfile(ini):
        return []
    cp = configparser.RawConfigParser(strict=False)
    cp.optionxform = str
    try:
        cp.read(ini, encoding="utf-8-sig")
    except (configparser.Error, UnicodeError):
        return []

    def full(path, relative=True):
        return os.path.normpath(os.path.join(root, path.replace("/", os.sep))) if relative else os.path.normpath(path)
    listed, wanted = {}, []
    for s in cp.sections():
        if s.startswith("Profile") and cp.has_option(s, "Path"):
            p = full(cp.get(s, "Path"), cp.get(s, "IsRelative", fallback="1") == "1")
            listed[cp.get(s, "Path")] = p
            if cp.get(s, "Default", fallback="0") == "1":
                wanted.append(p)
    for s in cp.sections():
        if s.startswith("Install") and cp.has_option(s, "Default"):
            d = cp.get(s, "Default")
            wanted.append(listed.get(d) or full(d, not os.path.isabs(d)))
    out = []
    for p in (wanted or list(listed.values())):
        if os.path.isdir(p) and p not in out:
            out.append(p)
    return out


def css_import(text, file):
    """The style sheet with one line that loads ours. @import must come before every rule (only @charset may
    precede it), so the line goes at the top; an import of ours that is already there is left as it is."""
    line = f'@import url("{file}");  /* Theme Mania - delete this line to turn the theme colours off */'
    if re.search(r'@import\s+(url\()?["\']?' + re.escape(file), text):
        return text
    nl = "\r\n" if "\r\n" in text else "\n"
    m = re.match(r'\s*@charset\s+"[^"]*"\s*;[^\S\r\n]*\r?\n?', text)
    at = m.end() if m else 0
    return text[:at] + line + nl + text[at:]


def user_js(text, block, start, end):
    """user.js with our marked block replaced (or added at the end); everything else is kept."""
    nl = "\r\n" if "\r\n" in text else "\n"
    block = block.strip().replace("\n", nl) + nl
    pat = re.compile(re.escape(start.split(" (")[0]) + r".*?" + re.escape(end) + r"[^\S\r\n]*\r?\n?", re.S)
    if pat.search(text):
        return pat.sub(lambda m: block, text, count=1)
    return text + ("" if not text or text.endswith("\n") else nl) + block


def firefox(r):
    exe = find_program(r"Mozilla Firefox\firefox.exe")
    roots = [x for x in firefox_roots() if os.path.isdir(x)]
    if not exe and not roots:
        return r.result("skipped", "Firefox not installed")
    src = os.path.join(r.build, "firefox")
    if not os.path.isfile(os.path.join(src, "firefox.json")):
        return r.result("skipped", f"no Firefox theme built (Build-Theme.ps1 -Theme {r.slug} -Only firefox)")
    info = json.load(open(os.path.join(src, "firefox.json"), encoding="utf-8"))
    profiles = [p for root in roots for p in firefox_profiles(root)]
    if not profiles:
        return r.result("skipped", "open Firefox once first (it has no profile yet)")
    block = open(os.path.join(src, "user.js"), encoding="utf-8").read()
    changed = 0
    for prof in profiles:
        name = os.path.basename(prof)
        chrome_dir = os.path.join(prof, "chrome")
        n = 0
        n += r.copy(os.path.join(src, "chrome", info["chromeCss"]), os.path.join(chrome_dir, info["chromeCss"]),
                    f"put the {info['name']} colours in {chrome_dir}\\{info['chromeCss']}")
        n += r.copy(os.path.join(src, "chrome", info["contentCss"]), os.path.join(chrome_dir, info["contentCss"]),
                    f"put the New Tab colours in {chrome_dir}\\{info['contentCss']}")
        for sheet, ours in (("userChrome.css", info["chromeCss"]), ("userContent.css", info["contentCss"])):
            p = os.path.join(chrome_dir, sheet)
            text, bom, _nl = read_text(p) if os.path.isfile(p) else ("", False, "\n")
            n += r.write(p, to_bytes(css_import(text, ours), bom), f"add one line to {sheet} that loads {ours} (profile {name})")
        p = os.path.join(prof, "user.js")
        text, bom, _nl = read_text(p) if os.path.isfile(p) else ("", False, "\n")
        n += r.write(p, to_bytes(user_js(text, block, info["blockStart"], info["blockEnd"]), bom),
                     f"switch the style sheets on in user.js (profile {name}): " + ", ".join(x[0] for x in info["prefs"]))
        changed += bool(n)
    if not changed:
        return r.result("done", f"theme already in place ({len(profiles)} profile{'s' if len(profiles) != 1 else ''})")
    if "firefox" in r.running:
        r.manual.append("Firefox: it is open - close and reopen it yourself when it suits you; the theme shows from then on.")
    r.notes.append("Firefox: the colours are style rules in your profile (chrome\\theme-mania.css), because Firefox refuses "
                   "unsigned themes. They sit on top of whichever Firefox theme is selected; it looks best over Firefox's "
                   "own Dark theme (menu > Add-ons and themes > Themes > Dark > Enable). A Firefox update can rename the "
                   "parts these rules colour; rebuild and apply the theme again if a part goes back to grey.")
    return r.result("done", f"{info['name']} colours set in {len(profiles)} profile{'s' if len(profiles) != 1 else ''}"
                    + (" - shows after Firefox restarts" if "firefox" in r.running else ""))


# ====================================================================== JSON with comments (VS Code settings)
def jsonc_top_level(text):
    """The top-level object of a JSON-with-comments text: (index after '{', index of the closing '}',
    {key: (value start, value end)} for its direct keys). None when the text has no top-level object.
    Comments, strings and nested values are skipped, never parsed or rewritten."""
    i, n = 0, len(text)

    def skip_ws(i):
        while i < n:
            if text[i] in " \t\r\n\ufeff":
                i += 1
            elif text.startswith("//", i):
                j = text.find("\n", i)
                i = n if j < 0 else j + 1
            elif text.startswith("/*", i):
                j = text.find("*/", i + 2)
                i = n if j < 0 else j + 2
            else:
                break
        return i

    def skip_string(i):
        i += 1
        while i < n and text[i] != '"':
            i += 2 if text[i] == "\\" else 1
        return i + 1

    def skip_value(i):
        depth = 0
        while i < n:
            c = text[i]
            if c == '"':
                i = skip_string(i)
                if depth == 0:
                    return i
                continue
            if text.startswith("//", i) or text.startswith("/*", i):
                i = skip_ws(i)
                continue
            if c in "{[":
                depth += 1
            elif c in "}]":
                if depth == 0:
                    return i
                depth -= 1
                if depth == 0:
                    return i + 1
            elif c == "," and depth == 0:
                return i
            elif c in " \t\r\n" and depth == 0:
                return i
            i += 1
        return i

    i = skip_ws(0)
    if i >= n or text[i] != "{":
        return None
    start = i + 1
    keys = {}
    i = skip_ws(start)
    while i < n and text[i] != "}":
        if text[i] == ",":
            i = skip_ws(i + 1)
            continue
        if text[i] != '"':
            return None
        j = skip_string(i)
        try:
            key = json.loads(text[i:j])
        except ValueError:
            return None
        i = skip_ws(j)
        if i >= n or text[i] != ":":
            return None
        v0 = skip_ws(i + 1)
        v1 = skip_value(v0)
        if v1 <= v0:
            return None
        keys[key] = (v0, v1)
        i = skip_ws(v1)
    if i >= n:
        return None
    return start, i, keys


def jsonc_get(text, key):
    top = jsonc_top_level(text)
    if not top or key not in top[2]:
        return None
    a, b = top[2][key]
    try:
        return json.loads(text[a:b])
    except ValueError:
        return None


def jsonc_set(text, key, value):
    """The text with one top-level key set; every other character is kept. Raises ValueError if it is not an object."""
    if not text.strip():
        return "{\n    " + json.dumps(key) + ": " + json.dumps(value) + "\n}\n"
    top = jsonc_top_level(text)
    if top is None:
        raise ValueError("not a JSON object")
    start, close, keys = top
    if key in keys:
        a, b = keys[key]
        return text[:a] + json.dumps(value) + text[b:]
    nl = "\r\n" if "\r\n" in text else "\n"
    m = re.search(r"\n([ \t]+)\"", text[start:close])
    indent = m.group(1) if m else "    "
    entry = nl + indent + json.dumps(key) + ": " + json.dumps(value)
    if keys:
        return text[:start] + entry + "," + text[start:]
    body = text[start:close]
    return text[:start] + entry + (body if body.strip() else nl) + text[close:]


# ====================================================================== VS Code
VSCODE = [   # label, the program, its extensions folder under the home folder, its settings folder under AppData, process
    ("VS Code", [r"Microsoft VS Code\Code.exe"], ".vscode", "Code", "code"),
    ("VS Code Insiders", [r"Microsoft VS Code Insiders\Code - Insiders.exe"], ".vscode-insiders", "Code - Insiders", "code - insiders"),
    ("VSCodium", [r"VSCodium\VSCodium.exe"], ".vscode-oss", "VSCodium", "vscodium"),
]


def vscode(r):
    home = E.get("THEME_VSCODE_HOME") or E.get("USERPROFILE", "")
    appdata = E.get("THEME_VSCODE_APPDATA") or E.get("APPDATA", "")
    src = os.path.join(r.build, "vscode")
    found = [(label, os.path.join(home, dot, "extensions"), os.path.join(appdata, cfg, "User", "settings.json"), proc)
             for label, exes, dot, cfg, proc in VSCODE
             if find_program(*exes) or os.path.isdir(os.path.join(home, dot)) or os.path.isdir(os.path.join(appdata, cfg))]
    if not found:
        return r.result("skipped", "VS Code not installed")
    if not os.path.isfile(os.path.join(src, "vscode.json")):
        return r.result("skipped", f"no VS Code theme built (Build-Theme.ps1 -Theme {r.slug} -Only vscode)")
    info = json.load(open(os.path.join(src, "vscode.json"), encoding="utf-8"))
    ext_src = os.path.join(src, info["folder"])
    done, changed = [], 0
    for label, ext_root, settings, proc in found:
        is_open = proc in r.running
        dst = os.path.join(ext_root, info["installFolder"])
        n = 0
        # ---- the extension folder
        files = [os.path.join(root, f) for root, _dirs, fs in os.walk(ext_src) for f in fs]
        if any(not os.path.isfile(os.path.join(dst, os.path.relpath(p, ext_src)))
               or open(os.path.join(dst, os.path.relpath(p, ext_src)), "rb").read() != open(p, "rb").read() for p in files):
            r.backup(dst)
            r.say(f"copy the theme extension to {dst}")
            n += 1
            if not r.dry:
                shutil.copytree(ext_src, dst, dirs_exist_ok=True)
        # ---- VS Code only loads the folders named in extensions.json (when that file exists). While VS Code is open
        #      it adds a new folder there by itself, and would overwrite our edit, so the file is then left alone.
        index = os.path.join(ext_root, "extensions.json")
        if os.path.isfile(index) and not is_open:
            try:
                entries = json.loads(open(index, encoding="utf-8-sig").read() or "[]")
                if not isinstance(entries, list):
                    raise ValueError("not a list")
            except ValueError:
                entries = None
                r.notes.append(f"{label}: its extension list ({index}) could not be read, so the theme was not added to it. "
                               f"Install {os.path.join(src, info['vsix'])} from the Extensions view (... > Install from VSIX).")
            if entries is not None and not any(isinstance(e, dict) and (e.get("identifier") or {}).get("id", "").lower()
                                               == info["id"].lower() and e.get("version") == info["version"] for e in entries):
                entries = [e for e in entries if not (isinstance(e, dict)
                                                      and (e.get("identifier") or {}).get("id", "").lower() == info["id"].lower())]
                entries.append({"identifier": {"id": info["id"]}, "version": info["version"],
                                "location": {"$mid": 1, "path": "/" + (dst[:1].lower() + dst[1:]).replace("\\", "/"), "scheme": "file"},
                                "relativeLocation": info["installFolder"],
                                "metadata": {"installedTimestamp": int(time.time() * 1000), "source": "vsix",
                                             "pinned": True}})
                n += r.write(index, json.dumps(entries, separators=(",", ":")).encode("utf-8"),
                             f"add the theme to {label}'s extension list ({index})")
        # ---- settings.json: workbench.colorTheme (and the dark-mode choice, if VS Code follows Windows' mode)
        text, bom, _nl = read_text(settings) if os.path.isfile(settings) else ("", False, "\n")
        try:
            new = jsonc_set(text, "workbench.colorTheme", info["label"])
            if jsonc_get(text, "window.autoDetectColorScheme") is True:
                new = jsonc_set(new, "workbench.preferredDarkColorTheme", info["label"])
                r.notes.append(f"{label} follows Windows' light/dark mode, so the theme was also set as its dark-mode theme. "
                               "If Windows is in light mode VS Code shows its light theme instead.")
            n += r.write(settings, to_bytes(new, bom), f'set "workbench.colorTheme": "{info["label"]}" in {settings} (everything else is kept)')
        except ValueError:
            r.manual.append(f"{label}: its settings file ({settings}) is not readable as settings, so it was left alone. "
                            f"Pick the theme yourself: Ctrl+K Ctrl+T > {info['label']}.")
        if is_open and n:
            r.notes.append(f"{label} is open: it picks the theme up by itself within a few seconds; if it does not, run "
                           f"\"Developer: Reload Window\" from its command palette (Ctrl+Shift+P), or choose {info['label']} with Ctrl+K Ctrl+T.")
        changed += bool(n)
        done.append(label)
    if not changed:
        return r.result("done", f"theme already in place ({', '.join(done)})")
    return r.result("done", f"{info['label']} installed and selected in {', '.join(done)}")


# ====================================================================== Notepad++
def xml_attr(tag, name, value):
    """An XML start tag with one attribute set (added before the closing bracket if it is not there)."""
    value = str(value).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
    pat = re.compile(r'(\s' + re.escape(name) + r'\s*=\s*)"[^"]*"')
    if pat.search(tag):
        return pat.sub(lambda m: m.group(1) + '"' + value + '"', tag, count=1)
    m = re.search(r"\s*/?>$", tag)
    return tag[:m.start()] + f' {name}="{value}"' + tag[m.start():]


def npp_config(text, theme_path, theme_file, dark):
    """config.xml with the theme chosen. Returns (new text, what was done). Only two elements are touched:
    GUIConfig stylerTheme (the theme's path) and GUIConfig DarkMode (dark mode on, our window colours as the
    customised tone, our theme as the dark-mode theme). A Notepad++ too old to have DarkMode gets the first only."""
    did = []
    m = re.search(r'<GUIConfig\s+name="stylerTheme"[^>]*>', text)
    if m:
        new = xml_attr(m.group(0), "path", theme_path)
        text = text[:m.start()] + new + text[m.end():]
    else:
        m2 = re.search(r"([ \t]*)</GUIConfigs>", text)
        if not m2:
            raise ValueError("config.xml has no GUIConfigs section")
        pad = m2.group(1) + "    "
        nl = "\r\n" if "\r\n" in text else "\n"
        tag = xml_attr('<GUIConfig name="stylerTheme" />', "path", theme_path)
        text = text[:m2.start()] + pad + tag + nl + text[m2.start():]
    did.append("theme selected")
    m = re.search(r'<GUIConfig\s+name="DarkMode"[^>]*>', text)
    if m:
        tag = m.group(0)
        windows_mode = re.search(r'\senableWindowsMode\s*=\s*"yes"', tag) is not None
        if not windows_mode:
            tag = xml_attr(tag, "enable", "yes")
        for k, v in dark.items():
            tag = xml_attr(tag, k, v)
        tag = xml_attr(tag, "darkThemeName", theme_file)
        if windows_mode:                           # Notepad++ follows Windows' light/dark mode: our theme for both
            tag = xml_attr(tag, "lightThemeName", theme_file)
            did.append("set for both of Windows' modes")
        else:
            did.append("dark mode on with the theme's window colours")
        text = text[:m.start()] + tag + text[m.end():]
    else:
        did.append("this Notepad++ has no dark mode setting: its menus and bars keep their own colours")
    return text, did


def notepadpp(r):
    exe = find_program(r"Notepad++\notepad++.exe")
    cfg = E.get("THEME_NPP_APPDATA") or os.path.join(E.get("APPDATA", ""), "Notepad++")
    if not exe and not os.path.isdir(cfg):
        return r.result("skipped", "Notepad++ not installed")
    src = os.path.join(r.build, "notepadpp")
    if not os.path.isfile(os.path.join(src, "npp.json")):
        return r.result("skipped", f"no Notepad++ theme built (Build-Theme.ps1 -Theme {r.slug} -Only notepadpp)")
    info = json.load(open(os.path.join(src, "npp.json"), encoding="utf-8"))
    by_hand = (f"Notepad++: Settings > Style Configurator > Select theme > {os.path.splitext(info['file'])[0]} > Save & Close "
               "(and Settings > Preferences > Dark Mode to turn dark mode on).")
    if exe and os.path.isfile(os.path.join(os.path.dirname(exe), "doLocalConf.xml")):
        r.manual.append(f"Notepad++ keeps its settings in its own program folder (portable set-up), which this script does not write to. "
                        f"Copy {os.path.join(src, info['file'])} into {os.path.join(os.path.dirname(exe), 'themes')} yourself, then: {by_hand[11:]}")
        return r.result("by hand", "portable set-up: theme file ready, see below")
    dst = os.path.join(cfg, "themes", info["file"])
    n = r.copy(os.path.join(src, info["file"]), dst, f"copy the theme to {dst}")
    config = os.path.join(cfg, "config.xml")
    if not os.path.isfile(config):
        r.manual.append("Notepad++: open it once so it creates its settings, close it, then apply the theme again. Or pick it yourself - " + by_hand[11:])
        return r.result("by hand", "theme file copied; Notepad++ has no settings file yet")
    cloud = os.path.join(cfg, "cloud", "choice")
    if os.path.isfile(cloud) and open(cloud, "rb").read().strip():
        r.manual.append("Notepad++ keeps its settings in a cloud folder you chose, which this script leaves alone. " + by_hand)
        return r.result("by hand", "theme file copied; settings are in a cloud folder")
    text, bom, _nl = read_text(config)
    try:
        new, did = npp_config(text, dst, info["file"], info["darkMode"])
    except ValueError as e:
        r.manual.append(by_hand)
        return r.result("failed", f"theme file copied; {e}")
    if new == text:
        return r.result("done", "theme already selected" if not n else "theme file updated (already selected)")
    if "notepad++" in r.running:
        # Notepad++ writes config.xml again when it closes, which would undo an edit made now. It is never closed here.
        r.say("leave config.xml alone: Notepad++ is open (your open documents are not touched)")
        r.manual.append("Notepad++ is open, so its settings were left alone (nothing of yours was closed or changed). Either close it "
                        f"yourself and run  Setup-Theme.ps1 -Theme {r.slug} -Only NotepadPP  again, or pick the theme by hand - " + by_hand[11:])
        return r.result("by hand", "theme file copied; Notepad++ is open, so the theme is not selected yet")
    r.write(config, to_bytes(new, bom), f"select the theme in {config} ({'; '.join(did)})")
    r.notes.append("Notepad++: only its colours change. Your open and unsaved documents (its session and backup files) are not touched.")
    return r.result("done", f"{info['name']} theme copied and selected ({'; '.join(did)})")


APPS = dict(chrome=chrome, firefox=firefox, vscode=vscode, notepadpp=notepadpp)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Put a built theme into Chrome, Firefox, VS Code or Notepad++.")
    ap.add_argument("app", choices=sorted(APPS))
    ap.add_argument("--theme", required=True)
    ap.add_argument("--backup", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--running", default="")
    a = ap.parse_args(argv)
    r = Run(a)
    try:
        return APPS[a.app](r)
    except Exception as e:  # noqa: BLE001  (the caller needs a RESULT line whatever went wrong)
        return r.result("failed", f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    sys.exit(main())
