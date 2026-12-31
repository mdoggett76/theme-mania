"""Start with Windows: a shortcut to Theme Mania, with --tray, in the user's Startup folder.

    set_start_with_windows(True)     makes "Theme Mania.lnk" there (replacing one already there)
    set_start_with_windows(False)    removes it
    is_enabled()                     is it there?

Nothing is written to the registry. The folder is the signed-in user's own Startup folder, or the one named by
the environment variable THEME_MANIA_STARTUP (the tests use a temporary folder; so can anyone who wants to see
the shortcut before trusting it). The shortcut is written by Windows' own shortcut maker (WScript.Shell, through
PowerShell), so no extra package is needed.
"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys

SHORTCUT = "Theme Mania.lnk"
ARGUMENT = "--tray"
ENV = "THEME_MANIA_STARTUP"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(os.path.abspath(__file__))

_WRITE = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:TM_LNK); $s.TargetPath = $env:TM_TARGET; "
          "$s.Arguments = $env:TM_ARGS; $s.WorkingDirectory = $env:TM_DIR; $s.Description = 'Theme Mania'; "
          "if ($env:TM_ICON) { $s.IconLocation = $env:TM_ICON }; $s.WindowStyle = 7; $s.Save()")     # 7: no window flashes up
_READ = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:TM_LNK); "
         "[Console]::OutputEncoding = [Text.Encoding]::UTF8; $s.TargetPath; $s.Arguments; $s.WorkingDirectory")


def startup_folder():
    """The Startup folder of the signed-in user (programs in it start when they sign in)."""
    if os.environ.get(ENV):
        return os.environ[ENV]
    buf = ctypes.create_unicode_buffer(wt.MAX_PATH)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 7, None, 0, buf) == 0 and buf.value:      # 7: CSIDL_STARTUP
        return buf.value
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def launch_command():
    """(program, arguments, icon) that start this app in the notification area: the packaged exe, or, run from
    the library, Python without a console window and this folder's theme_mania.py."""
    if FROZEN:
        return sys.executable, ARGUMENT, sys.executable
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    icon = os.path.join(HERE, "art", "icon.ico")
    return (pyw if os.path.exists(pyw) else sys.executable, f'"{os.path.join(HERE, "theme_mania.py")}" {ARGUMENT}',
            icon if os.path.exists(icon) else "")


def shortcut_path(folder=None):
    return os.path.join(folder or startup_folder(), SHORTCUT)


def is_enabled(folder=None):
    return os.path.isfile(shortcut_path(folder))


def _powershell(script, **env):
    full = dict(os.environ, **env)
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=full, stdin=subprocess.DEVNULL,
                       creationflags=NO_WINDOW, timeout=60)
    if r.returncode != 0:
        raise OSError(f"the shortcut could not be handled: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout


def set_start_with_windows(on, folder=None, target=None, arguments=None, icon=None):
    """Makes (on) or removes (off) the Startup shortcut. Returns its path. Raises OSError when it cannot."""
    path = shortcut_path(folder)
    if not on:
        if os.path.exists(path):
            os.remove(path)
        return path
    program, args, ico = launch_command()
    target = target or program
    os.makedirs(os.path.dirname(path), exist_ok=True)
    _powershell(_WRITE, TM_LNK=path, TM_TARGET=target, TM_ARGS=args if arguments is None else arguments,
                TM_DIR=os.path.dirname(target), TM_ICON=ico if icon is None else icon)
    if not os.path.isfile(path):
        raise OSError("the shortcut was not made")
    return path


def read_shortcut(path):
    """{'target', 'arguments', 'folder'} of a shortcut, as Windows reads it."""
    lines = (_powershell(_READ, TM_LNK=path).splitlines() + ["", "", ""])[:3]
    return dict(target=lines[0].strip(), arguments=lines[1].strip(), folder=lines[2].strip())
