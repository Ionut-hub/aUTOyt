"""Ken Burns motion, crossfades, rain / lightning / dust effects, burned subtitles, x264 in parallel chunks."""
import json
import math
import os
import subprocess
from multiprocessing import Pool

import cv2
import numpy as np

FPS = 30
XF = 0.8  # crossfade seconds


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class Shot:
    def __init__(self, d, W, H):
        self.d, self.W, self.H = d, W, H
        self.kind = d["kind"]
        self.start, self.dur = d["start"], d["dur"]
        self.img = None
        self.cap = None
        self.cap_pos = -1

    def frame(self, t):
        """t = seconds since shot start."""
        W, H = self.W, self.H
        if self.kind == "clip":
            n = int(round(t * FPS))
            if self.cap is None:
                self.cap = cv2.VideoCapture(self.d["path"])
                self.total = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
                self.last = None
            n = min(n, max(0, self.total - 1))
            if n != self.cap_pos + 1:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, n)
            ok, fr = self.cap.read()
            self.cap_pos = n
            if ok:
                if fr.shape[1] != W:
                    fr = cv2.resize(fr, (W, H), interpolation=cv2.INTER_AREA)
                self.last = fr
            return self.last if self.last is not None else np.zeros((H, W, 3), np.uint8)
        if self.img is None:
            self.img = cv2.imread(self.d["path"])
        im = self.img
        ih, iw = im.shape[:2]
        p = ease(t / (self.dur + XF))
        move = self.d.get("move", "in")
        base = min(iw / W, ih / H)  # crop scale that exactly fits
        z0, z1 = {"in": (1.0, 1.18), "out": (1.18, 1.0), "left": (1.12, 1.12), "right": (1.12, 1.12),
                  "up": (1.1, 1.14), "down": (1.14, 1.1)}.get(move, (1.0, 1.15))
        z = z0 + (z1 - z0) * p
        if self.d.get("punch"):
            z *= 1 + 0.06 * (1 - ease(t / 0.35))  # small snap-in at the cut
        cw, ch = W * base / z, H * base / z
        fx, fy = self.d.get("focus", [0.5, 0.5])
        mx, my = iw - cw, ih - ch
        cx, cy = fx * iw, fy * ih
        if move == "left":
            cx = (0.62 - 0.24 * p) * iw
        elif move == "right":
            cx = (0.38 + 0.24 * p) * iw
        elif move == "up":
            cy = (0.62 - 0.2 * p) * ih
        elif move == "down":
            cy = (0.4 + 0.2 * p) * ih
        x0 = min(max(cx - cw / 2, 0), mx)
        y0 = min(max(cy - ch / 2, 0), my)
        s = W / cw
        M = np.float32([[s, 0, -x0 * s], [0, s, -y0 * s]])
        return cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    def close(self):
        if self.cap is not None:
            self.cap.release()
        self.cap, self.img = None, None


