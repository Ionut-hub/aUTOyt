"""Clickable thumbnails: 3 variants per video (A is uploaded, A/B/C are kept for YouTube 'Test & compare')."""
import logging
import os

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from . import config

log = logging.getLogger(__name__)
W, H = 1280, 720
BLACK = os.path.join(config.ASSETS_DIR, "fonts", "InterDisplay-Black.otf")
YELLOW = (255, 214, 10)
WHITE = (255, 255, 255)


def _cover(im, w, h, focus=0.5):
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = int((im.width - w) * focus)
    y = (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def _grade(im, strength=1.0):
    im = ImageEnhance.Contrast(im).enhance(1.0 + 0.25 * strength)
    im = ImageEnhance.Color(im).enhance(1.0 + 0.3 * strength)
    im = ImageEnhance.Sharpness(im).enhance(1.6)
    return im


def _gradient(w, h, side):
    """Dark gradient so text pops: side = 'left', 'right' or 'bottom'."""
    g = Image.new("L", (w, h))
    if side == "bottom":
        for y in range(h):
            v = int(235 * max(0, (y / h - 0.35) / 0.65) ** 1.3)
            ImageDraw.Draw(g).line([(0, y), (w, y)], fill=v)
    else:
        for x in range(w):
            t = x / w if side == "right" else 1 - x / w
            v = int(235 * max(0, (t - 0.3) / 0.7) ** 1.2)
            ImageDraw.Draw(g).line([(x, 0), (x, h)], fill=v)
    return g


def _fit_lines(text, font_path, max_w, max_lines=3, start=150, min_size=60):
    words = text.upper().split()
    size = start
    while size >= min_size:
        f = ImageFont.truetype(font_path, size)
        lines, cur = [], ""
        for wd in words:
            test = (cur + " " + wd).strip()
            if f.getlength(test) > max_w and cur:
                lines.append(cur)
                cur = wd
            else:
                cur = test
        lines.append(cur)
        if len(lines) <= max_lines and all(f.getlength(l) <= max_w for l in lines):
            return f, lines
        size -= 6
    return ImageFont.truetype(font_path, min_size), lines


def _text(im, text, side, highlight_last=True, color=WHITE):
    d = ImageDraw.Draw(im)
    max_w = W * (0.5 if side in ("left", "right") else 0.88)
    f, lines = _fit_lines(text, BLACK, max_w)
    lh = f.size * 1.02
    total = lh * len(lines)
    y0 = (H - total) / 2 if side in ("left", "right") else H - total - 40
    for i, line in enumerate(lines):
        lw = f.getlength(line)
        x = 50 if side == "left" else W - 50 - lw if side == "right" else (W - lw) / 2
        y = y0 + i * lh
        fill = YELLOW if (highlight_last and i == len(lines) - 1 and len(lines) > 1) else color
        for dx, dy in [(-4, 0), (4, 0), (0, -4), (0, 4), (-3, -3), (3, 3), (-3, 3), (3, -3), (6, 8)]:
            d.text((x + dx, y + dy), line, font=f, fill=(0, 0, 0))
        d.text((x, y), line, font=f, fill=fill)
    return im


def _vignette(im):
    v = Image.new("L", (W, H), 0)
    ImageDraw.Draw(v).ellipse([-W * 0.25, -H * 0.3, W * 1.25, H * 1.3], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(120))
    dark = Image.new("RGB", (W, H), (0, 0, 0))
    return Image.composite(im, dark, v)


def make_variants(images: list[str], texts: list[str], out_dir: str) -> list[str]:
    """images: candidate picture paths (best first). texts: up to 3 short hooks."""
    os.makedirs(out_dir, exist_ok=True)
    pics = []
    for p in images:
        try:
            im = Image.open(p).convert("RGB")
            if im.width >= 640 and im.height >= 360:
                pics.append(im)
        except Exception:
            continue
        if len(pics) >= 3:
            break
    if not pics:
        pics = [Image.new("RGB", (W, H), (20, 24, 30))]
    texts = [t for t in texts if t.strip()] or ["UNTOLD STORY"]
    plans = [  # (picture index, text index, text side, gradient side, focus)
        (0, 0, "left", "left", 0.65),
        (1, 1, "right", "right", 0.35),
        (2, 2, "bottom", "bottom", 0.5),
    ]
    out = []
    for k, (pi, ti, side, grad, focus) in enumerate(plans):
        base = _grade(_cover(pics[pi % len(pics)], W, H, focus), 1.0 if k != 2 else 1.2)
        base = _vignette(base)
        base = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), base, _gradient(W, H, grad))
        im = _text(base, texts[ti % len(texts)], side)
        path = os.path.join(out_dir, f"thumb_{'ABC'[k]}.jpg")
        im.save(path, "JPEG", quality=90, optimize=True)
        if os.path.getsize(path) > 1_900_000:
            im.save(path, "JPEG", quality=80, optimize=True)
        out.append(path)
    return out
