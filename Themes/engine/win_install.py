"""The LockScreen and Screensaver parts of Setup-Theme.ps1: everything about them that can be decided and done
without Windows' lock screen call (which only PowerShell can make: engine\\set_lockscreen.ps1).

  python -I engine/win_install.py lockscreen  --theme <slug> --backup <folder> [--dry-run] [--report <json file>]
  python -I engine/win_install.py screensaver --theme <slug> --backup <folder> [--dry-run] [--monitors all|primary]
  python -I engine/win_install.py screensaver --restore                         put the previous screensaver back

Prints what it does, then one last line:  RESULT {"status": ..., "note": ..., "manual": [...], "notes": [...]}
status is done, by hand, skipped or failed; lockscreen may also answer "apply" with "image": the picture that
Setup-Theme.ps1 then hands to set_lockscreen.ps1.

lockscreen    picks the picture that fits the main screen (build\\<theme>\\lockscreen\\) and reads the report that
              set_lockscreen.ps1 -Report gave: a policy that fixes the picture means "by hand"; Windows Spotlight
              and the sign-in screen switch are explained in the notes. It changes nothing itself.
screensaver   copies shared\\screensaver\\ThemeMania.scr to %LOCALAPPDATA%\\ThemeMania\\Screensaver, writes
              screensaver.ini beside it (the theme's video, picture, background colour, which monitors), and points
              Windows at it: HKCU\\Control Panel\\Desktop  SCRNSAVE.EXE, ScreenSaveActive = 1, and ScreenSaveTimeOut
              = 600 only when no wait is set. The values that were there are written to previous.json beside the
              program and to the backup folder first.

Windows itself is reached through one small class (Windows below). Tests replace it with a stand-in kept in a file,
and point the folders somewhere else; nothing else should use these:
  THEME_WIN_STATE     a JSON file that stands for the registry values, the screen size and the calls made
  THEME_WIN_BUILD     instead of build\\<theme>
  THEME_SCR_HOME      instead of %LOCALAPPDATA%\\ThemeMania\\Screensaver
  THEME_SCR_PROGRAM   instead of shared\\screensaver\\ThemeMania.scr
"""
import argparse
import json
import os
import sys

ENGINE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(ENGINE)
sys.path.insert(0, ENGINE)
from app_install import Run  # noqa: E402  (backup / write / say / result, shared with the app themes)

E = os.environ
DESKTOP = r"Control Panel\Desktop"
POLICY = r"Software\Policies\Microsoft\Windows\Control Panel\Desktop"
NAMES = ("SCRNSAVE.EXE", "ScreenSaveActive", "ScreenSaveTimeOut")
DEFAULT_WAIT = 600                       # seconds, used only when Windows has no wait set
OURS = "ThemeMania.scr"


# ====================================================================== Windows, and its stand-in for tests
class Windows:
    """The few things asked of Windows: three text values under HKCU\\Control Panel\\Desktop, the policy that can
    override them, the main screen's size, a short (no spaces) form of a path, and telling Windows the values changed."""

    def get(self, name, key=DESKTOP):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                return str(winreg.QueryValueEx(k, name)[0])
        except OSError:
            return None

    def set(self, name, value):
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, DESKTOP) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, str(value))

    def delete(self, name):
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DESKTOP, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, name)
        except OSError:
            pass

    def policy(self, name):
        return self.get(name, POLICY)

    def screen(self):
        import ctypes
        u = ctypes.windll.user32
        try:
            u.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass
        return u.GetSystemMetrics(0), u.GetSystemMetrics(1)

    def short_path(self, path):
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, 1024)
        return buf.value if 0 < n < 1024 else path

    def notify(self, active, wait):
        """Tell the running Windows session (the registry alone is only read at sign-in)."""
        import ctypes
        u = ctypes.windll.user32
        u.SystemParametersInfoW(0x0011, 1 if active else 0, None, 0x02)        # SPI_SETSCREENSAVEACTIVE, send change
        if wait:
            u.SystemParametersInfoW(0x000F, int(wait), None, 0x02)              # SPI_SETSCREENSAVETIMEOUT


