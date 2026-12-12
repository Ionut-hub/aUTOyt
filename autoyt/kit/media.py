"""Real-looking pictures for each scene: AI images (Pollinations, free) and real photos (Wikimedia Commons / Openverse).

A scene picks its source with:
  "ai":    "<what the picture shows>"   -> AI image, made in the package's "style" (photo-realistic by default)
  "photo": "<Commons search, 1-4 words>" -> a real public-domain photo/painting (historical subjects); "ai" is
                                           the fallback if nothing good is found.
Every picture is cropped to fill the frame (a vertical Short gets a blurred fill behind a landscape photo).
media_log.json records which source each picture came from, so the review can see it.
"""
import hashlib
import json
import logging
import os
import time
import urllib.parse

import cv2
import numpy as np
import requests

log = logging.getLogger("autoyt.media")
UA = "aUTOyt/1.0 (automated documentary renderer; https://github.com/Ionut-hub/aUTOyt)"
STYLE = ("cinematic documentary still, photorealistic, natural light, 35mm film photograph, rich detail, "
         "shallow depth of field, no text, no letters, no watermark, no logo, no frame, no border")
_s = requests.Session()
_s.headers["User-Agent"] = UA


def _ok_image(data):
    if not data or len(data) < 15000:
        return None
    im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if im is None or min(im.shape[:2]) < 400:
        return None
    if float(im.std()) < 8:  # blank / single colour error image
        return None
    return im


def ai_image(prompt, w, h, seed, style=None):
    """Pollinations (FLUX). Free; anonymous requests are rate limited, so retry with back-off."""
    full = f"{prompt}. {style or STYLE}"
    q = urllib.parse.quote(full[:900], safe="")
    gw, gh = (1344, 768) if w >= h else (768, 1344)
    token = os.environ.get("POLLINATIONS_TOKEN", "")
    urls = [f"https://image.pollinations.ai/prompt/{q}?width={gw}&height={gh}&seed={seed}&model=flux&nologo=true&private=true",
            f"https://gen.pollinations.ai/image/{q}?width={gw}&height={gh}&seed={seed}&model=flux&nologo=true"]
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    for attempt in range(7):
        url = urls[attempt % 2] if attempt >= 2 else urls[0]
        try:
            r = _s.get(url, timeout=150, headers=headers)
            if r.status_code == 200:
                im = _ok_image(r.content)
                if im is not None:
                    return im
            log.warning("AI image attempt %d: HTTP %s (%d bytes)", attempt + 1, r.status_code, len(r.content))
        except requests.RequestException as e:
            log.warning("AI image attempt %d failed: %s", attempt + 1, e)
        time.sleep(min(60, 8 * (attempt + 1)))
    return None


def _commons(query, landscape):
    try:
        r = _s.get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"{query} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 30,
            "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 2400}, timeout=40)
        pages = (r.json().get("query") or {}).get("pages", {})
    except (requests.RequestException, ValueError) as e:
        log.warning("Commons search failed for %r: %s", query, e)
        return []
    out = []
    for p in sorted(pages.values(), key=lambda p: p.get("index", 999)):
        ii = (p.get("imageinfo") or [{}])[0]
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
            continue
        lic = ((ii.get("extmetadata") or {}).get("License") or {}).get("value", "").lower()
        if not (lic.startswith("pd") or lic.startswith("cc0") or lic == "public domain"):
            continue
        w, h = ii.get("width", 0), ii.get("height", 0)
        if w < 900 or h < 600:
            continue
        out.append(ii.get("thumburl") or ii.get("url"))
    return out


def photo_image(query, landscape, used):
    for url in _commons(query, landscape)[:6]:
        if url in used:
            continue
        try:
            r = _s.get(url, timeout=90)
            im = _ok_image(r.content) if r.status_code == 200 else None
        except requests.RequestException:
            im = None
        if im is not None:
            used.add(url)
            return im
        time.sleep(1)
    return None


def fit(im, w, h):
    """Fill w x h. If the picture's shape is very different (landscape photo in a vertical Short), show it whole
    over a blurred, darkened copy of itself instead of cutting most of it away."""
    ih, iw = im.shape[:2]
    a, b = iw / ih, w / h
    cover = max(w / iw, h / ih)
    if max(a / b, b / a) < 1.6:
        im2 = cv2.resize(im, (int(iw * cover + 0.5), int(ih * cover + 0.5)), interpolation=cv2.INTER_LANCZOS4)
        y0, x0 = (im2.shape[0] - h) // 2, (im2.shape[1] - w) // 2
        return im2[y0:y0 + h, x0:x0 + w]
    bg = cv2.resize(im, (int(iw * cover + 1), int(ih * cover + 1)))
    y0, x0 = (bg.shape[0] - h) // 2, (bg.shape[1] - w) // 2
    bg = cv2.GaussianBlur(bg[y0:y0 + h, x0:x0 + w], (0, 0), 25) * 0.45
    s = min(w / iw, h / ih)
    fg = cv2.resize(im, (int(iw * s), int(ih * s)), interpolation=cv2.INTER_LANCZOS4)
    y, x = (h - fg.shape[0]) // 2, (w - fg.shape[1]) // 2
    bg[y:y + fg.shape[0], x:x + fg.shape[1]] = fg
    return bg.astype(np.uint8)


def grade(im):
    """Light shared colour grade so AI pictures and old photos sit together: soft contrast, slight warmth."""
    f = im.astype(np.float32) / 255
    f = 0.04 + 0.92 * f
    f[:, :, 2] *= 1.03
    f[:, :, 0] *= 0.98
    return np.clip(f * 255, 0, 255).astype(np.uint8)


def render(items, out_dir, style=None):
    """items: [{id, w, h, spec}] with spec.ai / spec.photo. Writes out_dir/<id>.png."""
    os.makedirs(out_dir, exist_ok=True)
    logf = os.path.join(out_dir, "media_log.json")
    mlog = json.load(open(logf)) if os.path.exists(logf) else {}
    used = set()
    prev = None
    for it in items:
        path = os.path.join(out_dir, it["id"] + ".png")
        if os.path.exists(path):
            prev = path
            continue
        sp, w, h = it["spec"], it["w"], it["h"]
        seed = int(sp.get("seed", 0)) or int(hashlib.md5(it["id"].encode()).hexdigest()[:6], 16)
        im, src = None, None
        if sp.get("photo"):
            im = photo_image(sp["photo"], w >= h, used)
            src = f"photo: {sp['photo']}" if im is not None else None
        if im is None and sp.get("ai"):
            im = ai_image(sp["ai"], w, h, seed, style)
            if im is not None:
                # the free tier stamps a small "pollinations.ai" mark in the bottom-right corner: cut it away
                hh = im.shape[0]
                im = im[: int(hh * 0.94)]
            src = f"ai: {sp['ai'][:80]}" if im is not None else None
        if im is None and prev:
            im = cv2.imread(prev)
            src = "FALLBACK: previous picture reused"
        if im is None:
            raise RuntimeError(f"No picture for scene {it['id']}: {sp}")
        cv2.imwrite(path, grade(fit(im, w, h)))
        mlog[it["id"]] = src
        log.info("%s <- %s", it["id"], src)
        prev = path
        json.dump(mlog, open(logf, "w"), indent=1)
        time.sleep(1.5)
