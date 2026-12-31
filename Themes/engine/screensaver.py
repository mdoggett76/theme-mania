"""Screensaver step: the shared ThemeMania.scr (made once, from shared\\screensaver\\ThemeMania.cs) and this theme's
build\\<theme>\\screensaver\\screensaver.json, which says what the screensaver plays for the theme.

    $env:THEME = 'aqua'; python engine\\screensaver.py            the theme's file, and the program if it is out of date
    python engine\\screensaver.py compile                          only the program (no THEME needed)

The program is compiled with csc.exe of .NET Framework 4, which is part of Windows (nothing is downloaded):
    %WINDIR%\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe   (Framework\\ on 32-bit Windows)
It is compiled again only when the source is newer than the program. Where there is no compiler and no program yet,
the step prints a WARNING and the Screensaver part of Setup-Theme.ps1 is skipped.
"""
import json
import os
import subprocess
import sys

ENGINE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(ENGINE)
SRC_DIR = os.path.join(LIB, "shared", "screensaver")
SOURCE = os.path.join(SRC_DIR, "ThemeMania.cs")
PROGRAM = os.path.join(SRC_DIR, "ThemeMania.scr")
REFS = ("System.dll", "System.Core.dll", "System.Drawing.dll", "System.Windows.Forms.dll", "Microsoft.CSharp.dll")


def find_csc():
    win = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
    for fw in ("Framework64", "Framework"):
        p = os.path.join(win, "Microsoft.NET", fw, "v4.0.30319", "csc.exe")
        if os.path.isfile(p):
            return p
    return None


def stale(source=SOURCE, program=PROGRAM):
    return not os.path.isfile(program) or (os.path.isfile(source) and os.path.getmtime(source) > os.path.getmtime(program))


def compile_program(source=SOURCE, program=PROGRAM, say=print):
    """Make the program if it is missing or older than its source. Returns (True, text) or (False, why not)."""
    if not stale(source, program):
        return True, f"{program} is up to date"
    if not os.path.isfile(source):
        return False, f"{source} is missing"
    csc = find_csc()
    if not csc:
        return False, "the C# compiler of .NET Framework 4 (csc.exe) was not found in the Windows folder"
    tmp = program + ".new"
    cmd = [csc, "/nologo", "/target:winexe", "/platform:anycpu", "/optimize+", "/warn:3", "/out:" + tmp]
    cmd += ["/r:" + r for r in REFS] + [source]
    res = subprocess.run(cmd, capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if res.returncode != 0 or not os.path.isfile(tmp):
        if os.path.exists(tmp):
            os.remove(tmp)
        return False, "csc.exe could not compile it:\n" + (res.stdout + res.stderr).strip()
    os.replace(tmp, program)
    return True, f"compiled {program} ({os.path.getsize(program) / 1024:.0f} KB)"


def main(argv):
    ok, text = compile_program()
    print(text if ok else "WARNING: no screensaver program: " + text)
    if argv[:1] == ["compile"]:
        return 0 if ok else 1
    import theme as TH
    out = TH.build("screensaver")
    os.makedirs(out, exist_ok=True)
    pictures = []
    lj = TH.build("lockscreen", "lockscreen.json")
    if os.path.isfile(lj):
        pictures = [f["file"] for f in json.load(open(lj, encoding="utf-8")).get("files", [])]
    info = dict(name=TH.NAME, slug=TH.SLUG,
                video="backdrop/" + TH.BACKDROP_FILE,                       # inside build\<theme>\ ; may not be here yet
                picture=("lockscreen/" + pictures[0]) if pictures else "",   # shown until the video starts, or alone
                background="%02X%02X%02X" % tuple(TH.T.BG_0[:3]))
    json.dump(info, open(os.path.join(out, "screensaver.json"), "w", encoding="utf-8"), indent=2)
    have = os.path.isfile(TH.build("backdrop", TH.BACKDROP_FILE))
    if not have and not pictures:
        print(f"WARNING: {TH.NAME} has no backdrop video and no lock screen picture yet: its screensaver would show a plain colour")
    print(f"screensaver for {TH.NAME}: {'video' if have else 'no video yet'}, {'picture' if pictures else 'no picture'}, "
          f"background #{info['background']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
