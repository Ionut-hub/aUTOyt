"""Make + upload thumbnails for already-published videos.

Drop thumbnails/requests/<videoId>.json  ({"package": "packages/done/x.json", "texts": [..3 hooks..]})
and push: the workflow builds A/B/C, uploads A, saves all three in thumbnails/<videoId>/.
"""
import glob
import json
import logging
import os

from . import config, thumbs
from .main import save_thumbnails
from .visuals import StillImages
from .youtube import YouTube

log = logging.getLogger("autoyt.thumbs")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    reqs = sorted(glob.glob("thumbnails/requests/*.json"))
    if not reqs:
        return
    yt = YouTube()
    for r in reqs:
        vid = os.path.splitext(os.path.basename(r))[0]
        req = json.load(open(r))
        pkg = json.load(open(req["package"])) if req.get("package") else {}
        work = os.path.join(config.WORK_DIR, "thumbjob_" + vid)
        src = StillImages(os.path.join(work, "cache"), "landscape")
        cands = []
        queries = req.get("queries") or [req.get("query") or pkg.get("thumbnail_query", "")]
        if not req.get("queries"):
            for sec in pkg.get("sections", [])[:4]:
                queries += sec.get("visual_queries", [])[:1]
        for q in queries:
            if not q:
                continue
            for c in src.clips([q], 2):
                cands.append(c["path"])
            if len(cands) >= 6:
                break
        texts = req.get("texts") or pkg.get("thumbnail_texts") or [pkg.get("title", "Untold story")]
        variants = thumbs.make_variants(cands, texts, os.path.join(work, "out"))
        saved = save_thumbnails(variants, vid)
        status = yt.set_thumbnail(vid, variants[0]) if variants else "no images"
        with open(os.path.join("thumbnails", vid, "status.txt"), "w") as f:
            f.write(f"thumbnail A upload: {status}\n")
        log.info("%s: %s (%s)", vid, status, saved)
        os.remove(r)


if __name__ == "__main__":
    main()
