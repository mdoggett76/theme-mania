"""Theme Mania's part in the Mania suite: it writes the theme catalogue Retro Mania and System Mania read, and notes
in the suite's register that it is installed. The work is done by engine/catalogue.py in the library.

Nothing here may stop the app: whatever goes wrong is printed (the installed app's log) and the app carries on.
"""
import importlib.util
import os
import sys
import threading

_one_at_a_time = threading.Lock()


def _catalogue(lib):
    spec = importlib.util.spec_from_file_location("catalogue", os.path.join(lib, "engine", "catalogue.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def refresh(lib, version=None):
    """Writes the catalogue; with a version, registers the program too. True when all of it worked."""
    with _one_at_a_time:
        try:
            c = _catalogue(lib)
            c.write()
            if version:
                c.register(version, sys.executable)
            return True
        except Exception as e:  # noqa: BLE001
            print(f"suite: {e}", flush=True)
            return False


def refresh_in_background(lib, version=None):
    threading.Thread(target=refresh, args=(lib, version), daemon=True).start()
