"""Original forty-second instrumental cue. 16 bars in 4/4 at 96 BPM."""
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt
from scipy.io import wavfile

sr = 44100
rng = np.random.default_rng(16)
T = 40
beat = 0.625
tau = 2 * np.pi
Y = np.zeros((sr * T, 2))
D = np.zeros_like(Y)


def env(t, rate):
    return 1 - np.exp(-rate * t)


def add(sec, x, pan=0, fx=0):
    st = int(round(sec * sr))
    n = min(len(x), len(Y) - st)
    if n < 1:
        return
    a = x[:n, None] * np.sqrt([1 - pan, 1 + pan])
    Y[st : st + n] += a
    D[st : st + n] += a * fx


def time(d):
    return np.arange(int(d * sr)) / sr


def filt(x, f, typ="lowpass"):
    return sosfilt(butter(2, f, fs=sr, btype=typ, output="sos"), x)


def note(s, key, d, level, pan=0, mode="ep", fx=0.08):
    f = 440 * 2 ** ((key - 69) / 12)
    t = time(d + 1.5)
    angle = f * tau * t
    damp = np.exp(-np.clip(t - d, 0, None) * (15 if mode == "bass" else 5))
    if mode == "ep":
        y = (
            np.sin(angle + 1.2 * np.exp(-10 * t) * np.sin(2.005 * angle))
            + 0.26 * np.sin(angle * 2.001) * np.exp(-3 * t)
            + 0.05 * np.sin(angle * 4.03) * np.exp(-8 * t)
        )
        y *= env(t, 110) * np.exp(-t * 1.1) * (0.91 + 0.09 * np.cos(tau * 3.2 * t))
    if mode == "lead":
        y = (
            np.sin(angle + 0.72 * np.exp(-9 * t) * np.sin(angle * 3.001))
            + 0.28 * np.sin(angle * 2.003) * np.exp(-3 * t)
            + 0.09 * np.sin(angle * 5.04) * np.exp(-10 * t)
        )
        y *= env(t, 390) * np.exp(-t * 2.8)
    if mode == "pad":
        y = (
            (np.sin(angle * 0.998) + np.sin(angle * 1.002) + 0.25 * np.sin(2 * angle))
            * env(t, 3)
            * 0.55
        )
    if mode == "bass":
        phase = angle + 0.3 * env(t, 34)
        y = (
            np.tanh(
                1.4
                * (np.sin(phase) + 0.25 * np.sin(2 * phase) + 0.08 * np.sin(3 * phase))
            )
            * env(t, 83)
            * np.exp(-t * 1.05)
        )
    add(s, level * y * damp, pan, fx)


def hit(s, typ, v=1):
    t = time(0.45)
    n = rng.standard_normal(len(t))
    if typ == "kick":
        add(
            s,
            v
            * (
                0.5 * np.sin(tau * (51 * t + 0.98 * env(t, 98))) * np.exp(-10 * t)
                + 0.023 * n * np.exp(-220 * t)
            )
            * env(t, 1200),
        )
    elif typ == "snare":
        snap = sum(
            env(np.maximum(0, t - k), 1800) * np.exp(-60 * np.maximum(0, t - k))
            for k in (0, 0.008, 0.014)
        )
        y = filt(n, [800, 7900], "bandpass") * (
            snap * 0.039 + 0.096 * np.exp(-20 * t)
        ) + 0.073 * np.sin(197 * tau * t) * np.exp(-38 * t)
        add(s, y * v, 0.09, 0.23)
    elif typ == "hat":
        add(s, 0.048 * v * filt(n, 7500, "highpass") * np.exp(-64 * t), -0.26, 0.05)
    elif typ == "tic":
        add(
            s,
            0.034
            * v
            * (np.sin(t * 1390 * tau) + np.sin(t * 1732 * tau))
            * np.exp(-84 * t),
            0.38,
            0.32,
        )


