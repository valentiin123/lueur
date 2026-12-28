#!/usr/bin/env python3
"""The image test loads the Pompli pipelines with the pinned shaders: a shader that library
lacks must end in "missing shader" (the test then says it skips), not in a Metal error."""
import re, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
pin = (ROOT / "engine/Tests/reference/shaders-baseline").read_text().strip()
old = subprocess.check_output(["git", "-C", ROOT, "show", f"{pin}:engine/Shaders/Scene.metal"], text=True)
swift = (ROOT / "engine/Sources/NoolumeEngine/Pompli.swift").read_text()
# The optional ones are asked for only when the library has them.
optional = set(re.findall(r'makeFunction\(name: "(\w+)"\) == nil', swift))
used = {v for v, _ in re.findall(r'state\("(\w+_vertex)", "(\w+)"', swift)} - optional
new = sorted(n for n in used if not re.search(rf"\b{n}\s*\(", old))
if new:
    assert 'EngineError("missing shader' in swift, f"not in the pinned shaders, and not said: {new}"
print("ok", new)
