"""Animated documentary graphics: maps with a location pin, big dates, counting statistics, timelines.

Each graphic is drawn frame by frame with Pillow and piped into ffmpeg.
"""
import json
import logging
import math
import os
import subprocess

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config

log = logging.getLogger(__name__)

FONTS = os.path.join(config.ASSETS_DIR, "fonts")
SERIF = os.path.join(FONTS, "DejaVuSerif-Bold.ttf")
SANS_B = os.path.join(FONTS, "InterDisplay-Bold.otf")
SANS_M = os.path.join(FONTS, "InterDisplay-Medium.otf")
GOLD = (226, 183, 98)
WHITE = (245, 240, 230)
OCEAN = (10, 24, 38)
LAND = (66, 74, 62)
LAND_EDGE = (150, 132, 92)
NE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"

_land_cache = {}


def ease(t):  # ease-in-out cubic
    t = min(1, max(0, t))
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out(t):
    t = min(1, max(0, t))
    return 1 - (1 - t) ** 3


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)


# ------------------------------------------------------------------ plumbing
def _pipe(out, w, h, frames, draw_frame):
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{w}x{h}", "-r", str(config.FPS), "-i", "-",
                          "-vf", f"fade=t=in:d=0.35,fade=t=out:st={max(0, frames / config.FPS - 0.35):.3f}:d=0.35",
                          "-c:v", "libx264", "-preset", config.X264_PRESET, "-crf", str(config.X264_CRF),
                          "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for i in range(frames):
        p.stdin.write(draw_frame(i / max(1, frames - 1), i).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed while rendering a graphic")


def _background(bg_path, w, h):
    if bg_path and os.path.exists(bg_path):
        try:
            im = Image.open(bg_path).convert("RGB")
            s = max(w * 1.1 / im.width, h * 1.1 / im.height)
            im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
            im = im.crop(((im.width - int(w * 1.1)) // 2, (im.height - int(h * 1.1)) // 2,
                          (im.width + int(w * 1.1)) // 2, (im.height + int(h * 1.1)) // 2))
            im = im.filter(ImageFilter.GaussianBlur(18))
            return Image.blend(im, Image.new("RGB", im.size, (8, 10, 14)), 0.68)
        except Exception as e:  # unreadable image: plain background
            log.warning("bg image failed: %s", e)
    im = Image.new("RGB", (int(w * 1.1), int(h * 1.1)), (12, 16, 22))
    return im


def _bg_frame(bg, w, h, t):
    dx = int((bg.width - w) * t)
    return bg.crop((dx, (bg.height - h) // 2, dx + w, (bg.height - h) // 2 + h)).copy()


def fit(path, size, text, maxw):
    """Largest font (up to size) in which text fits maxw pixels, so long dates/numbers never run off screen."""
    f = font(path, size)
    while size > 12 and f.getlength(text) > maxw:
        size = int(size * 0.92)
        f = font(path, size)
    return f


def _shadow_text(d, xy, text, f, fill, anchor="mm", alpha_fill=None):
    x, y = xy
    d.text((x + 3, y + 4), text, font=f, fill=(0, 0, 0), anchor=anchor)
    d.text((x, y), text, font=f, fill=alpha_fill or fill, anchor=anchor)


def _mix(c, a):  # fade a colour in from black-ish background
    return tuple(int(v * a) for v in c)


# ------------------------------------------------------------------ date / stat
def render_date(spec, frames, w, h, out, bg_path=None):
    bg = _background(bg_path, w, h)
    year, title = spec.get("value", ""), spec.get("title", "")
    big = fit(SERIF, int(h * 0.22), year, w * 0.86)
    cap = fit(SANS_M, int(h * 0.045), title, w * 0.86)

    def frame(t, i):
        im = _bg_frame(bg, w, h, t)
        d = ImageDraw.Draw(im)
        a = ease_out(t / 0.25)
        y = h * 0.46 + (1 - a) * h * 0.03
        _shadow_text(d, (w / 2, y), year, big, None, alpha_fill=_mix(WHITE, a))
        lw = ease(min(1, max(0, (t - 0.12) / 0.3))) * w * 0.18
        d.rectangle([w / 2 - lw, h * 0.6, w / 2 + lw, h * 0.6 + max(2, h // 360)], fill=GOLD)
        a2 = ease_out((t - 0.25) / 0.25)
        if a2 > 0:
            _shadow_text(d, (w / 2, h * 0.67), title, cap, None, alpha_fill=_mix(WHITE, a2))
        return im
    _pipe(out, w, h, frames, frame)


def render_stat(spec, frames, w, h, out, bg_path=None):
    bg = _background(bg_path, w, h)
    raw = str(spec.get("value", "0")).replace(",", "")
    big = fit(SERIF, int(h * 0.2), raw + "," * (len(raw) // 3), w * 0.86)
    suf = fit(SANS_B, int(h * 0.07), spec.get("suffix", ""), w * 0.86)
    cap = fit(SANS_M, int(h * 0.045), spec.get("title", ""), w * 0.86)
    try:
        target = float(raw)
    except ValueError:
        target = None
    decimals = len(raw.split(".")[1]) if target is not None and "." in raw else 0

    def frame(t, i):
        im = _bg_frame(bg, w, h, t)
        d = ImageDraw.Draw(im)
        a = ease_out(t / 0.15)
        if target is not None:
            v = target * ease_out(t / 0.55)
            txt = f"{v:,.{decimals}f}"
        else:
            txt = spec.get("value", "")
        _shadow_text(d, (w / 2, h * 0.42), txt, big, None, alpha_fill=_mix(GOLD, a))
        if spec.get("suffix"):
            _shadow_text(d, (w / 2, h * 0.57), spec["suffix"], suf, None, alpha_fill=_mix(WHITE, a))
        a2 = ease_out((t - 0.3) / 0.25)
        if a2 > 0:
            _shadow_text(d, (w / 2, h * 0.68), spec.get("title", ""), cap, None, alpha_fill=_mix(WHITE, a2))
        return im
    _pipe(out, w, h, frames, frame)


# ------------------------------------------------------------------ timeline
def render_timeline(spec, frames, w, h, out, bg_path=None):
    bg = _background(bg_path, w, h)
    ev = (spec.get("events") or [])[:5]
    if not ev:
        return render_date(spec, frames, w, h, out, bg_path)
    yr = font(SERIF, int(h * 0.06))
    lab = font(SANS_M, int(h * 0.03))
    ttl = font(SANS_B, int(h * 0.045))
    x0, x1, y = w * 0.1, w * 0.9, h * 0.55
    xs = [x0 + (x1 - x0) * (k + 0.5) / len(ev) for k in range(len(ev))]

    def wrap(text, f, maxw):
        words, lines, cur = text.split(), [], ""
        for wd in words:
            test = (cur + " " + wd).strip()
            if f.getlength(test) > maxw and cur:
                lines.append(cur)
                cur = wd
            else:
                cur = test
        return lines + [cur] if cur else lines

    def frame(t, i):
        im = _bg_frame(bg, w, h, t)
        d = ImageDraw.Draw(im)
        if spec.get("title"):
            _shadow_text(d, (w / 2, h * 0.2), spec["title"], ttl, None, alpha_fill=_mix(WHITE, ease_out(t / 0.15)))
        p = ease(t / 0.7)
        d.rectangle([x0, y - 2, x0 + (x1 - x0) * p, y + 2], fill=GOLD)
        for k, e in enumerate(ev):
            appear = ease_out((p * (x1 - x0) + x0 - xs[k]) / (w * 0.06))
            if appear <= 0:
                continue
            r = h * 0.012 * (1 + 0.6 * (1 - appear))
            d.ellipse([xs[k] - r, y - r, xs[k] + r, y + r], fill=_mix(GOLD, appear))
            _shadow_text(d, (xs[k], y - h * 0.07), e.get("year", ""), yr, None, alpha_fill=_mix(WHITE, appear))
            for j, line in enumerate(wrap(e.get("label", ""), lab, (x1 - x0) / len(ev) * 0.9)[:3]):
                _shadow_text(d, (xs[k], y + h * 0.06 + j * h * 0.042), line, lab, None,
                             alpha_fill=_mix((215, 210, 200), appear))
        return im
    _pipe(out, w, h, frames, frame)


# ------------------------------------------------------------------ map
def _load(name):
    if name in _land_cache:
        return _land_cache[name]
    cache = os.path.join(config.WORK_DIR, name)
    if not os.path.exists(cache):
        r = requests.get(NE + name, timeout=120)
        r.raise_for_status()
        os.makedirs(config.WORK_DIR, exist_ok=True)
        with open(cache, "wb") as f:
            f.write(r.content)
    polys = []
    for feat in json.load(open(cache))["features"]:
        g = feat["geometry"]
        rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for poly in rings:
            for ring in poly:
                xs = [p[0] for p in ring]
                ys = [p[1] for p in ring]
                polys.append(((min(xs), min(ys), max(xs), max(ys)), ring))
    _land_cache[name] = polys
    return polys


def render_map(spec, frames, w, h, out, bg_path=None):
    lat, lon = float(spec.get("lat", 0)), float(spec.get("lon", 0))
    try:
        land_fine = _load("ne_10m_land.geojson")
        land_coarse = _load("ne_50m_land.geojson")
        borders = _load("ne_50m_admin_0_countries.geojson")
    except Exception as e:
        log.warning("Map data unavailable (%s); using a date card instead", e)
        return render_date({"value": spec.get("place", ""), "title": spec.get("title", "")}, frames, w, h, out, bg_path)
    label = font(SANS_B, int(h * 0.05))
    sub = font(SANS_M, int(h * 0.032))
    span0, span1 = 70.0, max(1.5, float(spec.get("zoom_span") or 6))
    kx = math.cos(math.radians(lat))
    half_w = span0 / 2 + 1
    half_h = span0 * h / w / max(0.2, kx) / 2 + 1

    def near(polys):  # keep only what can ever be on screen
        return [p for p in polys if not (p[0][2] < lon - half_w or p[0][0] > lon + half_w or
                                          p[0][3] < lat - half_h or p[0][1] > lat + half_h)]
    land_fine, land_coarse, borders = near(land_fine), near(land_coarse), near(borders)

    def draw_view(span, W, H):
        sx = W / span
        sy = sx / max(0.2, kx)
        lon0, lat0 = lon - span / 2, lat + (H / sy) / 2
        bb = (lon0, lat0 - H / sy, lon0 + span, lat0)
        im = Image.new("RGB", (W, H), OCEAN)
        d = ImageDraw.Draw(im)
        step = 10 if span > 30 else 5 if span > 12 else 1
        g = math.floor(bb[0] / step) * step
        while g < bb[2]:
            x = (g - lon0) * sx
            d.line([(x, 0), (x, H)], fill=(22, 40, 58), width=2)
            g += step
        g = math.floor(bb[1] / step) * step
        while g < bb[3]:
            y = (lat0 - g) * sy
            d.line([(0, y), (W, y)], fill=(22, 40, 58), width=2)
            g += step
        for (x0_, y0_, x1_, y1_), ring in (land_coarse if span > 12 else land_fine):
            if x1_ < bb[0] or x0_ > bb[2] or y1_ < bb[1] or y0_ > bb[3]:
                continue
            if (x1_ - x0_) * sx < 1.5 and (y1_ - y0_) * sy < 1.5:
                continue
            d.polygon([((p[0] - lon0) * sx, (lat0 - p[1]) * sy) for p in ring], fill=LAND, outline=LAND_EDGE)
        if span > 8:
            for (x0_, y0_, x1_, y1_), ring in borders:
                if x1_ < bb[0] or x0_ > bb[2] or y1_ < bb[1] or y0_ > bb[3]:
                    continue
                d.line([((p[0] - lon0) * sx, (lat0 - p[1]) * sy) for p in ring], fill=(95, 100, 88), width=2)
        return im

    # zoom pyramid: a few big pre-rendered views, every frame is a crop of one of them
    factor = 3.0
    levels, sp = [], span0
    while True:
        levels.append(sp)
        if sp <= span1 * 1.0001:
            break
        sp = max(span1, sp / factor)
    Wk, Hk = int(w * factor), int(h * factor)
    keys = [(sp_, draw_view(sp_, Wk, Hk)) for sp_ in levels]

    def frame(t, i):
        z = ease(t / 0.7)
        span = span0 * (span1 / span0) ** z
        sp_, key = next(k for k in reversed(keys) if k[0] >= span * 0.9999)
        cw = min(Wk, Wk * span / sp_)
        ch = min(Hk, Hk * span / sp_)
        box = (Wk / 2 - cw / 2, Hk / 2 - ch / 2, Wk / 2 + cw / 2, Hk / 2 + ch / 2)
        im = key.resize((w, h), Image.BICUBIC, box=box)
        # vignette-ish dark edges
        d = ImageDraw.Draw(im)
        cx, cy = w / 2, h / 2
        if t > 0.35:
            a = ease_out((t - 0.35) / 0.2)
            pulse = (math.sin(i / config.FPS * 2 * math.pi * 0.8) + 1) / 2
            r = h * 0.014
            R = r + h * 0.035 * pulse
            d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=_mix(GOLD, a * (1 - pulse)), width=3)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_mix(GOLD, a))
        if t > 0.55:
            a = ease_out((t - 0.55) / 0.2)
            _shadow_text(d, (cx, cy - h * 0.09), spec.get("place", ""), label, None, alpha_fill=_mix(WHITE, a))
            if spec.get("title"):
                _shadow_text(d, (cx, cy + h * 0.09), spec["title"], sub, None, alpha_fill=_mix((215, 210, 200), a))
        return im
    _pipe(out, w, h, frames, frame)


RENDERERS = {"date": render_date, "stat": render_stat, "timeline": render_timeline, "map": render_map}


def render(spec, frames, w, h, out, bg_path=None):
    RENDERERS.get(spec.get("type"), render_date)(spec, frames, w, h, out, bg_path)