seq = [
    (41, [53, 57, 60, 64, 67]),
    (40, [52, 55, 59, 62, 67]),
    (38, [50, 53, 57, 60, 64]),
    (43, [53, 57, 59, 62, 67]),
    (36, [52, 55, 59, 62, 64]),
    (45, [55, 59, 60, 64, 67]),
    (38, [50, 53, 57, 60, 64]),
    (43, [53, 57, 60, 62, 67]),
]
phrase = [
    (0, 76, 0.75),
    (1, 79, 0.35),
    (1.52, 83, 0.9),
    (2.75, 81, 0.45),
    (3.5, 79, 1.2),
]
for b in range(16):
    s = b * 2.5
    root, chord = seq[b % 8]
    for j, k in enumerate(chord):
        note(
            s + j * 0.014,
            k,
            1.98,
            0.07 if b < 14 else 0.055,
            (j - 2) * 0.15,
            "ep",
            0.19,
        )
        if b not in (0, 1, 8, 9, 15):
            note(s + 0.05, k, 2.23, 0.022, (-1) ** j * 0.53, "pad", 0.32)
    if b in [1, 3, 4, 5, 6, 7, 10, 11, 12, 13]:
        for j, k in enumerate(chord[1:4]):
            note(s + 1.71 + j * 0.012, k, 0.47, 0.032, -0.23, "ep", 0.18)
    if b in [0, 1, 2, 8, 9, 15]:
        continue
    for start, k, d in [(0, root, 1.45), (1.8, root + 12, 0.35), (2.5, root, 0.95)]:
        note(s + start * beat, k, d * beat, 0.184 if b >= 10 else 0.132, mode="bass")
    if b < 4 or b == 14:
        continue
    for step in [0, 2.5] if b % 2 == 0 else [0, 1.75, 2.5, 3.53]:
        hit(s + step * beat, "kick", 0.93 if step == 0 else 0.78)
    for step in [1, 3]:
        hit(s + step * beat + 0.012, "snare", 1 if b >= 10 else 0.8)
    for i in range(8):
        hit(s + beat * (i / 2 + 0.042 * (i % 2)), "hat", 0.82 if i % 2 == 0 else 0.47)
    if b >= 10:
        for step in [0.75, 2.75, 3.75]:
            hit(s + step * beat, "tic")
for base in [5, 25]:
    for i, (start, k, d) in enumerate(phrase):
        note(
            base + start * beat,
            k,
            d * beat,
            0.127,
            [-0.13, 0, 0.08, 0.12, 0][i],
            "lead",
            0.38,
        )
    for start, k, d in [(0.5, 76, 0.7), (1.52, 74, 0.55), (2.25, 72, 1.5)]:
        note(base + 2.5 + start * beat, k, d * beat, 0.10, 0.08, "lead", 0.43)
for base in (10, 30):
    for j, (p, k) in enumerate(
        [
            (0, 79),
            (0.75, 76),
            (1.5, 74),
            (2.5, 72),
            (4, 71),
            (4.75, 74),
            (5.5, 76),
            (7, 72),
        ]
    ):
        note(base + p * beat, k, 0.53, 0.10, -0.08, "lead", 0.32)
    for p, k in [(8, 69), (9, 72), (9.75, 76), (10.5, 79), (12.5, 76), (14, 74)]:
        note(base + p * beat, k, 0.52, 0.098, 0.07, "lead", 0.46)
for s, k in [(2.5, 72), (3.45, 71), (20, 72), (21.875, 67), (23.125, 71)]:
    note(s, k, 0.84, 0.078, 0.34, "lead", 0.6)
for d, g in ((0.3125, 0.36), (0.46875, 0.53), (0.9375, 0.22), (1.40625, 0.12)):
    n = int(sr * d)
    Y[n:] += D[:-n, ::-1] * g
for i in range(32):
    n = int(sr * (0.02 + (i / 31) ** 1.5 * 1.8))
    Y[n:, i % 2] += D[:-n, (i // 2) % 2] * rng.uniform(-0.13, 0.13) * np.exp(-i * 0.055)
t = time(T)
for j in [0, 1]:
    Y[:, j] += (
        0.009
        * filt(rng.standard_normal(len(t)), [450, 3100], "bandpass")
        * (1 + 0.5 * np.sin(0.69 * t + j))
    )
Y = np.tanh(Y * 1.7)
Y *= np.minimum(np.clip((T - t) / 2.0, 0, 1), np.clip(t / 0.09, 0, 1))[:, None]
wavfile.write(
    Path(__file__).with_name("night.wav"), sr, (Y / abs(Y).max() * 29800).astype("<i2")
)
