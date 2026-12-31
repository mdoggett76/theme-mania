"""One-off for 1.2.0: make the theme-mania repo, publish there, then the bridge release in the old repo. Safe to rerun."""
import base64, json, os, subprocess, sys

LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEW, OLD = "mdoggett76/theme-mania", "mdoggett76/theme-installer"
CO = "\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"


def gh(*a, ok=False):
    r = subprocess.run(["gh", *a], capture_output=True, text=True, encoding="utf-8")
    if r.returncode and not ok:
        sys.exit(f"gh {' '.join(a[:4])}: {r.stderr.strip()}")
    return r


def readme(repo, name, msg):
    text = open(os.path.join(LIB, "installer", "github", name), "rb").read()
    cur = gh("api", f"repos/{repo}/contents/README.md", ok=True)
    args = []
    if cur.returncode == 0:
        c = json.loads(cur.stdout)
        if base64.b64decode(c["content"]) == text:
            return print(f"{repo}: README already right")
        args = ["-f", "sha=" + c["sha"]]
    elif "404" not in cur.stderr:
        sys.exit(cur.stderr)
    gh("api", f"repos/{repo}/contents/README.md", "-X", "PUT", "-f", "message=" + msg + CO,
       "-f", "content=" + base64.b64encode(text).decode(), *args)
    print(f"{repo}: README written")


def published(repo):
    r = gh("api", f"repos/{repo}/releases/tags/v1.2.0", ok=True)       # drafts aren't found by tag
    return r.returncode == 0


def publish(repo, *args):
    if published(repo):
        return print(f"{repo}: v1.2.0 already published")
    if subprocess.run([sys.executable, os.path.join(LIB, "tools", "publish_retry.py"), *args]).returncode:
        sys.exit("ALL-STOPPED: run this again to carry on")


r = gh("api", f"repos/{NEW}", ok=True)
if r.returncode:
    if "404" not in r.stderr:
        sys.exit(r.stderr)
    gh("repo", "create", NEW, "--public", "--description", "Complete desktop themes for Windows, applied from one app")
    print("made", NEW)
readme(NEW, "README-theme-mania.md", "Add README")
publish(NEW, "Theme Installer is now called Theme Mania. Updating from 1.1.x keeps your undo backups and downloaded theme files.")
publish(OLD, "--previous", "Theme Installer is now called Theme Mania. This update moves you over and keeps your undo backups and "
        "downloaded theme files. Later versions are at https://github.com/mdoggett76/theme-mania")
readme(OLD, "README-theme-installer.md", "Point to Theme Mania")
print("ALL-PUBLISHED")
