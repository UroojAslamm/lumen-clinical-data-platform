"""Compose the film's score and sound effects: python tools/film/score.py OUT.wav

Needs numpy and scipy. There are no samples: every sound is calculated here. Times are in beats and
come from cues.json, the same file that directs the picture.
"""

import json
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import butter, fftconvolve, istft, sosfilt, stft

RATE = 48_000
CUES = json.loads((Path(__file__).parent / "cues.json").read_text())
BEAT = 60 / CUES["bpm"]
TAIL = 1.5  # seconds after the last frame
LENGTH = int((CUES["end"] * BEAT + TAIL) * RATE)
rng = np.random.default_rng(7)

# One stereo track per role. "wet" is what goes into the hall.
TRACKS = {name: np.zeros((LENGTH, 2)) for name in ("music", "drums", "effects", "wet")}


def seconds(duration: float) -> np.ndarray:
    return np.arange(int(duration * RATE)) / RATE


def put(track: str, beat: float, sound: np.ndarray, gain=1.0, pan=0.0, wet=0.2) -> None:
    """Mix a sound into a track. pan goes from -1 (left) to 1 (right)."""
    if sound.ndim == 1:
        angle = (np.clip(pan, -1, 1) + 1) * np.pi / 4
        sound = sound[:, None] * np.array([np.cos(angle), np.sin(angle)]) * 1.2
    start = int(beat * BEAT * RATE)
    if start < 0:
        sound, start = sound[-start:], 0
    sound = sound[: max(0, LENGTH - start)] * gain
    TRACKS[track][start : start + len(sound)] += sound
    TRACKS["wet"][start : start + len(sound)] += sound * wet


def hertz(note: float) -> float:
    return 440 * 2 ** ((note - 69) / 12)


def filtered(sound: np.ndarray, kind: str, frequency, order=2) -> np.ndarray:
    return sosfilt(butter(order, frequency, kind, fs=RATE, output="sos"), sound, axis=0)


def shape(t: np.ndarray, attack: float, release: float) -> np.ndarray:
    """Fade in and out over whole notes."""
    end = t[-1]
    return np.clip(t / attack, 0, 1) ** 0.8 * np.clip((end - t) / release, 0, 1) ** 1.2


# --- Instruments ------------------------------------------------------------------------------


def saw(frequency: float, t: np.ndarray, phase: float) -> np.ndarray:
    return 2 * ((frequency * t + phase) % 1) - 1


def pad(notes: list[int], beats: float, bright=1500, attack=0.5, release=0.9) -> np.ndarray:
    """Many slightly detuned voices, wide in the stereo picture."""
    t = seconds(beats * BEAT + release)
    sides = []
    for _ in range(2):
        voices = sum(
            saw(hertz(note) * (1 + cents / 1200 * 0.69), t, rng.random())
            for note in notes
            for cents in (-9, -3, 4, 10)
        )
        sides.append(voices)
    sound = np.stack(sides, 1) / (len(notes) * 4) ** 0.6
    slow = 0.85 + 0.15 * np.sin(2 * np.pi * 0.27 * t + rng.random() * 6)
    return filtered(sound, "low", bright, 3) * (shape(t, attack, release) * slow)[:, None] * 0.5


def choir(notes: list[int], beats: float) -> np.ndarray:
    """Soft voices singing "ah": sines and their overtones, shaped by two formants."""
    t = seconds(beats * BEAT + 1.6)
    sides = []
    for side in (0, 1):
        total = np.zeros_like(t)
        for note in notes:
            wobble = 0.0035 * np.sin(2 * np.pi * (5 + rng.random()) * t + side)
            phase = 2 * np.pi * np.cumsum(hertz(note) * (1 + wobble)) / RATE
            for k in range(1, 10):
                f = hertz(note) * k
                formant = np.exp(-(((f - 750) / 420) ** 2)) + 0.5 * np.exp(
                    -(((f - 1250) / 420) ** 2)
                )
                total += np.sin(k * phase + rng.random() * 6) * (formant + 0.25 / k**2)
        sides.append(total)
    return np.stack(sides, 1) * shape(t, 0.7, 1.5)[:, None] / len(notes) ** 0.7 * 0.35


def strings(note: int, beats: float, accent=1.0) -> np.ndarray:
    """A short bow stroke. Repeated, it drives the film."""
    t = seconds(beats * BEAT * 0.95 + 0.06)
    sound = sum(saw(hertz(note) * d, t, rng.random()) for d in (0.996, 1, 1.004))
    body = filtered(sound, "low", 900 + 2300 * accent, 2)
    return body * np.clip(t / 0.008, 0, 1) * np.exp(-t * 9) * 0.35 * accent