def _fx(frame, fx, t, W, H, seed):
    if not fx:
        return frame
    rng = np.random.default_rng(seed)
    if "flash" in fx:
        # lightning: a few bright pulses
        times = rng.uniform(0.5, 9, 3)
        a = sum(max(0.0, 1 - abs(t - tt) * 7) * (0.9 if k % 2 == 0 else 0.5) for k, tt in enumerate(times))
        if a > 0.01:
            frame = cv2.addWeighted(frame, 1.0, np.full_like(frame, (255, 235, 220)), min(0.6, a * 0.45), 0)
    if "rain" in fx:
        n = 260
        xs = rng.uniform(-0.2, 1.1, n) * W
        sp = rng.uniform(1.6, 2.6, n) * H
        ph = rng.uniform(0, 1, n) * H
        L = rng.uniform(0.03, 0.07, n) * H
        layer = np.zeros_like(frame)
        y = (ph + sp * t) % (H * 1.1) - 0.05 * H
        x = xs + 0.25 * y
        for i in range(n):
            cv2.line(layer, (int(x[i]), int(y[i])), (int(x[i] + 0.25 * L[i]), int(y[i] + L[i])), (200, 205, 210), 1, cv2.LINE_AA)
        frame = cv2.add(frame, (layer * 0.45).astype(np.uint8))
    if "snow" in fx:
        n = 220
        bx, ph = rng.uniform(0, 1, n) * W, rng.uniform(0, 1, n) * H
        sp = rng.uniform(0.05, 0.16, n) * H
        sz = rng.uniform(1.2, 3.6, n) * (min(W, H) / 1080)
        layer = np.zeros_like(frame)
        y = (ph + sp * t) % H
        x = (bx + np.sin(t * 0.8 + ph) * 25 + t * 12) % W
        for i in range(n):
            cv2.circle(layer, (int(x[i]), int(y[i])), max(1, int(sz[i])), (235, 235, 240), -1, cv2.LINE_AA)
        frame = cv2.add(frame, (layer * 0.7).astype(np.uint8))
    if "dust" in fx or "fireflies" in fx:
        ff = "fireflies" in fx
        n = 40 if ff else 30
        bx, by = rng.uniform(0, 1, n) * W, rng.uniform(0, 1, n) * H
        ph = rng.uniform(0, 6.28, n)
        layer = np.zeros_like(frame)
        for i in range(n):
            x = bx[i] + math.sin(t * 0.4 + ph[i]) * 40 + t * (6 if not ff else 0)
            y = by[i] + math.cos(t * 0.3 + ph[i]) * 30 - t * (4 if not ff else 0)
            a = (0.5 + 0.5 * math.sin(t * (2.5 if ff else 0.8) + ph[i]))
            col = (90, 230, 255) if ff else (120, 135, 145)
            cv2.circle(layer, (int(x) % W, int(y) % H), 3 if ff else 2, tuple(int(c * a) for c in col), -1, cv2.LINE_AA)
        if ff:
            layer = cv2.GaussianBlur(layer, (0, 0), 3) * 3
            layer = np.clip(layer, 0, 255).astype(np.uint8)
        frame = cv2.add(frame, layer)
    return frame


def _overlay(frame, ov, t, t0, t1, W, H, short):
    """LIKE / SUBSCRIBE card sliding in at the end."""
    if ov is None or t < t0 or t > t1:
        return frame
    a = min(1.0, (t - t0) / 0.5, (t1 - t) / 0.5)
    oh, ow = ov.shape[:2]
    slide = int((1 - ease(min(1, (t - t0) / 0.6))) * 80)
    x = (W - ow) // 2
    y = (int(H * 0.16) if short else int(H * 0.08)) + slide
    roi = frame[y:y + oh, x:x + ow].astype(np.float32)
    alpha = ov[:, :, 3:4].astype(np.float32) / 255 * a
    frame[y:y + oh, x:x + ow] = (roi * (1 - alpha) + ov[:, :, :3] * alpha).astype(np.uint8)
    return frame


