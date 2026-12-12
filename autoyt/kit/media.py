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
    r_status = 0
    for attempt in range(8):
        url = urls[attempt % 2] if attempt >= 2 else urls[0]
        try:
            r = _s.get(url, timeout=150, headers=headers)
            r_status = r.status_code
            if r.status_code == 200:
                im = _ok_image(r.content)
                if im is not None:
                    return im
            log.warning("AI image attempt %d: HTTP %s (%d bytes)", attempt + 1, r.status_code, len(r.content))
        except requests.RequestException as e:
            r_status = 0
            log.warning("AI image attempt %d failed: %s", attempt + 1, e)
        # 401/402/429 = the free tier wants us to slow down: wait longer
        time.sleep(min(90, (25 if r_status in (401, 402, 429) else 8) * (attempt + 1)))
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


CACHE = os.environ.get("AI_CACHE", os.path.expanduser("~/.cache/aiimg"))


def _fetch(it, style):
    """Get one picture (cached by prompt, so a re-render with the same prompt costs nothing)."""
    sp, w, h = it["spec"], it["w"], it["h"]
    seed = int(sp.get("seed", 0)) or int(hashlib.md5(it["id"].encode()).hexdigest()[:6], 16)
    t0 = time.time()
    if sp.get("photo"):
        im = photo_image(sp["photo"], w >= h, set())
        if im is not None:
            return im, f"photo: {sp['photo']}", time.time() - t0
    if sp.get("ai"):
        key = hashlib.md5(f"{sp['ai']}|{style}|{seed}|{w >= h}".encode()).hexdigest()
        cp = os.path.join(CACHE, key + ".jpg")
        if os.path.exists(cp):
            return cv2.imread(cp), f"ai (cached): {sp['ai'][:70]}", 0.0
        im = ai_image(sp["ai"], w, h, seed, style)
        if im is not None:
            im = im[: int(im.shape[0] * 0.94)]  # cut the provider's corner mark (free tier)
            os.makedirs(CACHE, exist_ok=True)
            cv2.imwrite(cp, im, [cv2.IMWRITE_JPEG_QUALITY, 95])
            return im, f"ai: {sp['ai'][:70]}", time.time() - t0
    return None, None, time.time() - t0


def render(items, out_dir, style=None, workers=int(os.environ.get("AI_WORKERS", "1"))):
    """items: [{id, w, h, spec}] with spec.ai / spec.photo. Writes out_dir/<id>.png (a few in parallel)."""
    from concurrent.futures import ThreadPoolExecutor
    os.makedirs(out_dir, exist_ok=True)
    logf = os.path.join(out_dir, "media_log.json")
    mlog = json.load(open(logf)) if os.path.exists(logf) else {}
    todo = [it for it in items if not os.path.exists(os.path.join(out_dir, it["id"] + ".png"))]
    with ThreadPoolExecutor(max(1, workers)) as ex:
        got = dict(zip([it["id"] for it in todo], ex.map(lambda it: _fetch(it, style), todo)))
    # second chance for pictures the provider refused (rate limits pass after a pause)
    for it in todo:
        if got[it["id"]][0] is None:
            time.sleep(45)
            im, src, secs = _fetch(it, style)
            if im is not None:
                got[it["id"]] = (im, src + " (retry)", secs)
    ok = [got[i][0] for i in got if got[i][0] is not None]
    prev = None
    for it in items:
        path = os.path.join(out_dir, it["id"] + ".png")
        if it["id"] not in got:
            prev = path
            continue
        im, src, secs = got[it["id"]]
        if im is None and prev:
            im, src = cv2.imread(prev), "FALLBACK: previous picture reused"
        if im is None and ok:  # nothing before it (e.g. first thumbnail): use the next good picture
            im, src = ok[0], "FALLBACK: first good picture reused"
        if im is None:
            raise RuntimeError(f"No picture for scene {it['id']}: {it['spec']}")
        cv2.imwrite(path, grade(fit(im, it["w"], it["h"])))
        mlog[it["id"]] = f"{src} [{secs:.0f}s]"
        prev = path
    json.dump(mlog, open(logf, "w"), indent=1)
    log.info("Pictures: %d new, %d fallbacks", len(todo), sum("FALLBACK" in str(v) for v in mlog.values()))