def horn(note: int, beats: float) -> np.ndarray:
    t = seconds(beats * BEAT + 0.5)
    sound = sum(saw(hertz(note) * d, t, rng.random()) for d in (0.997, 1.002, 0.5))
    open_up = np.clip(t / 0.25, 0, 1)
    mixed = filtered(sound, "low", 700, 2) * (1 - 0.6 * open_up)
    mixed += filtered(sound, "low", 2400, 2) * 0.6 * open_up
    return mixed * shape(t, 0.07, 0.5) * 0.3


def piano(note: int, beats=4.0, soft=0.6) -> np.ndarray:
    t = seconds(beats * BEAT + 1.2)
    f = hertz(note)
    sound = np.zeros_like(t)
    for k in range(1, 9):
        stretched = f * k * np.sqrt(1 + 0.0004 * k * k)
        if stretched < 14_000:
            sound += (
                np.sin(2 * np.pi * stretched * t)
                * k ** (-1.2 - soft)
                * np.exp(-t * (0.9 + 0.55 * k))
            )
    hammer = filtered(rng.normal(size=len(t)), "band", (300, 1800)) * np.exp(-t * 90) * 0.12
    return (sound + hammer) * np.clip(t / 0.003, 0, 1) * np.clip((t[-1] - t) / 0.3, 0, 1) * 0.6


def bell(note: float, length=2.5, hard=1.0) -> np.ndarray:
    """Glass: overtones that are not in harmony, each fading at its own speed."""
    t = seconds(length)
    partials = [(1, 1, 2), (2.76, 0.55, 3.2), (5.4, 0.32 * hard, 5), (8.93, 0.18 * hard, 8)]
    f = hertz(note)
    sound = sum(
        a * np.sin(2 * np.pi * f * r * t) * np.exp(-t * d) for r, a, d in partials if f * r < 17_000
    )
    return sound * np.clip(t / 0.002, 0, 1) * 0.4


def bass(note: int, beats: float) -> np.ndarray:
    t = seconds(beats * BEAT)
    sound = np.sin(2 * np.pi * hertz(note) * t) * 0.8 + filtered(saw(hertz(note), t, 0), "low", 700)
    return np.tanh(sound * 1.4) * shape(t, 0.006, 0.05) * np.exp(-t * 2.2) * 0.5


# --- Drums ------------------------------------------------------------------------------------


def drum(high=150.0, low=46.0, length=0.6, fall=28.0, decay=7.0, skin=0.25) -> np.ndarray:
    t = seconds(length)
    pitch = low + (high - low) * np.exp(-t * fall)
    sound = np.sin(2 * np.pi * np.cumsum(pitch) / RATE) * np.exp(-t * decay)
    noise = filtered(rng.normal(size=len(t)), "low", 900) * np.exp(-t * 40) * skin
    return np.tanh((sound + noise) * 1.6) * np.clip((length - t) / 0.05, 0, 1) * 0.8


def taiko() -> np.ndarray:
    return drum(120, 62, 1.1, 16, 4.6, 0.8)


def snare() -> np.ndarray:
    t = seconds(0.4)
    noise = filtered(rng.normal(size=(len(t), 2)), "band", (900, 6500)) * np.exp(-t * 17)[:, None]
    return noise * 0.6 + drum(260, 170, 0.4, 30, 16, 0)[:, None] * 0.4


def hat(decay=60.0) -> np.ndarray:
    t = seconds(0.18)
    return filtered(rng.normal(size=len(t)), "high", 7500) * np.exp(-t * decay) * 0.25


# --- Effects ----------------------------------------------------------------------------------


def wind(length: float, low: float, high: float, peak=0.7, width=0.55, swing=0.8) -> np.ndarray:
    """Noise whose colour travels from low to high and from one ear to the other: a whoosh."""
    n = int(length * RATE)
    sides = []
    for side in (-1, 1):
        f, times, z = stft(rng.normal(size=n), RATE, nperseg=2048)
        u = np.clip(times / length, 0, 1)
        centre = low * (high / low) ** (u if peak > 0.5 else 1 - np.abs(2 * u - 1))
        colour = np.exp(
            -(((np.log2(np.maximum(f, 20))[:, None] - np.log2(centre)) / width) ** 2) / 2
        )
        loud = np.where(
            u < peak, (u / peak) ** 2.2, np.clip((1 - u) / (1 - peak + 1e-6), 0, 1) ** 1.5
        )
        ear = 1 + side * swing * (2 * u - 1)
        _, sound = istft(z * colour * loud * ear, RATE, nperseg=2048)
        sides.append(np.pad(sound, (0, max(0, n - len(sound))))[:n])
    sound = np.stack(sides, 1)
    return sound / (np.abs(sound).max() + 1e-9) * 0.7


