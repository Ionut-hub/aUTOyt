"""Background music + sound effects.

If you drop royalty-free tracks into assets/music/<mood>/ (e.g. from the YouTube Audio Library),
they are used. Otherwise a soft cinematic ambient score is generated, so there is never a copyright claim.
"""
import glob
import os
import random
import wave

import numpy as np

from . import config

SR = 44100

# chord roots (semitones from A2) and qualities per mood
MOODS = {
    "mysterious": ([0, 3, 8, 7], "min", 55.0),
    "tense": ([0, 1, 0, 6], "min", 55.0),
    "melancholic": ([0, 8, 3, 10], "min", 55.0),
    "epic": ([0, 8, 3, 10], "min", 55.0),
    "calm": ([0, 5, 9, 7], "maj", 65.41),
    "uplifting": ([0, 7, 9, 5], "maj", 65.41),
}


def _write_wav(path, x):
    x = np.clip(x, -1, 1)
    st = np.stack([x, x], axis=1) if x.ndim == 1 else x
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())


def _reverb(x, seconds=3.0, mix=0.45, seed=1):
    rng = np.random.default_rng(seed)
    n = int(SR * seconds)
    ir = rng.standard_normal(n) * np.exp(-np.linspace(0, 7, n))
    ir /= np.sqrt((ir ** 2).sum())
    size = 1 << int(np.ceil(np.log2(len(x) + n)))
    wet = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[: len(x)]
    return (1 - mix) * x + mix * wet


def _lowpass(x, cutoff):
    size = len(x)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(size, 1 / SR)
    spec *= 1 / np.sqrt(1 + (f / cutoff) ** 4)
    return np.fft.irfft(spec, size)


def generate_score(mood: str, out_wav: str, seconds: float = 96.0, seed: int | None = None):
    rng = np.random.default_rng(seed)
    roots, quality, base = MOODS.get(mood, MOODS["mysterious"])
    third = 3 if quality == "min" else 4
    chord_len = 8.0
    n = int(SR * seconds)
    t = np.arange(n) / SR
    out = np.zeros(n)
    nchords = int(np.ceil(seconds / chord_len))
    for i in range(nchords):
        root = roots[i % len(roots)]
        s, e = int(i * chord_len * SR), min(n, int((i + 1) * chord_len * SR + 2 * SR))
        seg_t = t[s:e] - t[s]
        env = np.minimum(1, seg_t / 2.5) * np.minimum(1, np.maximum(0, (e - s) / SR - seg_t) / 2.5)
        for interval, amp in [(0, 0.5), (third, 0.35), (7, 0.35), (12, 0.25), (12 + third, 0.12)]:
            f = base * 2 ** ((root + interval) / 12)
            for det in (-0.12, 0.12):
                ff = f * 2 ** (det / 12)
                out[s:e] += amp * env * np.sin(2 * np.pi * ff * seg_t + rng.uniform(0, 6.28)) \
                    * (0.85 + 0.15 * np.sin(2 * np.pi * 0.11 * seg_t))
        # sub drone
        f0 = base / 2 * 2 ** (root / 12)
        out[s:e] += 0.35 * env * np.sin(2 * np.pi * f0 * seg_t)
    if mood == "epic":  # slow heartbeat-like low pulses
        for k in np.arange(0, seconds, 2.0):
            s = int(k * SR)
            m = min(n - s, int(0.6 * SR))
            tt = np.arange(m) / SR
            out[s:s + m] += 0.8 * np.sin(2 * np.pi * 48 * tt) * np.exp(-tt * 7)
    if mood in ("mysterious", "tense"):
        out += 0.05 * _lowpass(rng.standard_normal(n), 400)  # airy texture
    out = _lowpass(out, 2200 if mood != "uplifting" else 3500)
    out = _reverb(out)
    # seamless loop: crossfade tail into head
    fade = int(SR * 4)
    out[:fade] = out[:fade] * np.linspace(0, 1, fade) + out[-fade:] * np.linspace(1, 0, fade)
    out = out[:-fade]
    out /= np.max(np.abs(out)) + 1e-9
    _write_wav(out_wav, out * 0.8)
    return out_wav


def music_track(mood: str, work: str) -> str:
    music_dir = os.path.join(config.ASSETS_DIR, "music")
    files = glob.glob(os.path.join(music_dir, mood, "*.mp3")) + glob.glob(os.path.join(music_dir, mood, "*.wav"))
    if not files:
        files = glob.glob(os.path.join(music_dir, "*.mp3")) + glob.glob(os.path.join(music_dir, "*.wav"))
    if files:
        return random.choice(files)
    return generate_score(mood, os.path.join(work, f"score_{mood}.wav"), seed=random.randint(0, 1 << 30))


def whoosh(out_wav: str, seconds: float = 1.2, seed: int = 0) -> str:
    rng = np.random.default_rng(seed)
    n = int(SR * seconds)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    # sweep a resonant band from low to high and back down
    spec = np.fft.rfft(noise)
    f = np.fft.rfftfreq(n, 1 / SR)
    spec *= 1 / (1 + (f / 1800) ** 2)
    x = np.fft.irfft(spec, n)
    env = np.sin(np.pi * t / seconds) ** 3
    x = x * env
    x = _reverb(x, 1.2, 0.3, seed)
    x /= np.max(np.abs(x)) + 1e-9
    _write_wav(out_wav, x * 0.5)
    return out_wav


def impact(out_wav: str) -> str:
    n = int(SR * 3)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * (60 * np.exp(-t * 1.5) + 30) * t) * np.exp(-t * 2.2)
    x += 0.2 * _lowpass(np.random.default_rng(3).standard_normal(n), 300) * np.exp(-t * 4)
    x = _reverb(x, 2.5, 0.35)
    x /= np.max(np.abs(x)) + 1e-9
    _write_wav(out_wav, x * 0.7)
    return out_wav
