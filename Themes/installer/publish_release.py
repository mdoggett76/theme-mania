"""Publish a Theme Mania version on GitHub, so installed copies update themselves and can download theme files.

    1. bump "version" in installer/release.json (e.g. 1.1.0 -> 1.2.0)
    2. python installer/make_package.py                 (packs the app with Velopack; cuts the theme files into parts)
    3. python installer/publish_release.py "What changed"
    (1.2.0 only: then again with --previous, so Theme Installer 1.1.x copies update to it)

Uploads, in this order:
  - any theme-file parts GitHub doesn't have yet (backdrops, sounds), to the "theme-files"
    release (a prerelease, so never the "latest"). A changed file has a new SHA-256 and so new part names; older
    versions' parts stay for older installers.
  - to release v<version>: Velopack's release feed and packages (releases.win.json, the full package and, when
    there is one, the delta: what installed copies from 2.1.1 on look for), ThemeMania-Setup.exe for first installs,
    and the bridge for copies up to 2.1.0 (setup.json and its parts: see make_package.py). The release stays a
    draft until every file is there and checked, then goes public as the latest release.
Run it again after a failed or cut-off upload: it reuses the draft and skips parts already uploaded.

Parts are uploaded here in Python, not by gh: on this PC gh can't look up uploads.github.com (18 Dec 2026), and
GitHub dropped single uploads after ~80 MB, hence parts of 40 MB (see assets.py). gh still signs in and makes releases.
"""
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(HERE)
REL = json.load(open(os.path.join(HERE, "release.json"), encoding="utf-8"))
PREVIOUS = "--previous" in sys.argv       # to the repo that copies older than 1.2 check; without the theme files
if PREVIOUS:
    sys.argv.remove("--previous")
REPO = REL["previous_repo"] if PREVIOUS else REL["repo"]
OUT = os.path.join(LIB, "build", "installer")
PUBLISH = os.path.join(OUT, "publish")
STAGED = os.path.join(OUT, "stage")


def gh_api(*args):
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"gh api {' '.join(args[:3])} failed: {r.stderr.strip()}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def release(tag, **create):
    """the release with this tag (drafts included), made with `create` fields if there isn't one"""
    for r in gh_api(f"repos/{REPO}/releases?per_page=100"):
        if r["tag_name"] == tag:
            return r
    args = []
    for k, v in dict(tag_name=tag, **create).items():
        args += ["-F" if isinstance(v, bool) else "-f", f"{k}={str(v).lower() if isinstance(v, bool) else v}"]
    r = gh_api(f"repos/{REPO}/releases", "-X", "POST", *args)
    print(f"made release {tag}")
    return r


class Progress:
    def __init__(self, f, total, label):
        self.f, self.total, self.label, self.done, self.shown = f, total, label, 0, -1

    def read(self, n=-1):
        b = self.f.read(n if n and n > 0 else 1 << 20)
        self.done += len(b)
        pct = int(100 * self.done / self.total) if self.total else 100
        if pct != self.shown:
            print(f"\r  {self.label}: {self.done / 1e6:.0f} of {self.total / 1e6:.0f} MB ({pct}%)   ", end="", flush=True)
            self.shown = pct
        return b


def upload(rel, path, name, token, want_sha=None, tries=4):
    """upload one file as a release asset, retrying; an earlier broken copy of it is deleted first"""
    size = os.path.getsize(path)
    for attempt in range(tries):
        for a in gh_api(f"repos/{REPO}/releases/{rel['id']}/assets?per_page=100"):
            if a["name"] == name:
                gh_api(f"repos/{REPO}/releases/assets/{a['id']}", "-X", "DELETE")
        url = rel["upload_url"].split("{")[0] + "?name=" + urllib.parse.quote(name)
        try:
            with open(path, "rb") as f:
                req = urllib.request.Request(url, data=Progress(f, size, name), method="POST", headers={
                    "Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream",
                    "Content-Length": str(size), "Accept": "application/vnd.github+json", "User-Agent": "theme-mania-publish"})
                with urllib.request.urlopen(req, timeout=300) as r:
                    up = json.load(r)
            print()
            digest = (up.get("digest") or "").lower()
            if up.get("size") == size and (not want_sha or not digest or digest == "sha256:" + want_sha):
                return
            print(f"  {name}: GitHub has a different file (size {up.get('size')}, {digest}), trying again")
        except Exception as e:  # noqa: BLE001
            print(f"\n  {name}: upload failed ({e}), {'trying again' if attempt < tries - 1 else 'giving up'}")
        time.sleep(5 + 10 * attempt)
    sys.exit(f"couldn't upload {name}: run this again to carry on")