def boom(size=1.0) -> np.ndarray:
    """A blow that is felt more than heard, with a crack at the start."""
    t = seconds(1.2 + 1.8 * size)
    pitch = 30 + 62 * np.exp(-t * 5)
    low = np.sin(2 * np.pi * np.cumsum(pitch) / RATE) * np.exp(-t * (3.4 - 1.6 * min(size, 1.3)))
    crack = filtered(rng.normal(size=(len(t), 2)), "low", 2600) * np.exp(-t * 11)[:, None]
    rumble = filtered(rng.normal(size=(len(t), 2)), "low", 160) * np.exp(-t * 2.2)[:, None] * 2
    fade = np.clip((t[-1] - t) / 0.4, 0, 1)[:, None]
    return np.tanh(low[:, None] * 1.5 + crack * 0.55 + rumble * 0.35 * size) * fade * 0.9


def braam(root: int, beats=6.0) -> np.ndarray:
    """The wall of brass of a film trailer."""
    t = seconds(beats * BEAT)
    sides = []
    for _ in range(2):
        voices = sum(
            saw(hertz(root + step) * (1 + rng.normal() * 0.003), t, rng.random())
            for step in (0, 0, 7, 12, 12, 19, 24)
        )
        sides.append(voices / 4)
    sound = np.stack(sides, 1)
    closing = np.exp(-t * 1.6)[:, None]
    mixed = (
        filtered(sound, "low", 320, 2) * (1 - closing) + filtered(sound, "low", 1900, 2) * closing
    )
    return np.tanh(mixed * 1.9) * shape(t, 0.025, beats * BEAT * 0.6)[:, None] * 0.55


def riser(beats: float, root: int) -> np.ndarray:
    t = seconds(beats * BEAT)
    u = t / t[-1]
    glide = np.cumsum(hertz(root) * 2 ** (u * 2)) / RATE
    tone = sum(2 * ((glide * d) % 1) - 1 for d in (1, 1.007, 1.5))
    pulse = 0.55 + 0.45 * np.sin(2 * np.pi * np.cumsum(3 + 15 * u**2) / RATE)
    tone = filtered(tone, "low", 2600) * pulse * u**2.4 * 0.25
    return wind(beats * BEAT, 250, 9000, peak=0.97, swing=0.2)[: len(t)] * 0.8 + tone[:, None]


def shimmer(beats: float, notes: list[int], density=14, rising=True) -> np.ndarray:
    """A cloud of small glass notes."""
    n = int((beats * BEAT + 2) * RATE)
    sound = np.zeros((n, 2))
    count = int(beats * BEAT * density)
    for i in range(count):
        u = i / count
        note = notes[rng.integers(len(notes))] + 12 * int((u if rising else 1 - u) * 2.4)
        grain = bell(note, 0.9, 0.5) * (0.35 + 0.65 * rng.random()) * 0.3
        start = int((u + rng.random() * 0.05) * beats * BEAT * RATE)
        side = rng.random()
        grain = grain[: max(0, n - start)]
        sound[start : start + len(grain)] += grain[:, None] * [1 - side, side]
    return sound


def ice(beats: float) -> np.ndarray:
    """Frost that runs over a window: thousands of tiny cracks, some big ones, and a deep groan."""
    length = beats * BEAT
    n = int((length + 0.8) * RATE)
    sound = np.zeros((n, 2))
    t = seconds(0.09)
    for _ in range(int(length * 170)):
        u = rng.beta(1.3, 2.2)
        f = rng.uniform(2200, 9500)
        crack = np.sin(2 * np.pi * f * t) * np.exp(-t * rng.uniform(70, 320)) * rng.random() ** 2.5
        start = int(u * length * RATE)
        side = rng.random()
        sound[start : start + len(t)] += crack[:, None] * [1 - side, side]
    for at in (0.0, 0.09, 0.24, 0.41):
        t2 = seconds(0.5)
        snap = (
            filtered(rng.normal(size=(len(t2), 2)), "band", (1200, 7000))
            * np.exp(-t2 * 30)[:, None]
        )
        start = int(at * length * RATE)
        sound[start : start + len(t2)] += snap * 0.9
    whole = np.arange(n) / RATE
    groan = np.sin(
        2 * np.pi * (58 - 9 * whole / length) * whole + 3 * np.sin(2 * np.pi * 3.1 * whole)
    )
    return sound * 0.6 + (groan * np.exp(-whole * 1.1) * 0.35)[:, None]


