#!/usr/bin/env python3
"""The four zone themes, from one ElevenLabs Music take each to a game loop:
96 s (32 bars at 80 BPM) from a beat, the music that follows the loop's end
faded into its start, so the last sample flows into the first. Every theme is
brought to its loudness. Needs numpy and ffmpeg.

    python3 scripts/audio/compose.py ORIGINALS_DIR OUT_DIR

ORIGINALS_DIR holds music_<zone>.mp3 (prompts in docs/tech/son.md)."""
import pathlib
import re
import subprocess
import sys

import numpy as np

SR = 32000
BEAT = 0.75                      # 80 BPM
N = int(SR * BEAT * 4 * 32)      # 96 s
PAD = 8192                       # periodic margin, see Audio.swift
FADE = int(SR * BEAT * 2)        # loop joint: two beats
ZONES = ("village", "forest", "water", "night")
LUFS = {"village": -16.0, "forest": -16.0, "water": -16.0, "night": -17.0}


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<f4").reshape(-1, 2).T.astype(np.float64)


def lufs(a):
    log = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                          "-af", "ebur128", "-f", "null", "-"],
                         input=np.ascontiguousarray(a.T).astype("<f4").tobytes(), capture_output=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", log.decode())[-1])


def downbeat(a):
    """First strong beat after 4 s: the take's own intro stays out."""
    hop = SR // 200
    mono = a.mean(0)
    energy = np.log1p(100 * np.sqrt((mono[:len(mono) // hop * hop].reshape(-1, hop) ** 2).mean(1)))
    onset = np.maximum(np.diff(energy, prepend=energy[0]), 0)
    beat = int(BEAT * 200)
    phase = max(range(beat), key=lambda p: onset[p::beat].sum())
    return (phase + beat * int(np.ceil((800 - phase) / beat))) * hop


def loop(a):
    # Of the next beats, the start whose joint moves the signal least.
    first = downbeat(a)
    start = min((first + int(SR * BEAT) * k for k in range(8)),
                key=lambda s: np.abs(a[:, s + N] - a[:, s + N - 1]).max())
    out = a[:, start:start + N].copy()
    after = a[:, start + N:start + N + FADE]
    assert after.shape[1] == FADE, "take too short"
    x = np.linspace(0, np.pi / 2, FADE)
    out[:, :FADE] = out[:, :FADE] * np.sin(x) + after * np.cos(x)
    return out


def level(a, target):
    """To `target` LUFS; peaks above -4 dBFS are rounded off under -1.5."""
    a = a * 10 ** ((target - lufs(a)) / 20)
    knee, top = 10 ** (-4 / 20), 10 ** (-1.5 / 20)
    over = np.maximum(np.abs(a) - knee, 0)
    return np.where(over > 0, np.sign(a) * (knee + (top - knee) * np.tanh(over / (top - knee))), a)


def encode(path, stereo, rate="96k"):
    """AAC with a periodic margin on both sides: any window of N frames of a
    periodic signal loops seamlessly, whatever priming the decoder keeps."""
    padded = np.concatenate([stereo[:, -PAD:], stereo, stereo[:, :PAD]], axis=1)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", str(len(stereo)),
                    "-i", "-", "-c:a", "aac", "-aac_pns", "0", "-b:a", rate, "-movflags", "+faststart", str(path)],
                   input=np.ascontiguousarray(padded.T).astype("<f4").tobytes(), check=True)


if __name__ == "__main__":
    takes, out = map(pathlib.Path, sys.argv[1:])
    out.mkdir(parents=True, exist_ok=True)
    for zone in ZONES:
        encode(out / f"mus_{zone}.m4a", level(loop(decode(takes / f"music_{zone}.mp3")), LUFS[zone]), "128k")