def uploaded(rel):
    return {a["name"]: a for a in gh_api(f"repos/{REPO}/releases/{rel['id']}/assets?per_page=100") if a["state"] == "uploaded"}


def main():
    notes = " ".join(sys.argv[1:]) or "Theme updates."
    tag = "v" + REL["version"]
    setup_json = os.path.join(PUBLISH, "setup", "setup.json")
    if not os.path.exists(setup_json):
        sys.exit("nothing to publish: run installer/make_package.py first")
    setup = json.load(open(setup_json, encoding="utf-8"))
    staged = json.load(open(os.path.join(STAGED, "release.json"), encoding="utf-8"))["version"]
    if setup["version"] != REL["version"] or staged != REL["version"]:
        sys.exit(f"the built Setup is version {setup['version']}, release.json says {REL['version']}: rebuild first")
    token = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()

    if not PREVIOUS:
        # 1. theme files (backdrops, sounds)
        tf = release("theme-files", name="Theme files", prerelease=True, make_latest="false",
                     body="Backdrop videos and sounds for each theme, in parts. Theme Mania "
                          "downloads what a theme needs when you apply it; you don't need to download these yourself.")
        have = uploaded(tf)
        files = json.load(open(os.path.join(STAGED, "library", "theme_files.json"), encoding="utf-8"))
        parts = {p["name"]: p for t in files.values() for items in t.values() for d in items for p in d["parts"]}
        todo = [p for n, p in parts.items() if n not in have]
        print(f"theme files: {len(parts)} parts, {len(todo)} to upload ({sum(p['size'] for p in todo) / 1e6:.0f} MB)")
        for i, p in enumerate(todo, 1):
            print(f"[{i}/{len(todo)}]")
            upload(tf, os.path.join(PUBLISH, "theme-files", p["name"]), p["name"], token, p["sha256"])

    # 2. this version: Velopack's feed and packages, the Setup, and the bridge for copies up to 2.1.0
    rel = release(tag, name=f"Theme Mania {REL['version']}", body=notes, draft=True)
    if not rel["draft"]:
        sys.exit(f"{tag} is already published: bump the version in installer/release.json")
    releases = os.path.join(OUT, "Releases")
    pack = f"ThemeManiaApp-{REL['version']}"
    files = [(os.path.join(PUBLISH, "setup", p["name"]), p["name"], p["sha256"]) for p in setup["parts"]]
    files.append((os.path.join(releases, pack + "-full.nupkg"), pack + "-full.nupkg", None))
    if os.path.exists(os.path.join(releases, pack + "-delta.nupkg")):
        files.append((os.path.join(releases, pack + "-delta.nupkg"), pack + "-delta.nupkg", None))
    files.append((os.path.join(OUT, "Output", REL["asset"]), REL["asset"], None))      # Velopack's Setup, for first installs
    for path, _, _ in files:
        if not os.path.isfile(path):
            sys.exit(f"missing {path}: run installer/make_package.py first")
    feed = json.load(open(os.path.join(releases, "releases.win.json"), encoding="utf-8"))
    if not any(a.get("Version") == REL["version"] and a.get("FileName") == pack + "-full.nupkg" for a in feed.get("Assets", [])):
        sys.exit(f"releases.win.json does not list {pack}-full.nupkg: run installer/make_package.py first")
    have = uploaded(rel)
    for path, name, sha in files:
        if name in have and have[name]["size"] == os.path.getsize(path):
            continue
        upload(rel, path, name, token, sha, tries=6)
    # the two small files that make older and newer copies see the release go up last
    upload(rel, setup_json, "setup.json", token)
    upload(rel, os.path.join(releases, "releases.win.json"), "releases.win.json", token)
    have = uploaded(rel)
    missing = [name for _, name, _ in files if name not in have] + [n for n in ("setup.json", "releases.win.json") if n not in have]
    if missing:
        sys.exit(f"still missing {missing}: left as a draft, run this again")
    gh_api(f"repos/{REPO}/releases/{rel['id']}", "-X", "PATCH", "-F", "draft=false", "-f", "make_latest=true",
           "-f", f"body={notes}")
    print(f"published {tag}: {len(files) + 2} files, {sum(os.path.getsize(p) for p, _, _ in files) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