class FileWindows(Windows):
    """The same, kept in a JSON file: {"values": {...}, "policy": {...}, "screen": [w, h], "calls": [...]}"""

    def __init__(self, path):
        self.path = path

    def _load(self):
        try:
            d = json.load(open(self.path, encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        d.setdefault("values", {})
        d.setdefault("policy", {})
        d.setdefault("calls", [])
        return d

    def _save(self, d):
        json.dump(d, open(self.path, "w", encoding="utf-8"), indent=1)

    def get(self, name, key=DESKTOP):
        d = self._load()
        return (d["policy"] if key == POLICY else d["values"]).get(name)

    def set(self, name, value):
        d = self._load()
        d["values"][name] = str(value)
        d["calls"].append(["set", name, str(value)])
        self._save(d)

    def delete(self, name):
        d = self._load()
        d["values"].pop(name, None)
        d["calls"].append(["delete", name])
        self._save(d)

    def screen(self):
        return tuple(self._load().get("screen") or (2560, 1440))

    def short_path(self, path):
        return path.replace(" ", "~") if self._load().get("short") else path

    def notify(self, active, wait):
        d = self._load()
        d["calls"].append(["notify", bool(active), wait])
        self._save(d)


def windows():
    return FileWindows(E["THEME_WIN_STATE"]) if E.get("THEME_WIN_STATE") else Windows()


def build_dir(r):
    return E.get("THEME_WIN_BUILD") or r.build


def minutes(seconds):
    m = int(seconds) / 60
    return f"{m:g} minute{'s' if m != 1 else ''}"


# ====================================================================== lock screen
def pick_picture(files, screen):
    """The smallest picture that covers the screen, else the largest there is. files: [{file, width, height}]"""
    files = sorted(files, key=lambda f: f["width"] * f["height"])
    for f in files:
        if f["width"] >= screen[0] and f["height"] >= screen[1]:
            return f
    return files[-1] if files else None


def lockscreen(r, a, win):
    src = os.path.join(build_dir(r), "lockscreen")
    info_file = os.path.join(src, "lockscreen.json")
    if not os.path.isfile(info_file):
        return r.result("skipped", f"no lock screen picture built (Build-Theme.ps1 -Theme {r.slug} -Only lockscreen; it needs the backdrop)")
    info = json.load(open(info_file, encoding="utf-8"))
    files = [f for f in info.get("files", []) if os.path.isfile(os.path.join(src, f["file"]))]
    pick = pick_picture(files, win.screen())
    if not pick:
        return r.result("skipped", "no lock screen picture built yet (the theme's backdrop has not been made)")
    image = os.path.join(src, pick["file"])
    rep = {}
    if a.report:
        try:
            rep = json.loads(open(a.report, encoding="utf-8-sig").read() or "{}")
        except (OSError, ValueError):
            rep = {}
    by_hand = (f"Lock screen: Settings > Personalisation > Lock screen > Personalise your lock screen > Picture > "
               f"Browse photos, and choose {image}")
    if rep.get("noLockScreen"):
        return r.result("skipped", "the lock screen is switched off on this PC by a policy")
    if rep.get("policyImage") or rep.get("policyNoChange"):
        r.manual.append("Lock screen: a policy on this PC fixes the lock screen picture"
                        + (f" ({rep['policyImage']})" if rep.get("policyImage") else "")
                        + f", so it was left alone. The theme's picture is {image}.")
        return r.result("by hand", "the lock screen picture is fixed by a policy on this PC")
    if rep and not rep.get("available", True):
        r.manual.append(by_hand + ".")
        return r.result("by hand", "Windows' lock screen call is not available here: picture ready, see below")
    if rep.get("spotlight"):
        r.notes.append("Lock screen: Windows Spotlight was showing its own changing pictures there. Setting a picture switches "
                       "the lock screen to Picture; to have Spotlight back, choose \"Windows spotlight\" in Settings > "
                       "Personalisation > Lock screen > Personalise your lock screen.")
    if rep.get("signinPolicyOff"):
        r.notes.append("Sign-in screen: a policy on this PC keeps the lock screen picture off the sign-in screen. Left as it is.")
    elif rep.get("signinHidden"):
        r.notes.append("Sign-in screen: it does not show the lock screen picture, because \"Show the lock screen background "
                       "picture on the sign-in screen\" is off (Settings > Personalisation > Lock screen). Left as it is: "
                       "turn it on there if you want the theme's picture behind the sign-in box too.")
    elif rep.get("signinHidden") is False:
        r.notes.append("Sign-in screen: it shows the same picture as the lock screen (\"Show the lock screen background picture "
                       "on the sign-in screen\" is on).")
    elif rep:
        r.notes.append("Sign-in screen: it shows the same picture as the lock screen, unless \"Show the lock screen background "
                       "picture on the sign-in screen\" has been turned off (Settings > Personalisation > Lock screen). "
                       "That switch is left as it is.")
    r.say(f"use {image} ({pick['width']}x{pick['height']}) as the lock screen picture")
    print("RESULT " + json.dumps(dict(status="apply", image=image, by_hand=by_hand,
                                      note=f"{info.get('name', r.slug)} picture, {pick['width']}x{pick['height']}",
                                      manual=r.manual, notes=r.notes)), flush=True)
    return 0


# ====================================================================== screensaver
def scr_home():
    return E.get("THEME_SCR_HOME") or os.path.join(E.get("LOCALAPPDATA", ""), "ThemeMania", "Screensaver")


def scr_program():
    return E.get("THEME_SCR_PROGRAM") or os.path.join(LIB, "shared", "screensaver", "ThemeMania.scr")


def is_ours(value):
    return bool(value) and os.path.basename(str(value).strip('"')).lower() in (OURS.lower(), "themem~1.scr")


def ini_text(info, video, picture, monitors):
    lines = ["; Written by Theme Mania (the Screensaver part of Setup-Theme.ps1). Replaced when you switch theme.",
             "Theme=" + info.get("name", ""), "Video=" + (video or ""), "Picture=" + (picture or ""),
             "Background=" + info.get("background", "000000"), "Monitors=" + monitors]
    return "\r\n".join(lines) + "\r\n"


def screensaver_restore(r, win):
    home = scr_home()
    prev_file = os.path.join(home, "previous.json")
    if not os.path.isfile(prev_file):
        if not is_ours(win.get("SCRNSAVE.EXE")):
            return r.result("done", "the Theme Mania screensaver is not the one set: nothing to put back")
        prev = {}
    else:
        prev = json.load(open(prev_file, encoding="utf-8"))
    for name in NAMES:
        old = prev.get(name)
        if old is None:
            if name == "SCRNSAVE.EXE":                       # there was none: back to "(None)"
                r.say("remove SCRNSAVE.EXE (no screensaver was set before)")
                if not r.dry:
                    win.delete(name)
            continue                                           # the other two had no value: leave what is there
        r.say(f"set {name} back to {old}")
        if not r.dry:
            win.set(name, old)
    was = prev.get("SCRNSAVE.EXE")
    if not r.dry:
        t = prev.get("ScreenSaveTimeOut")
        win.notify(bool(was) and prev.get("ScreenSaveActive", "1") != "0", int(t) if t and str(t).isdigit() else None)
        if os.path.isfile(prev_file):                          # used: a later undo must not bring this one back again
            os.remove(prev_file)
    return r.result("done", "previous screensaver put back: " + (os.path.basename(was) if was else "none"))


def screensaver(r, a, win):
    if a.restore:
        return screensaver_restore(r, win)
    bdir = build_dir(r)
    info_file = os.path.join(bdir, "screensaver", "screensaver.json")
    if not os.path.isfile(info_file):
        return r.result("skipped", f"no screensaver built for this theme (Build-Theme.ps1 -Theme {r.slug} -Only screensaver)")
    info = json.load(open(info_file, encoding="utf-8"))
    video = os.path.join(bdir, *info["video"].split("/")) if info.get("video") else ""
    picture = os.path.join(bdir, *info["picture"].split("/")) if info.get("picture") else ""
    have_video, have_picture = bool(video) and os.path.isfile(video), bool(picture) and os.path.isfile(picture)
    if not have_video and not have_picture:
        return r.result("skipped", "the backdrop video isn't on this PC yet (Theme Mania downloads it when you apply the screensaver)")
    for name in NAMES[:1]:
        forced = win.policy(name)
        if forced:
            r.manual.append(f"Screensaver: a policy on this PC sets the screensaver ({forced}), so it was left alone.")
            return r.result("by hand", "the screensaver is fixed by a policy on this PC")
    program = scr_program()
    if not os.path.isfile(program):
        if r.dry:
            r.say("compile ThemeMania.scr from shared\\screensaver\\ThemeMania.cs with Windows' own C# compiler")
        else:
            import screensaver as S
            ok, text = S.compile_program()
            print("    " + text, flush=True)
            if not ok:
                return r.result("skipped", "the screensaver program is missing and could not be made here (no C# compiler in the Windows folder)")
    home = scr_home()
    target = os.path.join(home, OURS)
    try:
        if os.path.isfile(program):
            r.copy(program, target, f"copy the screensaver program to {target}")
        r.write(os.path.join(home, "screensaver.ini"),
                ini_text(info, video if have_video else "", picture if have_picture else "", a.monitors).encode("utf-8"),
                f"tell it to play {os.path.basename(video) if have_video else 'the picture ' + os.path.basename(picture)} "
                f"on {'every screen' if a.monitors == 'all' else 'the main screen'} (screensaver.ini)")
    except PermissionError:
        return r.result("failed", f"could not write to {home} (is the screensaver running?)")
    value = win.short_path(target) if " " in target else target       # old parts of Windows start it without quotes
    now = {n: win.get(n) for n in NAMES}
    mine = is_ours(now["SCRNSAVE.EXE"])
    if not mine:                                                         # what to go back to: only ever someone else's
        prev = json.dumps(now, indent=1).encode("utf-8")
        r.say("note the screensaver that is set now ("
              + (os.path.basename(now["SCRNSAVE.EXE"]) if now["SCRNSAVE.EXE"] else "none") + ") in previous.json, for undo")
        if not r.dry:
            os.makedirs(home, exist_ok=True)
            open(os.path.join(home, "previous.json"), "wb").write(prev)
            os.makedirs(r.backup_dir, exist_ok=True)
            open(os.path.join(r.backup_dir, "screensaver_previous.json"), "wb").write(prev)
    changed = False
    if (now["SCRNSAVE.EXE"] or "").lower() != value.lower():
        r.say(f"make it the Windows screensaver (Control Panel\\Desktop SCRNSAVE.EXE = {value})")
        if not r.dry:
            win.set("SCRNSAVE.EXE", value)
        changed = True
    if now["ScreenSaveActive"] != "1":
        r.say("switch the screensaver on (ScreenSaveActive = 1)")
        if not r.dry:
            win.set("ScreenSaveActive", "1")
        changed = True
    wait, new_wait = now["ScreenSaveTimeOut"], None
    if not (wait and str(wait).isdigit() and int(wait) > 0):
        new_wait = DEFAULT_WAIT
        r.say(f"set the wait to {minutes(DEFAULT_WAIT)} (none was set; a wait you have chosen is never changed)")
        if not r.dry:
            win.set("ScreenSaveTimeOut", str(DEFAULT_WAIT))
        changed = True
    if changed and not r.dry:
        win.notify(True, new_wait)
    wait_now = new_wait or int(wait)
    what = "plays the backdrop video" if have_video else "shows the theme's picture (the backdrop video is not on this PC yet)"
    where = "on every screen" if a.monitors == "all" else "on the main screen, the others plain"
    r.notes.append(f"Screensaver: it starts after {minutes(wait_now)} without mouse or keyboard. If Windows turns the screen off "
                   "sooner than that (Settings > System > Power > Screen, sleep & hibernate time-outs), you will not see it: "
                   "make that time longer, or the wait shorter (Settings > Personalisation > Lock screen > Screen saver).")
    if not have_video:
        r.notes.append("Screensaver: apply the theme's animated backdrop (which brings the video), then the screensaver again, to have the video.")
    if not changed and mine:
        return r.result("done", f"already set; {what} {where}")
    return r.result("done", f"Theme Mania screensaver set: {what} {where}, after {minutes(wait_now)}")


PARTS = dict(lockscreen=lockscreen, screensaver=screensaver)


def main(argv=None):
    ap = argparse.ArgumentParser(description="The LockScreen and Screensaver parts of Setup-Theme.ps1.")
    ap.add_argument("part", choices=sorted(PARTS))
    ap.add_argument("--theme", default="")
    ap.add_argument("--backup", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--running", default="")
    ap.add_argument("--report", default="", help="lockscreen: the JSON file set_lockscreen.ps1 -Report wrote")
    ap.add_argument("--monitors", choices=("all", "primary"), default="all")
    ap.add_argument("--restore", action="store_true", help="screensaver: put the previous one back")
    a = ap.parse_args(argv)
    if not a.restore and not (a.theme and a.backup):
        ap.error("--theme and --backup are needed")
    a.theme = a.theme or "none"
    r = Run(a)
    try:
        return PARTS[a.part](r, a, windows())
    except Exception as e:  # noqa: BLE001  (the caller needs a RESULT line whatever went wrong)
        return r.result("failed", f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    sys.exit(main())
