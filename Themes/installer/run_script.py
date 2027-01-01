"""The Python that Theme Mania carries, as python\\ThemeManiaEngine.exe, so that a PC needs none of its own.

    ThemeManiaEngine.exe --run-script <script.py> [args...]

runs a script as Python itself would. The app and the setup scripts run the sound scripts with it (THEME_PYTHON names this
exe); everything else in Theme Mania is C# (app/ThemeMania, app/ThemeMania.Builder).
"""
import os
import runpy
import sys


def main(argv):
    if len(argv) < 2 or argv[0] != "--run-script":
        print("Theme Mania's Python. It is run by Theme Mania and its scripts: --run-script <script.py> [args...]")
        return 2
    script = argv[1]
    sys.argv = argv[1:]
    sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
    runpy.run_path(script, run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
