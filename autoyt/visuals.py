"""Stock footage from Pexels (free, high quality, safe to use on YouTube)."""
import hashlib
import logging
import os
import random
import time

import requests

from . import config

log = logging.getLogger(__name__)
API = "https://api.pexels.com"


class Footage:
    def __init__(self, cache_dir: str, orientation: str):
        self.cache = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.orientation = orientation  # "landscape" or "portrait"
        self.used: set[int] = set()
        self.s = requests.Session()
        self.s.headers["Authorization"] = config.PEXELS_API_KEY

    def _get(self, path, **params):
        for i in range(4):
            r = self.s.get(API + path, params=params, timeout=30)
            if r.status_code == 429:
                time.sleep(30 * (i + 1))
                continue
            r.raise_for_status()
            return r.json()
        return {}

    def _search(self, query: str) -> list[dict]:
        try:
            data = self._get("/videos/search", query=query, orientation=self.orientation,
                             size="large", per_page=20)
        except requests.RequestException as e:
            log.warning("Pexels search failed for %r: %s", query, e)
            return []
        vids = [v for v in data.get("videos", []) if v["id"] not in self.used and v.get("duration", 0) >= 4]
        return vids

    def _best_file(self, video: dict) -> dict | None:
        want_w = config.LONG_W if self.orientation == "landscape" else config.SHORT_W
        files = [f for f in video.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
        if not files:
            return None
        good = [f for f in files if f["width"] >= want_w]
        # smallest file that is still >= target resolution (avoids huge 4K downloads), else the biggest one
        return min(good, key=lambda f: f["width"]) if good else max(files, key=lambda f: f["width"])

    def _download(self, url: str) -> str | None:
        path = os.path.join(self.cache, hashlib.md5(url.encode()).hexdigest() + ".mp4")
        if os.path.exists(path):
            return path
        try:
            with self.s.get(url, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(path + ".part", "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            os.replace(path + ".part", path)
            return path
        except requests.RequestException as e:
            log.warning("Download failed: %s", e)
            return None

    def clips(self, queries: list[str], count: int) -> list[dict]:
        """Returns [{path, duration}] - `count` distinct clips matching the queries, in story order."""
        pools = {q: self._search(q) for q in queries}
        out, qi = [], 0
        backups = ["cinematic landscape", "dramatic clouds timelapse", "ocean waves", "night sky stars",
                   "old book pages", "forest mist", "city at night aerial", "candle light dark"]
        tries = 0
        while len(out) < count and tries < count * 6:
            tries += 1
            q = queries[qi % len(queries)] if queries else random.choice(backups)
            qi += 1
            pool = pools.get(q) or []
            pool = [v for v in pool if v["id"] not in self.used]
            if not pool:
                b = random.choice(backups)
                pools.setdefault(b, self._search(b))
                pool = [v for v in pools[b] if v["id"] not in self.used]
                if not pool:
                    continue
            v = pool[0]
            self.used.add(v["id"])
            f = self._best_file(v)
            if not f:
                continue
            p = self._download(f["link"])
            if p:
                out.append({"path": p, "duration": float(v.get("duration", 8))})
        return out

    def photo(self, query: str, out_path: str) -> str | None:
        try:
            data = self._get("/v1/search", query=query, orientation="landscape", size="large", per_page=10)
            ph = data.get("photos", [])
            if not ph:
                return None
            url = ph[0]["src"].get("large2x") or ph[0]["src"]["original"]
            r = self.s.get(url, timeout=60)
            r.raise_for_status()
            with open(out_path, "wb") as f:
                f.write(r.content)
            return out_path
        except requests.RequestException as e:
            log.warning("Photo failed: %s", e)
            return None


class StillImages:
    """No-key image source: public-domain / CC0 images from Wikimedia Commons, Openverse as backup.
    Rendered with slow cinematic pans (Ken Burns), the classic documentary look."""

    BLOCK = ["missile", "launch", "navy", "naval air", "aircraft", "weapon", "rocket", "sailors", "uss ",
             "military", "soldier", "airman", "marines", "test range", "logo", "diagram", "chart", "screenshot",
             "selfie", "poster", "flag of", "coat of arms", "seal of", "signature"]
    UA = "aUTOyt/1.0 (automated documentary renderer; https://github.com/Ionut-hub/aUTOyt)"

    def __init__(self, cache_dir: str, orientation: str):
        self.cache = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.orientation = orientation
        self.used: set[str] = set()
        self.s = requests.Session()
        self.s.headers["User-Agent"] = self.UA
        self.min_w = 1400 if orientation == "landscape" else 1000
        self.min_h = 900

    def _commons(self, query: str) -> list[dict]:
        try:
            r = self.s.get("https://commons.wikimedia.org/w/api.php", params={
                "action": "query", "format": "json", "generator": "search",
                "gsrsearch": f"{query} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 40,
                "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 2560,
            }, timeout=40)
            r.raise_for_status()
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
            if w < self.min_w or h < self.min_h or w / max(h, 1) > 3 or h / max(w, 1) > 2:
                continue
            title = (p.get("title") or "").lower()
            desc = ((ii.get("extmetadata") or {}).get("ImageDescription") or {}).get("value", "").lower()
            if any(b in title or b in desc[:400] for b in self.BLOCK) and not any(b in query.lower() for b in self.BLOCK):
                continue  # e.g. Navy missile tests when we asked for an island
            out.append({"id": ii.get("url"), "url": ii.get("thumburl") or ii.get("url")})
        return out

    def _openverse(self, query: str) -> list[dict]:
        try:
            r = self.s.get("https://api.openverse.org/v1/images/", params={
                "q": query, "license": "cc0,pdm", "page_size": 20, "mature": "false",
            }, timeout=40)
            r.raise_for_status()
            res = r.json().get("results", [])
        except (requests.RequestException, ValueError) as e:
            log.warning("Openverse search failed for %r: %s", query, e)
            return []
        return [{"id": x["url"], "url": x["url"]} for x in res
                if (x.get("width") or 0) >= self.min_w and (x.get("height") or 0) >= self.min_h]

    def _search(self, query: str) -> list[dict]:
        res = self._commons(query)
        if len(res) < 3:
            res += self._openverse(query)
            time.sleep(1.5)  # be gentle with the anonymous Openverse limit
        return [x for x in res if x["id"] not in self.used]

    def _download(self, url: str) -> str | None:
        path = os.path.join(self.cache, hashlib.md5(url.encode()).hexdigest() + ".img")
        if os.path.exists(path):
            return path
        try:
            r = self.s.get(url, timeout=90)
            r.raise_for_status()
            if len(r.content) < 20000:
                return None
            with open(path, "wb") as f:
                f.write(r.content)
            return path
        except requests.RequestException as e:
            log.warning("Image download failed: %s", e)
            return None

    def clips(self, queries: list[str], count: int) -> list[dict]:
        backups = ["landscape painting", "night sky stars", "old map", "ocean storm painting",
                   "ancient ruins", "mountain landscape", "forest", "historic photograph city"]
        pools: dict[str, list] = {}
        out, qi, tries = [], 0, 0
        qs = list(queries) or backups
        while len(out) < count and tries < count * 5:
            tries += 1
            q = qs[qi % len(qs)]
            qi += 1
            if q not in pools:
                pools[q] = self._search(q)
            pool = [x for x in pools[q] if x["id"] not in self.used]
            if not pool:
                if qi > len(qs) * 3:  # every query exhausted: widen with generic backups
                    qs.append(random.choice(backups))
                continue
            x = pool[0]
            self.used.add(x["id"])
            p = self._download(x["url"])
            if p:
                out.append({"path": p, "duration": 0.0, "kind": "image"})
        return out

    def photo(self, query: str, out_path: str) -> str | None:
        for x in self._search(query)[:3]:
            p = self._download(x["url"])
            if p:
                return p
        return None
