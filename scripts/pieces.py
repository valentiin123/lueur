#!/usr/bin/env python3
"""Pieces the engine asks of a cooked file (Village.swift, Nature.swift), call
after call, for
`core/examples/scatter.rs`. usage: pieces.py <file.nnat|.nvil> <pieces.txt>"""
import json
import struct
import sys
from pathlib import Path

from pack_assets import unpack

raw = unpack(Path(sys.argv[1]).read_bytes())
pieces = []
calls = []  # the reads made before the main one, as lists of spans


def texture(at):
    width, height, layers, levels, block, _ = struct.unpack_from("<6I", raw, at)
    at += 24
    for _layer in range(layers):
        for level in range(levels):
            w, h = max(width >> level, 1), max(height >> level, 1)
            size = (w + block - 1) // block * 16 * ((h + block - 1) // block)
            pieces.append((at, size, "t"))
            at += size


if raw[:4] == b"NNAT":
    length = struct.unpack_from("<I", raw, 4)[0]
    header = json.loads(raw[8:8 + length])
    base = (8 + length + 15) // 16 * 16
    calls += [[(0, 8)], [(8, length)], [(base + s["offset"], 24) for s in header["textures"].values()]]
    pieces += [(base + header[k]["offset"], header[k]["size"], "g") for k in ("vertices", "indices")]
    for span in header["textures"].values():
        texture(base + span["offset"])
else:
    count = struct.unpack_from("<I", raw, 8)[0]
    small = []
    calls += [[(0, 12)], [(0, 12 + 16 * count)], small]
    for i in range(count):
        tag, offset, size, _ = struct.unpack_from("<4s3I", raw, 12 + 16 * i)
        if tag in (b"TALB", b"TNRM", b"TFOL", b"TORM"):
            small.append((offset, 24))
            texture(offset)
        elif tag in (b"VERT", b"INDX"):
            pieces.append((offset, size, "g"))
        else:
            small.append((offset, size))
lines = [f"{k} {a} {n} g" for k, spans in enumerate(calls) for a, n in sorted(spans)]
lines += [f"{len(calls)} {a} {n} {kind}" for a, n, kind in sorted(pieces)]
Path(sys.argv[2]).write_text("\n".join(lines) + "\n")