def heartbeat(strong=1.0) -> np.ndarray:
    sound = np.zeros(int(0.8 * RATE))
    for at, size in ((0, 1.0), (0.24, 0.7)):
        thump = drum(82, 43, 0.4, 22, 11, 0.1) * size
        start = int(at * RATE)
        sound[start : start + len(thump)] += thump
    # Small loudspeakers cannot play the lowest tones, so the overtones must carry the beat too.
    warm = np.tanh(filtered(sound, "low", 190) * 4) * 0.45
    return (filtered(sound, "low", 190) * 0.9 + filtered(warm, "low", 520, 1)) * strong * 1.5


def tick(frequency=3200.0, length=0.03) -> np.ndarray:
    t = seconds(length)
    noise = filtered(rng.normal(size=len(t)), "high", 2500)
    return (np.sin(2 * np.pi * frequency * t) * 0.6 + noise * 0.4) * np.exp(-t * 180) * 0.6


def code(beats: float) -> np.ndarray:
    """A name turning into signs: fast digital chatter."""
    n = int(beats * BEAT * RATE)
    sound = np.zeros((n, 2))
    step = int(0.032 * RATE)
    for start in range(0, n - step, step):
        t = np.arange(step) / RATE
        blip = np.sign(np.sin(2 * np.pi * rng.choice([660, 990, 1320, 1760, 2640]) * t))
        side = rng.random()
        level = rng.random() * (1 - start / n) * np.hanning(step)
        sound[start : start + step] += (blip * level)[:, None] * [1 - side, side]
    return filtered(sound, "low", 5200) * 0.22


def stamp(note: int) -> np.ndarray:
    """A verdict: a dull stamp on the table with a short tone."""
    t = seconds(0.35)
    tone = np.sin(2 * np.pi * hertz(note) * t) * np.exp(-t * 22) * 0.4
    return drum(210, 80, 0.35, 45, 15, 0.9) * 0.9 + tone


# --- The score --------------------------------------------------------------------------------

DM, BB, F, C = (
    [50, 57, 62, 65, 69],
    [46, 53, 62, 65, 70],
    [53, 57, 60, 65, 72],
    [48, 55, 60, 64, 67],
)
GM = [43, 55, 58, 62, 70]
LOOP = [DM, BB, F, C]
THEME = [(0, 65, 1.5), (1.5, 69, 0.5), (2, 72, 2), (4, 77, 1.5), (5.5, 76, 0.5), (6, 72, 2),
         (8, 74, 1.5), (9.5, 72, 0.5), (10, 69, 2), (12, 67, 4)]  # fmt: skip


