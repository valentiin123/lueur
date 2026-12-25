#!/usr/bin/env python3
"""Turns the ElevenLabs takes into game files: steps cut out of their series,
one-shots trimmed, ambiences made into exact loops, levels set. The takes and
the results stay OUT of git (public repository; the terms forbid handing out
the sounds on their own). Needs numpy and ffmpeg.

    python3 scripts/audio/process.py RAW_DIR OUT_DIR [TRIAL_DIR]
"""
import pathlib
import subprocess
import sys

import numpy as np

from compose import SR, encode

LOOP = 18 * SR          # every ambience, see Audio.swift
CROSS = 2 * SR


def read(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, "<f4").astype(np.float64)
    return a - a.mean()


def envelope(a, w=SR // 100):
    return np.sqrt((a[: len(a) // w * w].reshape(-1, w) ** 2).mean(1)), w


def finish(a, rms_db, peak_db=-3.0):
    """Loudest 50 ms at `rms_db`, never above `peak_db`; short fades."""
    a = a.copy()
    head, tail = min(len(a), SR // 250), min(len(a), SR // 20)
    a[:head] *= np.linspace(0, 1, head)
    a[-tail:] *= np.linspace(1, 0, tail)
    e, _ = envelope(a, min(SR // 20, len(a)))
    gain = min(10 ** (rms_db / 20) / e.max(), 10 ** (peak_db / 20) / np.abs(a).max())
    return a * gain


def trim(a, floor=0.03):
    e, w = envelope(a)
    on = np.flatnonzero(e > e.max() * floor)
    return a[max(on[0] * w - w, 0): (on[-1] + 6) * w]


def steps(a, count=5):
    e, w = envelope(a)
    on = e > e.max() * 0.12
    found, i = [], 0
    while i < len(on):
        if not on[i]:
            i += 1
            continue
        j = last = i
        while j < len(on) and j - last <= 7:      # 70 ms of quiet ends a step
            if on[j]:
                last = j
            j += 1
        if 3 <= last - i + 1 <= 70:
            found.append((e[i: last + 1].max(), a[max(i - 1, 0) * w: (last + 6) * w]))
        i = j
    # The most alike in strength: those around the median.
    middle = np.median([f[0] for f in found])
    found.sort(key=lambda f: abs(np.log(f[0] / middle)))
    return [f[1] for f in found[:count]]


def loop(a):
    a = np.tile(a, 2) if len(a) < LOOP + CROSS else a
    out = a[:LOOP].copy()
    x = np.linspace(0, np.pi / 2, CROSS)
    out[:CROSS] = a[:CROSS] * np.sin(x) + a[LOOP: LOOP + CROSS] * np.cos(x)
    rms = np.sqrt((out ** 2).mean())
    return out * min(10 ** (-26 / 20) / rms, 10 ** (-3 / 20) / np.abs(out).max())


def main(raw, out, trial=None):
    out.mkdir(parents=True, exist_ok=True)

    def save(name, a):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                        "-c:a", "aac", "-b:a", "64k", str(out / f"{name}.m4a")],
                       input=a.astype("<f4").tobytes(), check=True)

    for surface in ("grass", "stone", "wood", "sand", "water"):
        cut = steps(read(raw / f"steps_{surface}_0.mp3"))
        for i, a in enumerate(cut):
            save(f"step_{surface}_{i}", finish(a, -20 if surface != "grass" else -22))
        print(f"step_{surface}: {len(cut)} variants")
    for name, level, most in (("splash", -18, 3), ("door_open", -18, 2), ("door_close", -18, 2),
                              ("owl", -20, 2), ("frog", -22, 2), ("bird", -22, 1)):
        for i, path in enumerate(sorted(raw.glob(f"{name}_*.mp3"))[:most]):
            save(f"{name}_{i}", finish(trim(read(path)), level))
    extra = {"vox_surprise": "vox_pompli_curious", "vox_content": "vox_pompli_hello"}
    for name, other in extra.items():
        takes = [raw / f"{name}_0.mp3"] + ([trial / f"{other}.mp3"] if trial else [])
        for i, path in enumerate(takes):
            save(f"{name}_{i}", finish(trim(read(path), 0.05), -20))
    for name in ("wind", "stream", "fire", "crickets"):
        encode(out / f"amb_{name}.m4a", loop(read(raw / f"amb_{name}_0.mp3"))[None], "64k")


if __name__ == "__main__":
    main(*map(pathlib.Path, sys.argv[1:]))
