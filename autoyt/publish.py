"""Publish reviewed videos.

For every review/<name>/info.json still waiting:
- verdict.json says "publish" -> long video + Short become public;
- verdict.json says "hold"    -> they stay private (status "held");
- no verdict after FALLBACK_HOURS and the technical QA passed -> published anyway, so the channel never stalls.
"""
import datetime as dt
import glob
import json
import logging
import os

from .youtube import YouTube

log = logging.getLogger("autoyt.publish")
# ion (2026-12-12): nothing goes public without a review, so there is no automatic fallback any more
FALLBACK_HOURS = float(os.environ.get("REVIEW_FALLBACK_HOURS", "100000"))


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    yt = None
    now = dt.datetime.now(dt.timezone.utc)
    for path in sorted(glob.glob("review/*/info.json")):
        info = json.load(open(path))
        if info.get("status") != "waiting_for_review":
            continue
        vpath = os.path.join(os.path.dirname(path), "verdict.json")
        verdict = json.load(open(vpath)) if os.path.exists(vpath) else None
        age_h = (now - dt.datetime.fromisoformat(info["uploaded_at"])).total_seconds() / 3600
        if verdict and verdict.get("decision") == "hold":
            info["status"] = "held"
        elif verdict and verdict.get("decision") == "publish" or (not verdict and age_h >= FALLBACK_HOURS):
            yt = yt or YouTube()
            at = dt.datetime.fromisoformat(verdict["at"]) if verdict and verdict.get("at") else None
            if at and at > now + dt.timedelta(minutes=20):
                # reviewed and fine: goes public by itself at the best hour for the audience
                res = [yt.schedule(v, at) for v in (info.get("long_id"), info["short_id"]) if v]
            else:
                res = [yt.make_public(v) for v in (info.get("long_id"), info["short_id"]) if v]
            info["status"] = "published" if verdict else "published_without_review"
            info["published_at"] = now.isoformat()
            info["publish_result"] = res
            if os.path.exists("data/last_upload.json"):
                last = json.load(open("data/last_upload.json"))
                if last.get("long") == info["long"]:
                    last["publish_at"] = now.isoformat()
                    last["review"] = info["status"]
                    json.dump(last, open("data/last_upload.json", "w"), indent=1)
        else:
            log.info("%s: waiting for review (%.1f h)", path, age_h)
            continue
        log.info("%s -> %s", path, info["status"])
        json.dump(info, open(path, "w"), indent=1)


if __name__ == "__main__":
    main()
