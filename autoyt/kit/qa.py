"""Automatic quality check of a rendered video before it is published.

Looks for: missing audio/video stream, wrong size or length, black screens, frozen picture, long silences,
too quiet / too loud audio, blank or blurry frames, missing subtitles. Each problem names the shot (scene
picture or graphic clip) it comes from when possible, so build.fix() can re-render just that part.
"""
import json
import logging
import re
import subprocess

import cv2
import numpy as np

log = logging.getLogger("autoyt.qa")


def _probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                         capture_output=True, text=True)
    return json.loads(out.stdout or "{}")


def _detect(path, args, pattern):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, *args, "-f", "null", "-"],
                       capture_output=True, text=True)
    return re.findall(pattern, r.stderr)


def _shot_at(shots, t):
    cur = None
    for s in shots or []:
        if s["start"] <= t:
            cur = s
    return cur


def check(path, kind, shots=None, ass=None):
    """kind: 'long' or 'short'. Returns a list of {problem, t, shot} dicts (empty = OK)."""
    probs = []

    def add(problem, t=None):
        sh = _shot_at(shots, t) if t is not None else None
        probs.append({"problem": problem, "t": t, "shot": sh["path"] if sh else None})

    info = _probe(path)
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v:
        add("no video stream")
        return probs
    if not a:
        add("no audio stream")
    dur = float(info.get("format", {}).get("duration", 0))
    W, H = int(v["width"]), int(v["height"])
    if kind == "long":
        if (W, H) != (1920, 1080):
            add(f"long video is {W}x{H}, expected 1920x1080")
        if dur < 8 * 60:
            add(f"long video too short: {dur / 60:.1f} min")
    else:
        if (W, H) != (1080, 1920):
            add(f"short is {W}x{H}, expected 1080x1920")
        if dur > 60:
            add(f"short too long: {dur:.1f}s")
        if dur < 15:
            add(f"short too short: {dur:.1f}s")

    # black screens (> 0.8 s) and frozen picture (> 7 s; every shot moves)
    for s, e in _detect(path, ["-vf", "blackdetect=d=0.8:pix_th=0.06", "-an"],
                        r"black_start:([\d.]+) black_end:([\d.]+)"):
        add(f"black screen {float(s):.1f}-{float(e):.1f}s", float(s))
    for s in _detect(path, ["-vf", "freezedetect=n=0.0008:d=7", "-an"], r"freeze_start: ([\d.]+)"):
        if float(s) < dur - 8:  # the end card may hold still
            add(f"frozen picture from {float(s):.1f}s", float(s))
    if a:
        for s, d in _detect(path, ["-af", "silencedetect=n=-45dB:d=4", "-vn"],
                            r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)"):
            st = float(s) - float(d)
            if st < dur - 6:
                add(f"silence of {float(d):.1f}s at {st:.1f}s", st)
        mv = _detect(path, ["-af", "volumedetect", "-vn"], r"mean_volume: (-?[\d.]+) dB")
        if mv and not (-30 <= float(mv[0]) <= -8):
            add(f"audio level {float(mv[0]):.1f} dB is off")

    # sample frames: blank (no detail) or blurry compared with the rest of the video
    cap = cv2.VideoCapture(path)
    step = 5.0 if kind == "long" else 2.0
    samples = []
    t = 1.5
    while t < dur - 1:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        if not ok:
            add(f"unreadable frame at {t:.1f}s", t)
            break
        g = cv2.cvtColor(cv2.resize(fr, (W // 2, H // 2)), cv2.COLOR_BGR2GRAY)
        samples.append((t, float(cv2.Laplacian(g, cv2.CV_64F).var()), float(g.std()), float(g.mean())))
        t += step
    cap.release()
    if samples:
        med = float(np.median([s[1] for s in samples]))
        for t, sharp, std, mean in samples:
            if std < 4 and mean > 20:
                add(f"blank frame at {t:.1f}s", t)
            elif sharp < max(6.0, med * 0.03):
                add(f"blurry frame at {t:.1f}s (sharpness {sharp:.0f} vs median {med:.0f})", t)

    if ass:
        n = sum(1 for line in open(ass, encoding="utf-8") if line.startswith("Dialogue:"))
        if n < (20 if kind == "long" else 4):
            add(f"too few subtitle lines ({n})")
    for p in probs:
        log.warning("QA %s: %s%s", kind, p["problem"], f" [{p['shot']}]" if p["shot"] else "")
    if not probs:
        log.info("QA %s: OK (%.1f min, %dx%d)", kind, dur / 60, W, H)
    return probs


def check_image(path, w=None, h=None):
    im = cv2.imread(path)
    if im is None:
        return ["unreadable"]
    out = []
    if w and (im.shape[1], im.shape[0]) != (w, h):
        out.append(f"size {im.shape[1]}x{im.shape[0]}")
    if im.std() < 6:
        out.append("blank")
    return out