def groove(start: float, end: float, chords: list, power=1.0, fast=False) -> None:
    """The engine of the film: strings, bass and drums, one chord for four beats."""
    beat = start
    while beat < end:
        chord = chords[int((beat - start) // 4) % len(chords)]
        left = min(4, end - beat)
        put("music", beat, pad(chord, left, 1900 + 1300 * power), 0.5 * power, wet=0.35)
        figure = [0, 2, 1, 2, 3, 2, 1, 2]
        steps = np.arange(0, left, 0.25 if fast else 0.5)
        for i, at in enumerate(steps):
            accent = 1.0 if i % 4 == 0 else 0.62
            note = chord[1:][figure[i % 8] % 4] + 12
            put("music", beat + at, strings(note, 0.5, accent), 0.95 * power, 0.45 * (-1) ** i, 0.2)
        for at in np.arange(0, left, 0.5):
            put("music", beat + at, bass(chord[0] - 12, 0.5), 0.62 * power, wet=0)
        for at, gain in ((0, 1), (1.5, 0.55), (2.5, 0.8), (3.5, 0.4)):
            if at < left:
                put("drums", beat + at, taiko(), 0.5 * gain * power, -0.2 + 0.3 * at / 4, 0.25)
        for at in range(int(left)):
            put("drums", beat + at, drum(), 0.42 * power, wet=0.03)
            if at % 2:
                put("drums", beat + at, snare(), 0.7 * power, wet=0.35)
        for i, at in enumerate(np.arange(0, left, 0.25)):
            put("drums", beat + at, hat(45 if i % 4 == 2 else 90), 0.75 * power, 0.4, 0.05)
        beat += 4


def theme(start: float, end: float, gain=1.0, voice=horn) -> None:
    for at, note, length in THEME:
        if start + at < end:
            length = min(length, end - start - at)
            put("music", start + at, voice(note - 12, length), 0.6 * gain, -0.15, 0.4)
            put("music", start + at, voice(note, length), 0.4 * gain, 0.2, 0.45)


def hit(beat: float, size=1.0, root: int | None = None) -> None:
    put("effects", beat, boom(size), 0.8 * min(1.15, 0.55 + 0.5 * size), wet=0.25)
    if root:
        put("music", beat, braam(root, 6), 0.6 * size, wet=0.35)


def whoosh(beat: float, before=1.5, after=0.6, high=5200, gain=0.55) -> None:
    """Ends its climb exactly on the beat."""
    length = (before + after) * BEAT
    side = 0.85 if rng.random() > 0.5 else -0.85
    sound = wind(length, 180, high, before / (before + after), swing=side)
    put("effects", beat - before, sound, gain, wet=0.25)


def compose() -> None:
    q = CUES

    # The hook: a heart, a number that counts up, two promises.
    for beat in np.arange(q["heart"], q["drop"] - 1.5, 2):
        put("effects", beat, heartbeat(), 0.85, wet=0.12)
    put("music", 2, pad([38, 45, 50], 16, 500, 3, 2), 0.5, wet=0.3)
    put("music", 8, choir([62, 65, 69], 9), 0.32, wet=0.6)
    counted = 4.5 * (-np.log2(1 - np.linspace(0, 0.985, 46)) / 10)
    for i, at in enumerate(counted):
        put("effects", q["records"] + at, tick(2400 + 40 * i), 0.4, 0.5 * np.sin(i), 0.15)
    for cue, notes in (("question", [50, 65, 69]), ("answer", [46, 65, 70])):
        hit(q[cue], 0.4)
        for note in notes:
            put("music", q[cue], piano(note + 12, 4), 0.55, wet=0.5)
    for i, note in enumerate([77, 76, 72, 69]):
        put("music", q["secrets"] + i * 1.25, piano(note, 3), 0.5, 0.2 * (-1) ** i, 0.6)
    put("music", q["secrets"], pad([43, 50, 58, 62], 7, 900, 1.5, 0.1), 0.45, wet=0.3)
    put("effects", q["drop"] - 6, riser(5.7, 38), 0.6, wet=0.12)

    # The drop and the title.
    hit(q["drop"], 1.3, 29)
    whoosh(q["drop"] + 1.2, 1.2, 1.6, 7000, 0.7)
    put("effects", q["title"], shimmer(4, [77, 81, 84, 88]), 0.4, wet=0.5)
    groove(q["drop"], q["files"], [F, C, BB], 0.85)
    theme(q["drop"] + 1, q["files"], 0.9)

    # Files: four streams, four notes.
    groove(q["files"], q["clean"], [DM, BB, F, C], 0.9)
    whoosh(q["files"], 2, 1.5)
    for i, note in enumerate((74, 77, 81, 84)):
        beat = q[f"stream{i + 1}"]
        whoosh(beat, 1, 0.5, 6000, 0.45)
        hit(beat, 0.45)
        put("music", beat, bell(note, 3), 0.5, [-0.6, 0.6, -0.5, 0][i], 0.5)
        put("effects", beat + 2.4, wind(0.5, 700, 3800, 0.5, swing=0.9), 0.35, wet=0.1)

    # Clean: rows fall out with a thud.
    groove(q["clean"], q["hide"] - 2, [DM, GM, BB, C], 0.95)
    whoosh(q["clean"], 1.2, 0.5)
    for i, cue in enumerate(("removed", "repaired", "flagged")):
        hit(q[cue], 0.7)
        put("effects", q[cue], stamp(45 + 5 * i), 0.8, -0.3, 0.2)
        put("music", q[cue], bell(69 + 5 * i, 2), 0.35, -0.3, 0.4)
    hit(q["balance"], 0.6, 34)
    put("effects", q["hide"] - 4, riser(3.7, 45), 0.5, wet=0.1)

    # Hide: the world loses its colours.
    hit(q["hide"], 1.1, 26)
    whoosh(q["hide"] + 0.8, 0.8, 2.2, 8000, 0.7)
    for i, chord in enumerate((BB, F, GM, C)):
        put("music", q["hide"] + 4 * i, pad(chord, 4, 1100), 0.5, wet=0.4)
        put("music", q["hide"] + 4 * i, choir([n + 12 for n in chord[2:]], 4), 0.42, wet=0.6)
        for at in (0, 1.5, 3):
            put("drums", q["hide"] + 4 * i + at, taiko(), 0.42, wet=0.4)
    for i, cue in enumerate(("swap1", "swap2", "swap3")):
        put("effects", q[cue] + 0.6, code(2), 0.55, -0.4, 0.2)
        put("effects", q[cue] + 2.5, bell(81 + 3 * i, 2.5), 0.5, -0.4, 0.5)
    put("effects", q["vanish"], shimmer(4.5, [84, 88, 91, 96], 24), 0.6, wet=0.6)

    # Ask: quiet, so that the question can be read.
    whoosh(q["ask"], 1.8, 1, 6000)
    hit(q["ask"], 0.5)
    for i, at in enumerate(np.arange(q["ask"], q["narrow"], 0.5)):
        chord = (DM, BB, F)[min(2, i // 8)]
        note = chord[1:][[0, 1, 2, 3, 2, 1, 3, 2][i % 8]] + 12
        put("music", at, bell(note, 1.4, 0.3), 0.30, 0.5 * np.sin(i), 0.5)
    put("music", q["ask"], pad([50, 57, 65], 12, 700), 0.38, wet=0.4)
    put("effects", q["click"], tick(1700, 0.05), 1.3, -0.2, 0.2)
    put("effects", q["click"] + 0.18, tick(2300, 0.04), 0.8, -0.2, 0.2)
    whoosh(q["narrow"], 2.2, 0.4, 7000, 0.6)

    # Fewer and fewer people. Each step is higher and tighter, then almost nothing is left.
    put("music", q["narrow"], pad([38, 45], 13, 420, 0.5, 0.4), 0.6, wet=0.2)
    falls = [q["narrow"], q["step1"] + 1.5, q["step2"] + 1.5, q["step3"] + 1.5]
    for i, beat in enumerate(falls):
        hit(beat, 0.5 + 0.12 * i)
        for note in (62, 65, 69 + 2 * i):
            put("music", beat, piano(note + 2 * i, 3), 0.5, wet=0.45)
        for k in range(9):
            put("effects", beat + k * 0.12, tick(3600 - 220 * k), 0.4, 0.4 - 0.1 * k, 0.2)
        for at in np.arange(0, 3, 0.25 if i > 1 else 0.5):
            if beat + at < q["hush"]:
                stroke = strings(62 + 2 * i, 0.4, 0.55)
                put("music", beat + at, stroke, 0.25 + 0.1 * i, 0.4 * (-1) ** int(at * 4), 0.2)
    for i, at in enumerate((0, 1, 1.9)):
        put("effects", q["hush"] + at, heartbeat(), 0.9 + 0.1 * i, wet=0.15)
    put("music", q["hush"], strings_line(86, q["reveal"] - q["hush"] - 0.25), 0.3, wet=0.4)
    put("effects", q["reveal"] - 2.2, riser(2.0, 50), 0.55, wet=0.05)

    # The answer.
    hit(q["reveal"], 1.5, 29)
    put("effects", q["reveal"], shimmer(6, [77, 81, 84, 89], 18), 0.55, wet=0.6)
    put("music", q["reveal"], choir([65, 69, 72, 77], 8), 0.6, wet=0.6)
    groove(q["reveal"], q["attack"] - 1, [F, C, DM, BB], 1.0)
    theme(q["reveal"], q["attack"] - 1, 1.15)
    for i, cue in enumerate(("trust", "trust2", "trust3")):
        put("effects", q[cue], bell(77 + 4 * i, 2), 0.55, -0.5 + 0.5 * i, 0.4)
        put("effects", q[cue], stamp(53), 0.6, -0.5 + 0.5 * i, 0.15)
    put("music", q["same"], bell(89, 3), 0.5, wet=0.5)

    # The attacks: twice the speed.
    put("effects", q["attack"] - 3, riser(2.8, 50), 0.5, wet=0.1)
    hit(q["attack"], 1.3, 26)
    whoosh(q["attack"] + 0.8, 0.8, 1.6, 8000, 0.7)
    groove(q["attack"], q["score"], [DM, DM, BB, GM], 1.0, fast=True)
    put("effects", q["vial"] + 2, tick(1700, 0.05), 1.2, -0.3, 0.2)
    put("effects", q["vial"] + 2.1, wind(0.7, 3000, 300, 0.6, swing=0.9), 0.5, wet=0.2)
    hit(q["vial"] + 3, 0.8)
    put("effects", q["vial"] + 3, stamp(38), 1.0, wet=0.2)
    for i in range(17):
        beat = q["barrage"] + i * q["barrageStep"]
        side = [-0.6, 0.6, -0.4, 0.7][i % 4]
        put("effects", beat - 0.18, wind(0.24, 900, 6000, 0.6, swing=side), 0.3, wet=0.05)
        put("effects", beat, stamp([38, 41, 45, 50][i % 4]), 0.85, side, 0.15)
    hit(q["score"], 1.0, 26)
    put("effects", q["score"], wind(1.3, 6000, 200, 0.2), 0.4, wet=0.3)
    hit(q["through"], 1.3, 29)
    put("music", q["through"], choir([65, 69, 72], 4), 0.5, wet=0.6)
    put("music", q["through"], pad(F, 4, 2200), 0.6, wet=0.4)
    put("effects", q["through"], shimmer(3, [77, 81, 84], 16), 0.4, wet=0.6)

    # Two questions. The music leans in.
    put("music", q["twice"], pad([38, 45, 53], 20, 450, 1.5, 1), 0.55, wet=0.35)
    for i, note in enumerate((69, 65, 62, 61)):
        put("music", q["twice"] + 0.75 * i, piano(note, 3), 0.5, wet=0.6)
    for beat in np.arange(q["circle1"], q["subtract"], 1):
        put("effects", beat, tick(1100, 0.04), 0.35, 0.3, 0.3)
    for cue, side in (("circle1", -0.5), ("circle2", 0.5)):
        put("effects", q[cue], bell(74, 3), 0.65, side, 0.5)
        put("effects", q[cue] + 1, bell(81, 1.5), 0.35, side, 0.5)
        hit(q[cue], 0.3)
    put("effects", q["subtract"] - 2, wind(2.2, 200, 3500, 0.9, swing=0.6), 0.5, wet=0.2)
    put("effects", q["subtract"], wind(1.0, 5000, 400, 0.15), 0.5, wet=0.3)
    hit(q["person"], 0.9)
    for note in (62, 63, 69, 75):
        put("music", q["person"], strings_line(note, 3.6), 0.28, wet=0.5)
        put("music", q["person"], piano(note - 12, 4), 0.4, wet=0.5)
    put("effects", q["person"] + 1.8, heartbeat(), 0.9, wet=0.2)
    hit(q["remembers"], 1.0, 26)
    put("effects", q["freeze"] - 2.5, riser(2.4, 57), 0.45, wet=0.1)

    # Ice.
    hit(q["freeze"], 1.2)
    put("effects", q["freeze"], ice(5), 0.9, wet=0.35)
    put("music", q["freeze"], pad([62, 69, 76, 81], 12, 2600, 1.2, 1.5), 0.26, wet=0.7)
    put("music", q["freeze"] + 1, choir([74, 81], 11), 0.3, wet=0.8)
    for i, note in enumerate((77, 76, 72, 69)):  # the melody of the two hidden numbers returns
        put("music", q["callback"] - 0.5 + i * 1.25, bell(note + 12, 3), 0.42, 0.3 * (-1) ** i, 0.7)
    hit(q["still"], 0.7)
    put("effects", q["still"], ice(1.2), 0.4, wet=0.4)

    # Proof: the machine runs.
    whoosh(q["proof"], 1, 0.8)
    groove(q["proof"], q["finale"] - 1, [BB, C, DM, C], 0.85)
    for at in np.arange(0.3, 1.6, 0.07):
        key = tick(rng.uniform(1300, 2200), 0.03)
        put("effects", q["proof"] + at, key, 0.55, rng.uniform(-0.3, 0.3), 0.08)
    for at in np.arange(1.8, 7, 0.125):
        put("effects", q["proof"] + at, tick(rng.uniform(3000, 5200), 0.015), 0.22, 0.3, 0.08)
    for i, cue in enumerate(("fact1", "fact2", "fact3")):
        hit(q[cue], 0.7)
        put("effects", q[cue], stamp(50 + 3 * i), 0.8, -0.5 + 0.5 * i, 0.15)
        put("music", q[cue], bell(77 + 4 * i, 2), 0.45, -0.5 + 0.5 * i, 0.4)
    put("effects", q["finale"] - 3, riser(4.7, 41), 0.6, wet=0.1)

    # The last picture.
    hit(q["logo"], 1.5, 29)
    whoosh(q["logo"] + 1.2, 1.2, 1.6, 7000, 0.6)
    put("effects", q["logo"], shimmer(7, [77, 81, 84, 89], 18, rising=False), 0.5, wet=0.6)
    for i, chord in enumerate((F, C, F)):
        put("music", q["logo"] + 4 * i, pad(chord, 4, 2000, 0.1), 0.6, wet=0.4)
        put("music", q["logo"] + 4 * i, choir([n + 12 for n in chord[1:4]], 4), 0.55, wet=0.6)
        put("drums", q["logo"] + 4 * i, taiko(), 0.6, wet=0.4)
    theme(q["logo"], q["logo"] + 7.5, 1.0)
    for i, note in enumerate((65, 69, 72, 77)):
        put("music", q["credit"] + 2 + 0.75 * i, piano(note, 6), 0.6, wet=0.6)
    for beat, strong in ((q["end"] - 4, 0.9), (q["end"] - 2, 0.7)):
        put("effects", beat, heartbeat(strong), 0.9, wet=0.25)


def strings_line(note: int, beats: float) -> np.ndarray:
    """A long, thin, nervous bow."""
    t = seconds(beats * BEAT)
    tremble = 0.7 + 0.3 * np.sin(2 * np.pi * 11 * t)
    sound = sum(saw(hertz(note) * d, t, rng.random()) for d in (0.997, 1, 1.003))
    return filtered(sound, "low", 3200) * tremble * shape(t, 0.5, 0.15) * 0.3


# How loud each scene is, in decibels. The quiet ones make the loud ones big.
LEVELS = {
    "heart": -25, "records": -21, "question": -19, "secrets": -20, "never": -17.5, "drop": -10.5,
    "title": -12, "files": -14, "clean": -14.5, "removed": -13.5, "balance": -15, "hide": -14,
    "vanish": -17, "ask": -21, "narrow": -18, "step3": -16, "hush": -24, "reveal": -10,
    "trust": -12.5,
    "attack": -11.5, "vial": -13.5, "barrage": -12.5, "score": -14, "through": -11.5, "twice": -22,
    "circle1": -20, "person": -16, "remembers": -15.5, "freeze": -14, "callback": -18.5,
    "proof": -15, "fact1": -13.5, "finale": -20, "logo": -10.5, "credit": -16,
}  # fmt: skip


# --- The mix ----------------------------------------------------------------------------------


def hall(sound: np.ndarray) -> np.ndarray:
    t = seconds(3.4)
    sides = []
    for side in range(2):
        noise = rng.normal(size=len(t))
        bright = filtered(noise, "low", 6500) * np.exp(-t * 4.2)
        dark = filtered(noise, "low", 1400) * np.exp(-t * 1.9) * 0.8
        room = np.concatenate([np.zeros(int((0.018 + 0.004 * side) * RATE)), bright + dark])
        room /= np.sqrt((room**2).sum())
        sides.append(fftconvolve(filtered(sound[:, side], "high", 170), room)[:LENGTH])
    return np.stack(sides, 1)


def mix() -> np.ndarray:
    # Strong blows push everything else down for a moment. That makes them sound big.
    blows = maximum_filter1d(np.abs(TRACKS["effects"]).max(1), int(0.02 * RATE))
    kicks = maximum_filter1d(np.abs(TRACKS["drums"]).max(1), int(0.02 * RATE))
    push = uniform_filter1d(np.clip(blows * 0.55 + kicks * 0.25, 0, 0.62), int(0.05 * RATE))
    music = TRACKS["music"] * (1 - push)[:, None]
    sound = music * 0.95 + TRACKS["drums"] * 0.75 + TRACKS["effects"] * 0.85
    sound += hall(TRACKS["wet"]) * 0.75
    sound = filtered(sound, "high", 26)

    # Less of what small loudspeakers cannot play, more air on top.
    sound -= 0.5 * filtered(sound, "low", 95, 1)
    sound += 0.8 * filtered(sound, "high", 2600, 1)

    # Every scene gets its own level.
    edges = [int(CUES[cue] * BEAT * RATE) for cue in LEVELS] + [LENGTH]
    gains = np.ones(LENGTH)
    for (start, end), wanted in zip(pairwise(edges), LEVELS.values(), strict=True):
        loudness = np.sqrt((sound[start:end] ** 2).mean())
        gains[max(0, start - int(0.03 * RATE)) : end] = 10 ** (wanted / 20) / loudness
    gains[: edges[0]] = gains[edges[0]]
    sound *= uniform_filter1d(gains, int(0.04 * RATE))[:, None]

    # A breath of silence before the two biggest moments.
    t = np.arange(LENGTH) / RATE / BEAT
    for cue in ("drop", "reveal"):
        gap = (t > CUES[cue] - 0.3) & (t < CUES[cue])
        sound[gap] *= 0.04
    sound = filtered(sound, "low", 17_000)

    # Loud, but never over the edge: look ahead 5 ms and turn down in time.
    peak = maximum_filter1d(np.abs(sound).max(1), int(0.01 * RATE))
    gain = uniform_filter1d(np.minimum(1, 0.8 / np.maximum(peak, 1e-9)), int(0.01 * RATE))
    sound = np.clip(sound * gain[:, None], -0.84, 0.84)
    sound *= np.clip((LENGTH - np.arange(LENGTH)) / (1.2 * RATE), 0, 1)[:, None]
    return sound


if __name__ == "__main__":
    compose()
    wavfile.write(sys.argv[1], RATE, (mix() * 32767).astype(np.int16))
