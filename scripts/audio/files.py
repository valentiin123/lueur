#!/usr/bin/env python3
"""The game sounds outside git: a zip attached to a DRAFT release, which only
accounts with push access can see, even while the repository is public. A draft
must never be published: the ElevenLabs terms forbid handing out the files.
scripts/audio/lock.json lists every file and its SHA-256. Stdlib only.

    files.py check DIR      DIR holds exactly the locked files
    files.py fetch DIR      download them into DIR and check (CI: GH_TOKEN)
    files.py publish DIR    write the lock from DIR and upload a draft release
"""
import hashlib
import io
import json
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

LOCK = Path(__file__).with_name("lock.json")
REPO = "repos/valentiin123/noolum"
ASSET = "noolum-audio.zip"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def problems(folder, files):
    """What differs between `folder` and the lock; empty when nothing does."""
    found = {p.name for p in Path(folder).glob("*") if p.is_file()}
    out = [f"missing {n}" for n in sorted(set(files) - found)]
    out += [f"not locked {n}" for n in sorted(found - set(files))]
    out += [f"changed {n}" for n in sorted(found & set(files))
            if digest((Path(folder) / n).read_bytes()) != files[n]]
    return out


def check(folder, files):
    bad = problems(folder, files)
    if bad or not files:
        sys.exit("sounds: " + ", ".join(bad or ["empty lock"]))
    print(f"sounds: {len(files)} files verified in {folder}")


def token():
    if os.environ.get("GH_TOKEN"):
        return os.environ["GH_TOKEN"]
    sys.path.insert(0, str(LOCK.parent.parent))
    from ci import token as local
    return local()


def call(url, data=None, kind="application/json", accept="application/vnd.github+json"):
    if not url.startswith("https://"):
        url = "https://api.github.com/" + url
    request = urllib.request.Request(url, data=data, headers={"Accept": accept, "Content-Type": kind})
    # Unredirected: the download redirects to a host that must not get the token.
    request.add_unredirected_header("Authorization", "Bearer " + token())
    with urllib.request.urlopen(request, timeout=180) as response:
        return response.read()


def release(tag):
    """The release of this tag, drafts included (they have no tag to look up)."""
    for page in range(1, 6):
        found = json.loads(call(f"{REPO}/releases?per_page=100&page={page}"))
        match = next((r for r in found if r["tag_name"] == tag), None)
        if match or len(found) < 100:
            if match and not match["draft"]:
                sys.exit(f"sounds: release {tag} is PUBLISHED, delete it: the files must stay private")
            return match


def fetch(folder, lock):
    found = release(lock["tag"])
    asset = found and next((a for a in found["assets"] if a["name"] == ASSET), None)
    if not asset:
        sys.exit(f"sounds: draft release {lock['tag']} with {ASSET} not found (token needs contents: write)")
    pack = zipfile.ZipFile(io.BytesIO(call(asset["url"], accept="application/octet-stream")))
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name in set(pack.namelist()) & set(lock["files"]):  # nothing else gets written
        (folder / name).write_bytes(pack.read(name))
    check(folder, lock["files"])


def publish(folder):
    paths = sorted(Path(folder).glob("*.m4a"))
    if not paths:
        sys.exit("sounds: no .m4a in " + str(folder))
    files = {p.name: digest(p.read_bytes()) for p in paths}
    tag = "sounds-" + digest(json.dumps(files, sort_keys=True).encode())[:12]
    found = release(tag) or json.loads(call(f"{REPO}/releases", json.dumps(
        {"tag_name": tag, "name": tag, "draft": True,
         "body": "Private game sounds. NEVER publish this draft."}).encode()))
    if not any(a["name"] == ASSET for a in found["assets"]):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as z:
            for p in paths:
                z.writestr(zipfile.ZipInfo(p.name), p.read_bytes())
        upload = found["upload_url"].split("{")[0] + "?name=" + ASSET
        call(upload, packed.getvalue(), "application/zip")
    LOCK.write_text(json.dumps({"tag": tag, "files": files}, indent=1, sort_keys=True) + "\n")
    print(f"sounds: {len(files)} files in draft release {tag}")


if __name__ == "__main__":
    command, where = sys.argv[1], sys.argv[2]
    if command == "publish":
        publish(where)
    else:
        lock = json.loads(LOCK.read_text())
        fetch(where, lock) if command == "fetch" else check(where, lock["files"]) if command == "check" else sys.exit(__doc__)
