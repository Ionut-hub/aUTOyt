"""Score + ambience/SFX bed (rain, thunder, jungle insects, wind) mixed under the Kokoro voice."""
import os
import subprocess

import numpy as np
import soundfile as sf

from .. import sound

SR = 44100


def _lp(x, cutoff):
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    spec *= 1 / np.sqrt(1 + (f / cutoff) ** 4)
    return np.fft.irfft(spec, len(x))


def _hp(x, cutoff):
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    spec *= 1 / np.sqrt(1 + (cutoff / np.maximum(f, 1)) ** 4)
    return np.fft.irfft(spec, len(x))


def _rain(n, rng):
    x = _hp(_lp(rng.standard_normal(n), 6000), 400) * 0.25
    drops = np.zeros(n)
    idx = rng.integers(0, n, n // 300)
    drops[idx] = rng.uniform(-1, 1, len(idx))
    drops = _hp(np.convolve(drops, np.exp(-np.arange(200) / 25), "same"), 1500) * 0.4
    return x + drops


def _thunder(rng, secs=5.0):
    n = int(secs * SR)
    t = np.arange(n) / SR
    x = _lp(rng.standard_normal(n), 220) * np.exp(-t * 0.9) * (1 + 0.6 * np.sin(2 * np.pi * 1.7 * t))
    x[: int(0.08 * SR)] += _lp(rng.standard_normal(int(0.08 * SR)), 2500) * 0.6
    return x / (np.abs(x).max() + 1e-9)


def _insects(n, rng):
    t = np.arange(n) / SR
    x = np.zeros(n)
    for k in range(5):
        f = rng.uniform(3800, 6500)
        rate = rng.uniform(9, 24)
        am = (np.sin(2 * np.pi * rate * t + rng.uniform(0, 6)) > 0.2).astype(float)
        am = np.convolve(am, np.ones(60) / 60, "same")
        slow = 0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(0.03, 0.09) * t + rng.uniform(0, 6))
        x += np.sin(2 * np.pi * f * t) * am * slow * 0.12
    # distant birds: short chirps
    for _ in range(int(n / SR / 4)):
        s = rng.integers(0, max(1, n - SR))
        L = int(SR * rng.uniform(0.08, 0.2))
        tt = np.arange(L) / SR
        f0 = rng.uniform(1800, 3200)
        x[s:s + L] += np.sin(2 * np.pi * (f0 + 1500 * tt / tt[-1]) * tt) * np.hanning(L) * 0.15
    return x


def _wind(n, rng):
    t = np.arange(n) / SR
    return _lp(rng.standard_normal(n), 500) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.07 * t)) * 0.6


def ambience(shots, total, out_wav, seed=1):
    """shots: [{start, dur, amb: ['rain','thunder','jungle','wind']}]"""
    rng = np.random.default_rng(seed)
    n = int(total * SR) + SR
    bed = np.zeros(n)
    for s in shots:
        amb = s.get("amb") or []
        if not amb:
            continue
        a, b = int(s["start"] * SR), min(n, int((s["start"] + s["dur"] + 0.8) * SR))
        L = b - a
        if L <= SR // 2:
            continue
        x = np.zeros(L)
        if "rain" in amb:
            x += _rain(L, rng)
        if "jungle" in amb:
            x += _insects(L, rng)
        if "wind" in amb:
            x += _wind(L, rng)
        if "thunder" in amb:
            for tt in rng.uniform(0.3, max(0.4, L / SR - 4), 2):
                th = _thunder(rng)
                i = int(tt * SR)
                m = min(len(th), L - i)
                x[i:i + m] += th[:m] * 0.9
        fade = np.ones(L)
        k = min(L // 3, int(0.8 * SR))
        fade[:k] = np.linspace(0, 1, k)
        fade[-k:] = np.linspace(1, 0, k)
        bed[a:b] += x * fade
    # transition SFX: soft whoosh into new scenes, a low impact under the first words of a Short
    cache = {}
    for s in shots:
        kind = s.get("sfx")
        if kind not in ("whoosh", "impact"):
            continue
        if kind not in cache:
            f = os.path.join(os.path.dirname(out_wav), f"sfx_{kind}.wav")
            (sound.whoosh(f, 0.9, seed=7) if kind == "whoosh" else sound.impact(f))
            x, _ = sf.read(f)
            cache[kind] = (x.mean(1) if x.ndim > 1 else x) * (0.55 if kind == "whoosh" else 0.9)
        x = cache[kind]
        i = max(0, int((s["start"] - (0.45 if kind == "whoosh" else 0.0)) * SR))
        m = min(len(x), n - i)
        if m > 0:
            bed[i:i + m] += x[:m]
    bed /= max(1.0, np.abs(bed).max())
    sf.write(out_wav, np.stack([bed, bed], 1).astype(np.float32), SR)
    return out_wav


def mix(voice_wav, shots, total, mood, work, out_m4a, music_db=-21, amb_db=-17):
    music = sound.music_track(mood, work)
    amb = ambience(shots, total, os.path.join(work, "amb.wav"))
    filt = (f"[0:a]aresample={SR},aformat=channel_layouts=stereo,apad=whole_dur={total:.3f},asplit=2[v][key];"
            f"[1:a]aresample={SR},aformat=channel_layouts=stereo,atrim=0:{total:.3f},volume={music_db}dB,"
            f"afade=t=in:d=2,afade=t=out:st={max(0, total - 5):.3f}:d=5[m];"
            f"[m][key]sidechaincompress=threshold=0.04:ratio=3:attack=40:release=700[md];"
            f"[2:a]aresample={SR},atrim=0:{total:.3f},volume={amb_db}dB[a];"
            f"[v][md][a]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", voice_wav, "-stream_loop", "-1", "-i", music, "-i", amb,
                    "-filter_complex", filt, "-map", "[out]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out_m4a],
                   check=True)
    return out_m4a
