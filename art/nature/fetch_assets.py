#!/usr/bin/env python3
"""Downloads the CC0 sources of the nature pack into art/nature/.cache/.

    python3 art/nature/fetch_assets.py            checks every file against assets.lock.json
    python3 art/nature/fetch_assets.py --update   asks the APIs again and rewrites the lock

A normal run never calls an API: it only fetches the URLs of the lock.
Standard library only (VPS and CI). Licences: CC0 1.0,
https://polyhaven.com/license and https://docs.ambientcg.com/license/
"""

import concurrent.futures
import hashlib
import json
import pathlib
import sys
import urllib.request

from catalogue import ATLASES, MATERIALS, MODELS

HERE = pathlib.Path(__file__).resolve().parent
CACHE = HERE / ".cache"
LOCK = HERE / "assets.lock.json"
AGENT = {"User-Agent": "noolume-assets/1.0", "Referer": "noolume-assets"}
MESHOPT = "https://github.com/zeux/meshoptimizer/archive/refs/tags/v0.22.tar.gz"


def fetch(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=300) as r:
                return r.read()
        except OSError:
            if attempt == 3:
                raise


def source_list():
    """{local name: url}, from the Poly Haven API."""
    files = {"meshoptimizer.tar.gz": MESHOPT}
    for name in MODELS:
        entry = json.loads(fetch(f"https://api.polyhaven.com/files/{name}"))["gltf"]["1k"]["gltf"]
        files[f"{name}/model.gltf"] = entry["url"]
        for relative, info in entry["include"].items():
            files[f"{name}/{relative}"] = info["url"]
        # Cut-out leaves: the glTF export keeps the opacity in a separate map.
        data = json.loads(fetch(f"https://api.polyhaven.com/files/{name}"))
        for key, value in data.items():
            if "alpha" in key.lower() and "1k" in value:
                kind = "png" if "png" in value["1k"] else "jpg"
                files[f"{name}/alpha/{key}.{kind}"] = value["1k"][kind]["url"]
    for name in MATERIALS:
        data = json.loads(fetch(f"https://api.polyhaven.com/files/{name}"))
        for key, out in (("Diffuse", "diff"), ("nor_gl", "nor"), ("arm", "arm"), ("Displacement", "disp")):
            entry = data.get(key) or data.get("diff" if key == "Diffuse" else key)
            if entry:
                files[f"{name}/{out}.jpg"] = entry["1k"]["jpg"]["url"]
    for name in ATLASES:
        files[f"{name}.zip"] = f"https://ambientcg.com/get?file={name}_1K-JPG.zip"
    return files


def main():
    update = "--update" in sys.argv
    old = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    wanted = source_list() if update else {n: e["url"] for n, e in old.items()}
    if not wanted:
        sys.exit("assets.lock.json is missing: run with --update once")

    def one(item):
        name, url = item
        path = CACHE / name
        expected = None if update else old[name]["sha256"]
        data = path.read_bytes() if path.exists() else None
        if data is None or (expected and hashlib.sha256(data).hexdigest() != expected):
            data = fetch(url)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        if expected and digest != expected:
            raise SystemExit(f"checksum mismatch for {name}: {digest} != {expected}")
        return name, {"url": url, "sha256": digest, "bytes": len(data)}

    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        result = dict(pool.map(one, wanted.items()))
    if update:
        LOCK.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(f"{len(result)} files, {sum(e['bytes'] for e in result.values()) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
