"""Large files on GitHub, in pieces: each theme's backdrop video and sounds, and the Setup.

GitHub kept dropping uploads from this PC after about 80 MB (18 Dec 2026), so every large file is published as
40 MB pieces ("parts") plus a description: its name, size and SHA-256, and each part's name, size and SHA-256.
Downloading fetches the parts in order into one file, checks every part and the whole, and only then moves it into
place, so a cut-off or damaged download is never used.

    theme files  release tag "theme-files" (a prerelease, so it is never the "latest" app release):
                 <slug>-<backdrop|sounds|startup>-<sha8>.partNN; theme_files.json, packaged with the app, says which
                 item (DeskScapes, Sounds) needs which file and where it goes. Sounds are one zip per theme.
    the app      each version's release: ThemeMania-Setup-<version>.partNN and setup.json describing them
"""
import hashlib
import os
import time
import urllib.request

PART_SIZE = 40 * 1024 * 1024
UA = "ThemeMania"
TEST_BASE = os.environ.get("THEME_MANIA_ASSET_BASE", "")   # testing: a local server instead of GitHub


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""):
            h.update(chunk)
    return h.hexdigest()


def split(path, out_dir, stem):
    """cut `path` into PART_SIZE pieces named <stem>.part01...; returns its description (reuses parts already cut)"""
    os.makedirs(out_dir, exist_ok=True)
    whole = hashlib.sha256()
    parts = []
    with open(path, "rb") as f:
        n = 0
        while True:
            data = f.read(PART_SIZE)
            if not data:
                break
            n += 1
            whole.update(data)
            name = f"{stem}.part{n:02d}"
            p = os.path.join(out_dir, name)
            if not (os.path.exists(p) and os.path.getsize(p) == len(data)):
                with open(p, "wb") as o:
                    o.write(data)
            parts.append({"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    return {"size": os.path.getsize(path), "sha256": whole.hexdigest(), "parts": parts}


def download_url(repo, tag, name):
    if TEST_BASE:
        return f"{TEST_BASE.rstrip('/')}/{tag}/{name}"
    return f"https://github.com/{repo}/releases/download/{tag}/{name}"


def is_current(path, desc):
    """the file is already here and is exactly the published one"""
    return os.path.exists(path) and os.path.getsize(path) == desc["size"] and sha256_file(path) == desc["sha256"]


def fetch(repo, tag, desc, dest, progress=None, cancelled=None, tries=5):
    """download the parts described by `desc` into `dest`. progress(done, total) is called as it goes.
    Returns True when `dest` is complete and checked; raises on failure (the old `dest`, if any, is left alone)."""
    tmp = dest + ".download"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    total, done = desc["size"], 0
    whole = hashlib.sha256()
    with open(tmp, "wb") as out:
        for part in desc["parts"]:
            for attempt in range(tries):
                try:
                    data = _get(download_url(repo, tag, part["name"]), part["size"], cancelled,
                                lambda n: progress and progress(done + n, total))
                    if hashlib.sha256(data).hexdigest() != part["sha256"]:
                        raise IOError(f"{part['name']} didn't match")
                    break
                except Cancelled:
                    out.close()
                    os.remove(tmp)
                    raise
                except Exception:  # noqa: BLE001
                    if attempt == tries - 1:
                        out.close()
                        os.remove(tmp)
                        raise
                    time.sleep((3, 8, 15, 30)[min(attempt, 3)])     # ride out a short network or GitHub hiccup (~1 min)
            out.write(data)
            whole.update(data)
            done += len(data)
    if whole.hexdigest() != desc["sha256"]:
        os.remove(tmp)
        raise IOError("the downloaded file didn't match")
    os.replace(tmp, dest)
    return True


class Cancelled(Exception):
    pass


def _get(url, size, cancelled, progress):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    buf = bytearray()
    last = 0.0
    with urllib.request.urlopen(req, timeout=30) as r:
        while True:
            if cancelled is not None and cancelled.is_set():
                raise Cancelled()
            chunk = r.read(1 << 20)
            if not chunk:
                break
            buf += chunk
            if time.monotonic() - last > 0.2:
                progress(len(buf))
                last = time.monotonic()
    if len(buf) != size:
        raise IOError(f"got {len(buf)} of {size} bytes")
    progress(len(buf))
    return bytes(buf)


# ------------------------------------------------------------------ theme files (see make_package.py)
def item_present(build_dir, item):
    """is this theme file already in place, exactly as published? (a size check for files; a marker for zips)"""
    dest = os.path.join(build_dir, item["dest"])
    if item["kind"] == "zip":
        marker = os.path.join(dest, ".package")
        return os.path.exists(marker) and open(marker, encoding="utf-8").read().strip() == item["sha256"]
    return os.path.exists(dest) and os.path.getsize(dest) == item["size"]


def install_item(repo, build_dir, item, progress=None, cancelled=None):
    """download one theme file into place (a zip is unpacked into its folder, replacing what was there)"""
    import shutil
    import zipfile
    dest = os.path.join(build_dir, item["dest"])
    if item["kind"] != "zip":
        fetch(repo, item["tag"], item, dest, progress, cancelled)
        return
    z = os.path.join(build_dir, ".downloads", os.path.basename(item["dest"]) + ".zip")
    fetch(repo, item["tag"], item, z, progress, cancelled)
    tmp = dest + ".new"
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(z) as zf:
        for n in zf.namelist():                       # only plain names inside the folder
            if os.path.isabs(n) or ".." in n.replace("\\", "/").split("/"):
                raise IOError(f"unexpected file {n} in the download")
        zf.extractall(tmp)
    with open(os.path.join(tmp, ".package"), "w", encoding="utf-8") as f:
        f.write(item["sha256"])
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(tmp, dest)
    os.remove(z)


def make_zip(folder, out):
    """a zip of `folder` that is byte-for-byte the same each build (so unchanged sounds aren't uploaded again)"""
    import zipfile
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for name in sorted(os.listdir(folder)):
            p = os.path.join(folder, name)
            if os.path.isfile(p) and name != ".package":
                info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                with open(p, "rb") as f:
                    zf.writestr(info, f.read(), compresslevel=9)
    return out
