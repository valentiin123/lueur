#!/usr/bin/env python3
"""Village theme (`hearth`): four stems of exactly the same length, seamless by
construction. Notes and reverb tails are written modulo the loop length, so the
end flows into the start. Our own notes and our own synthesis: no sample, no
third-party licence. Needs numpy and ffmpeg.

    python3 scripts/audio/compose.py OUT_DIR
"""
import pathlib
import subprocess
import sys

import numpy as np

SR = 32000
BEAT = 0.75                      # 80 BPM
BARS = 32
N = int(SR * BEAT * 4 * BARS)    # 96 s
PAD = 8192                       # periodic margin, see Audio.swift
STEMS = ("bed", "harmony", "melody", "pulse")
rng = np.random.default_rng(1)

NOTE = {"C": -9, "C#": -8, "D": -7, "E": -5, "F#": -3, "G": -2, "A": 0, "B": 2}


def hz(name):
    return 440.0 * 2 ** ((NOTE[name[:-1]] + 12 * (int(name[-1]) - 4)) / 12)


def add(bus, at_beats, wave, gain=1.0, pan=0.0):
    start = int(round(at_beats * BEAT * SR)) % N
    index = (start + np.arange(len(wave))) % N
    a = (pan + 1) * np.pi / 4
    np.add.at(bus[0], index, wave * gain * np.cos(a))
    np.add.at(bus[1], index, wave * gain * np.sin(a))


def struck(f, seconds, partials, attack=0.004):
    """A bar or a tine: each partial dies at its own speed."""
    t = np.arange(int(seconds * SR)) / SR
    w = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / d) for r, a, d in partials if f * r < SR / 2.2)
    w *= np.minimum(t / attack, 1.0)
    fade = int(0.05 * SR)
    w[-fade:] *= np.linspace(1, 0, fade)
    return w


def kalimba(f):
    return struck(f, 2.6, ((1, 1.0, 0.75), (2.0, 0.12, 0.28), (5.42, 0.16, 0.07), (8.9, 0.05, 0.03)))


def celesta(f):
    return struck(f, 2.4, ((1, 1.0, 0.8), (3.0, 0.14, 0.35), (4.2, 0.07, 0.12)), 0.006)


def marimba(f):
    return struck(f, 1.4, ((1, 1.0, 0.38), (3.93, 0.22, 0.07), (9.2, 0.05, 0.02)), 0.005)


def pluck(f):
    return struck(f, 2.2, tuple((k, 0.8 / k ** 1.6, 0.9 / k ** 0.7) for k in range(1, 9)), 0.008)


def pad(f, seconds, attack=1.2, release=1.8):
    t = np.arange(int((seconds + release) * SR)) / SR
    w = 0
    for k, a in ((1, 1.0), (2, 0.22), (3, 0.09)):
        for cents in (-5.0, 4.0):
            w = w + a * np.sin(2 * np.pi * f * k * 2 ** (cents / 1200) * t + rng.uniform(0, 6.28))
    env = np.minimum(t / attack, 1.0) * np.clip((seconds + release - t) / release, 0, 1)
    return w * env * env * 0.4


def shaker():
    t = np.arange(int(0.09 * SR)) / SR
    noise = np.diff(rng.standard_normal(len(t) + 1))
    return noise * np.minimum(t / 0.012, 1) * np.exp(-t / 0.022) * 0.35


def drum(f):
    t = np.arange(int(0.35 * SR)) / SR
    pitch = f * (1 + 0.6 * np.exp(-t / 0.02))
    return np.sin(2 * np.pi * np.cumsum(pitch) / SR) * np.exp(-t / 0.09) * np.minimum(t / 0.004, 1)


# One chord per bar, four eight-bar phrases: A, A', B, A''.
CHORDS = (["D", "Bm", "G", "A", "D", "Bm", "G", "A"]
          + ["D", "Bm", "G", "A", "Bm", "G", "A", "D"]
          + ["G", "D", "G", "A", "Bm", "F#m", "G", "A"]
          + ["D", "Bm", "G", "A", "D", "G", "A", "D"])
TONES = {"D": ("D3", "F#3", "A3"), "Bm": ("B2", "D3", "F#3"), "G": ("G2", "B2", "D3"),
         "A": ("A2", "C#3", "E3"), "F#m": ("F#2", "A2", "C#3")}

# The motif: D F# A E, resting on the ninth, then home. (beat, note, length)
MOTIF = [(0, "D5"), (1, "F#5"), (2, "A5"), (3.5, "E5")]
HOME = [(0, "D5"), (1, "F#5"), (2, "A5"), (3, "E5"), (4.5, "D5")]
PHRASES = {
    0: MOTIF, 2: [(0, "B4"), (1, "D5"), (2, "E5")], 4: MOTIF, 6: [(0, "B4"), (1, "A4"), (2.5, "E5")],
    8: MOTIF, 10: [(0, "B4"), (1, "D5"), (2, "F#5"), (3, "E5")], 12: [(0, "F#5"), (1.5, "E5"), (2, "D5")],
    14: HOME,
    16: [(0, "B5"), (1.5, "A5"), (2, "F#5")], 18: [(0, "D5"), (1, "E5"), (2, "B5"), (3, "A5")],
    20: [(0, "F#5"), (2, "D5"), (3, "E5")], 22: [(0, "D5"), (1, "B4"), (2, "A4"), (3, "E5")],
    24: MOTIF, 26: [(0, "B4"), (1, "D5"), (2, "E5")], 28: MOTIF, 30: HOME,
}


