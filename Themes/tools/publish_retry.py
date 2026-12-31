"""Run installer/publish_release.py until it succeeds, for an unreliable connection: it skips what is already uploaded.

    python tools/publish_retry.py "release notes"          (from a real terminal; needs the user's OK like any publish)
"""
import os
import subprocess
import sys
import time

script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "installer", "publish_release.py")
for n in range(1, 9):
    print(f"--- attempt {n} of 8, {time.strftime('%H:%M:%S')}", flush=True)
    if subprocess.run([sys.executable, script, *sys.argv[1:]]).returncode == 0:
        print("PUBLISH-FINISHED")
        break
    time.sleep(20)
else:
    sys.exit("PUBLISH-GAVE-UP: still a draft on GitHub")
