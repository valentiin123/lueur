"""Skips the build when nothing it reads has changed since the files in out/
were written: a fingerprint of every source and dependency, and the SHA-256 of
every file written. Anything that differs, is missing or is extra: full build."""
import hashlib
import importlib.metadata
import json
import os
import pathlib
import platform
import subprocess
import sys

import numpy as np

# outputs of build.py below out/; the other textures are its inputs
WRITTEN = ("mesh/*", "placement.json", "textures/lightmap.png")
PROBE = ("import moderngl; i = moderngl.create_standalone_context(require=330).info; "
         "print(i['GL_VENDOR'], i['GL_RENDERER'], i['GL_VERSION'], sep=' | ')")
# variables that change what a library or the OpenGL driver computes
VARIABLES = ("MESA_", "LIBGL_", "GALLIUM_", "__GL", "__EGL", "EGL_", "LP_", "NPY_", "OPENBLAS_", "OMP_",
             "MKL_", "PYTHONHASHSEED")


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def opengl():
    """The renderer hidden.py would draw with, "none" without a context. Asked in
    a child process: this one must not hold a context when it forks."""
    got = subprocess.run([sys.executable, "-c", PROBE], capture_output=True, text=True)
    return got.stdout.strip() if got.returncode == 0 else "none"


def environment(gl):
    return {"python": sys.version, "machine": [platform.machine(), platform.system(), list(platform.libc_ver())],
            "simd": np.show_config(mode="dicts")["SIMD Extensions"],
            "packages": sorted({"%s %s" % (d.metadata["Name"], d.version) for d in importlib.metadata.distributions()}),
            "variables": {k: v for k, v in sorted(os.environ.items()) if k.startswith(VARIABLES)},
            "opengl": gl}


def inputs(root):
    """Every file the build can read: the village (sources, lock, downloads),
    its textures, and the scripts that launch or patch it."""
    village, scripts = root / "art" / "village", root / "scripts"
    found = [p for p in village.rglob("*") if p.is_file() and p.suffix not in (".md", ".pyc")
             and p.name != ".stamp.json" and p.relative_to(village).parts[0] != "out"]
    found += [p for p in (village / "out" / "textures").glob("*") if p.name != "lightmap.png"]
    found += [*scripts.glob("village_woods.*"), *(scripts / "ci_python").glob("*.py")]
    return sorted(found)


def files(root):
    return [(p.relative_to(root).as_posix(), _sha(p)) for p in inputs(root)]


def changed(before, root):
    """Names of the inputs edited, added or removed since `before = files(root)`."""
    return sorted({name for name, _ in set(before) ^ set(files(root))})


def touched(root, since):
    """Names of the inputs written after `since`: edited during the build, even
    if put back, or between the import of a module and its hash."""
    return [p.relative_to(root).as_posix() for p in inputs(root) if p.stat().st_mtime > since]


def fingerprint(root, source, env, listed=None):
    """`source` is the text of build.py as compiled (village_woods.py patches it)."""
    listed = files(root) if listed is None else listed
    text = json.dumps([listed, hashlib.sha256(source.encode()).hexdigest(), env], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def written(out):
    return {p.relative_to(out).as_posix(): _sha(p) for pattern in WRITTEN for p in out.glob(pattern)}


def path(out):
    return out.parent / ".stamp.json"


def fresh(out, key):
    try:
        stamp = json.loads(path(out).read_text())
        return stamp["key"] == key and bool(stamp["files"]) and stamp["files"] == written(out)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def record(out, key):
    path(out).write_text(json.dumps({"key": key, "files": written(out)}))


def forget(out):
    path(out).unlink(missing_ok=True)
