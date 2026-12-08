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
