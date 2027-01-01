"""Large files on GitHub, in pieces: each theme's backdrop video and sounds, and the Setup.

GitHub kept dropping uploads from this PC after about 80 MB (18 Dec 2026), so every large file is published as
40 MB pieces ("parts") plus a description: its name, size and SHA-256, and each part's name, size and SHA-256.
This cuts them. The app puts them together again (app/ThemeMania.Builder/Library/Downloads.cs).

    theme files  release tag "theme-files" (a prerelease, so it is never the "latest" app release):
                 <slug>-<backdrop|sounds|startup>-<sha8>.partNN; theme_files.json, packaged with the app, says which
                 item (DeskScapes, Sounds) needs which file and where it goes. Sounds are one zip per theme.
    the app      each version's release: ThemeMania-Setup-<version>.partNN and setup.json describing them
"""
import hashlib
import os

PART_SIZE = 40 * 1024 * 1024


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