def compose():
    bus = {name: np.zeros((2, N)) for name in STEMS}
    for bar, chord in enumerate(CHORDS):
        at = bar * 4
        low, third, fifth = TONES[chord]
        add(bus["bed"], at, pad(hz(low), 4 * BEAT), 0.55)
        add(bus["bed"], at, pad(hz(fifth), 4 * BEAT), 0.28, -0.35)
        add(bus["bed"], at, pad(hz(third) * 2, 4 * BEAT), 0.16, 0.35)
        add(bus["bed"], at, pluck(hz(low)), 0.22)

        up = [hz(low) * 2, hz(fifth) * 2, hz(third) * 4, hz(fifth) * 2]
        for i, f in enumerate(up):
            if bar % 8 == 7 and i == 3:
                continue
            human = rng.uniform(-0.012, 0.012)
            add(bus["harmony"], at + i + human, pluck(f), 0.22 * (1.0 if i == 0 else 0.75), -0.45 + 0.3 * i)
        if bar % 2 == 1:
            add(bus["harmony"], at + 2.5, celesta(hz(fifth) * 4), 0.10, 0.5)
            add(bus["harmony"], at + 3.0, celesta(hz(third) * 4), 0.08, 0.4)

        add(bus["pulse"], at, drum(92), 0.45)
        add(bus["pulse"], at + 2.5, drum(138), 0.22, 0.2)
        for i in range(8):
            add(bus["pulse"], at + i * 0.5 + (0.04 if i % 2 else 0), shaker(), 0.16 if i % 2 else 0.09, 0.3)
        for i, f in ((1.5, third), (3.5, fifth)):
            add(bus["pulse"], at + i, marimba(hz(f) * 2), 0.16, -0.3)

    for bar, notes in PHRASES.items():
        lead = celesta if 16 <= bar < 24 else kalimba
        for beat, name in notes:
            human = rng.uniform(-0.008, 0.008)
            add(bus["melody"], bar * 4 + beat + human, lead(hz(name)), 0.34, rng.uniform(-0.12, 0.12))
        # A quiet answer an octave down, on the second half of the loop.
        if bar >= 24:
            for beat, name in notes:
                add(bus["melody"], bar * 4 + beat, marimba(hz(name) / 2), 0.10, 0.35)
    return bus


def reverb(x, seconds, wet):
    """Circular convolution: the tail of the last bar rings into the first."""
    t = np.arange(int(seconds * SR)) / SR
    out = x.copy()
    for ch in range(2):
        ir = rng.standard_normal(len(t)) * np.exp(-t * 6.9 / seconds)
        ir[: int(0.018 * SR)] = 0
        ir = np.convolve(ir, np.ones(4) / 4, "same")          # soften the highs
        ir /= np.sqrt((ir ** 2).sum())
        out[ch] += wet * np.fft.irfft(np.fft.rfft(x[ch]) * np.fft.rfft(ir, N), N)
    return out


def lowcut(x, f0):
    """Periodic high-pass (phone speakers carry nothing below ~150 Hz)."""
    freq = np.fft.rfftfreq(N, 1 / SR)
    gain = (freq / f0) ** 2 / (1 + (freq / f0) ** 2)
    return np.fft.irfft(np.fft.rfft(x, axis=1) * gain, N, axis=1)


def render():
    bus = compose()
    for name, (seconds, wet) in zip(STEMS, ((2.8, 0.35), (2.4, 0.30), (2.6, 0.28), (1.2, 0.15))):
        bus[name] = lowcut(reverb(bus[name], seconds, wet), 70)
    mix = sum(bus.values())
    scale = 10 ** (-3 / 20) / np.abs(mix).max()              # full mix peaks at -3 dBFS
    return {name: (b * scale).astype(np.float32) for name, b in bus.items()}


def encode(path, stereo, rate="96k"):
    """AAC with a periodic margin on both sides: any window of N frames of a
    periodic signal loops seamlessly, whatever priming the decoder keeps."""
    padded = np.concatenate([stereo[:, -PAD:], stereo, stereo[:, :PAD]], axis=1)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", str(len(stereo)),
                    "-i", "-", "-c:a", "aac", "-aac_pns", "0", "-b:a", rate, "-movflags", "+faststart", str(path)],
                   input=np.ascontiguousarray(padded.T).astype("<f4").tobytes(), check=True)


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    stems = render()
    for name, data in stems.items():
        encode(out / f"mus_hearth_{name}.m4a", data, {"pulse": "64k", "bed": "128k"}.get(name, "96k"))
    print("frames", N, "mix peak dBFS %.1f" % (20 * np.log10(np.abs(sum(stems.values())).max())))