def _render_chunk(args):
    shots_d, f0, f1, W, H, out, ass, crf, preset, ov_path, ov_t, short = args
    shots = [Shot(d, W, H) for d in shots_d]
    ov = cv2.imread(ov_path, cv2.IMREAD_UNCHANGED) if ov_path else None
    grain = [np.random.default_rng(k).normal(0, 2.5, (H // 2, W // 2)).astype(np.float32) for k in range(6)]
    grain = [cv2.resize(g, (W, H)).astype(np.int16)[:, :, None] for g in grain]
    vf = []
    if ass:
        vf = ["-vf", f"ass={ass}:fontsdir={os.path.join(os.path.dirname(__file__), '..', '..', 'assets', 'fonts')}"]
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", *vf, "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
                          "-threads", "2", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    k = 0
    # long video: soft dark gradient behind the captions so they stay readable on bright pictures
    # soft vignette on every frame (the cinematic look of documentary channels)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    rr = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    vign = (1 - 0.28 * np.clip((rr - 0.55) / 0.85, 0, 1) ** 1.6)[:, :, None].astype(np.float32)
    shade = None
    if ass and not short:
        g = np.ones((H, 1, 1), np.float32)
        y0 = int(H * 0.74)
        g[y0:, 0, 0] = 1 - 0.45 * ((np.arange(H - y0) / (H - y0)) ** 1.3)
        shade = g
    for f in range(f0, f1):
        t = f / FPS
        while k < len(shots) and shots[k].start <= t:
            k += 1
        # shots visible: the last started, and the previous one while crossfading
        cur = shots[k - 1] if k else shots[0]
        fr = cur.frame(t - cur.start)
        fr = _fx(fr, cur.d.get("fx"), t - cur.start, W, H, cur.d.get("seed", 0))
        if k >= 2:
            prev = shots[k - 2]
            dt = t - cur.start
            xf = cur.d.get("xf", XF)
            if dt < xf:
                pf = prev.frame(t - prev.start)
                pf = _fx(pf, prev.d.get("fx"), t - prev.start, W, H, prev.d.get("seed", 0))
                fr = cv2.addWeighted(pf, 1 - ease(dt / xf), fr, ease(dt / xf), 0)
            elif prev.img is not None or prev.cap is not None:
                prev.close()
        fr = fr * vign
        if shade is not None:
            fr = fr * shade
        fr = fr.astype(np.uint8)
        fr = np.clip(fr.astype(np.int16) + grain[f % 6], 0, 255).astype(np.uint8)
        if cur.d.get("flash_in") and 0 <= t - cur.start < 0.18:
            a = 1 - (t - cur.start) / 0.18
            fr = cv2.addWeighted(fr, 1 - 0.55 * a, np.full_like(fr, 255), 0.55 * a, 0)
        if ov is not None:
            fr = _overlay(fr, ov, t, ov_t[0], ov_t[1], W, H, short)
        p.stdin.write(fr.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg chunk failed")
    return out


def _shift_ass(ass, offset, out):
    def ts(s):
        h, m, x = s.split(":")
        v = int(h) * 3600 + int(m) * 60 + float(x) - offset
        v = max(0, v)
        return f"{int(v // 3600)}:{int(v % 3600 // 60):02d}:{v % 60:05.2f}"
    lines = []
    for line in open(ass, encoding="utf-8"):
        if line.startswith("Dialogue:"):
            parts = line.split(",", 9)
            parts[1], parts[2] = ts(parts[1]), ts(parts[2])
            line = ",".join(parts)
        lines.append(line)
    open(out, "w", encoding="utf-8").writelines(lines)
    return out


def render(shots, total, W, H, out, work, ass=None, chunks=4, crf=21, preset="veryfast", overlay=None, overlay_t=(0, 0), short=False):
    nf = int(math.ceil(total * FPS))
    # cut chunks at shot starts (outside crossfades) close to equal sizes
    starts = sorted(int(s["start"] * FPS) for s in shots)
    cuts = [0]
    for c in range(1, chunks):
        target = nf * c // chunks
        cuts.append(min(starts, key=lambda s: abs(s - target)))
    cuts = sorted(set(cuts)) + [nf]
    jobs = []
    for i in range(len(cuts) - 1):
        f0, f1 = cuts[i], cuts[i + 1]
        t0, t1 = f0 / FPS, f1 / FPS
        sub = [s for s in shots if s["start"] < t1 and s["start"] + s["dur"] + XF + 0.5 > t0 - XF]
        sub = [dict(s, start=s["start"] - t0) for s in sub]
        cass = _shift_ass(ass, t0, os.path.join(work, f"chunk{i}.ass")) if ass else None
        jobs.append((sub, 0, f1 - f0, W, H, os.path.join(work, f"chunk{i}.mp4"), cass, crf, preset, overlay,
                     (overlay_t[0] - t0, overlay_t[1] - t0), short))
    # shots that started before t0 need correct local start; handled by shift above (negative start ok)
    with Pool(len(jobs)) as pool:
        parts = pool.map(_render_chunk, jobs)
    lst = os.path.join(work, "chunks.txt")
    open(lst, "w").write("".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out], check=True)
    return out
