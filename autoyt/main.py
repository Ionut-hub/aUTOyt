"""One full run: pick topic -> write -> voice -> footage -> render long + Short -> upload (scheduled)."""
import argparse
import datetime as dt
import json
import logging
import math
import os
import shutil
from zoneinfo import ZoneInfo

from . import config, render, sound, tts
from .visuals import Footage as _Pexels, StillImages


def Footage(cache_dir, orientation):
    return _Pexels(cache_dir, orientation) if config.PEXELS_API_KEY else StillImages(cache_dir, orientation)

log = logging.getLogger("autoyt")


def publish_time(slot: str, now: dt.datetime | None = None) -> dt.datetime:
    tz = ZoneInfo(config.TIMEZONE)
    now = (now or dt.datetime.now(tz)).astimezone(tz)
    t = now.replace(hour=config.PUBLISH_HOURS[slot], minute=0, second=0, microsecond=0)
    if t <= now + dt.timedelta(minutes=30):
        t += dt.timedelta(days=1)
    return t


def make_long(pkg, work, footage: Footage):
    parts = []
    for i, sec in enumerate(pkg["sections"]):
        mp3 = os.path.join(work, f"sec_{i:02d}.mp3")
        tts.speak(sec["narration"], mp3)
        parts.append(mp3)
    narration = os.path.join(work, "narration.wav")
    lead_in = 1.5
    lens = render.join_narration(parts, 0.8, narration)
    lens[0] += lead_in
    total = sum(lens) + 2.5  # tail for the music fade
    lens[-1] += 2.5
    log.info("Long narration: %.1f min", total / 60)

    segments = []
    for sec, secs in zip(pkg["sections"], lens):
        n = max(2, math.ceil(secs / config.CLIP_SECONDS))
        segments.append({"clips": footage.clips(sec["visual_queries"], n), "seconds": secs})
    if not any(s["clips"] for s in segments):
        raise RuntimeError("No footage found (check PEXELS_API_KEY)")
    if not segments[0]["clips"]:
        segments[0]["clips"] = next(s["clips"] for s in segments if s["clips"])
    # animated maps / dates / statistics / timelines go right after the first picture of their section
    for sec, seg in zip(pkg["sections"], segments):
        bg = next((c["path"] for c in seg["clips"] if c.get("kind") == "image"), None)
        for k, g in enumerate((sec.get("graphics") or [])[:2]):
            seg["clips"].insert(min(1 + 2 * k, len(seg["clips"])), {"path": None, "duration": 0.0, "kind": "graphic", "spec": g, "bg": bg})
    video = render.build_track(segments, config.LONG_W, config.LONG_H, work, "long", config.CLIP_SECONDS)

    music = sound.music_track(pkg["music_mood"], work)
    sfx = [(sound.impact(os.path.join(work, "impact.wav")), 0.0, -6)]
    t = 0.0
    for k, secs in enumerate(lens[:-1]):
        t += secs
        sfx.append((sound.whoosh(os.path.join(work, f"whoosh{k}.wav"), seed=k), max(0, t - 0.7), -14))
    audio = os.path.join(work, "long_audio.m4a")
    render.mix_audio(narration, music, sfx, total, audio, config.MUSIC_DB, lead_in=lead_in)
    out = render.mux(video, audio, os.path.join(work, "long_final.mp4"))
    return out, segments


def make_short(pkg, work, footage: Footage):
    s = pkg["short"]
    mp3 = os.path.join(work, "short.mp3")
    words = tts.speak(s["narration"], mp3)
    dur = tts.duration(mp3)
    if dur > 58:  # keep it a true Short
        speed = min(1.15, dur / 57)
        sped = os.path.join(work, "short_fast.mp3")
        render.run(["ffmpeg", "-y", "-v", "error", "-i", mp3, "-filter:a", f"atempo={speed:.3f}", sped])
        mp3, dur = sped, tts.duration(sped)
        words = [{**w, "start": w["start"] / speed, "end": w["end"] / speed} for w in words]
    lead_in = 0.3
    total = min(59.5, dur + lead_in + 0.8)
    n = max(4, math.ceil(total / config.SHORT_CLIP_SECONDS))
    clips = footage.clips(s["visual_queries"], n)
    if not clips:
        raise RuntimeError("No vertical footage found")
    video = render.build_track([{"clips": clips, "seconds": total}], config.SHORT_W, config.SHORT_H,
                               work, "short", config.SHORT_CLIP_SECONDS)
    music = sound.music_track(pkg["music_mood"], work)
    sfx = [(sound.whoosh(os.path.join(work, "s_whoosh.wav"), 0.8, seed=99), 0.0, -10)]
    audio = os.path.join(work, "short_audio.m4a")
    render.mix_audio(mp3, music, sfx, total, audio, config.MUSIC_DB + 5, lead_in=lead_in)
    ass = render.captions_ass(words, os.path.join(work, "short.ass"), offset=lead_in) if words else None
    return render.mux(video, audio, os.path.join(work, "short_final.mp4"), subtitles=ass)


def make_thumbnails(pkg, segments, work):
    """3 thumbnail variants (A uploaded; A/B/C saved for YouTube 'Test & compare')."""
    from . import thumbs
    src = Footage(os.path.join(work, "cache_land"), "landscape")
    cands = []
    q = pkg.get("thumbnail_query")
    if q:
        p = src.photo(q, os.path.join(work, "thumb_src.jpg"))
        if p:
            cands.append(p)
    pics = [c["path"] for seg in segments for c in seg["clips"] if c.get("kind") == "image" and c.get("path")]
    if not pics:  # video footage: grab frames
        for k, seg in enumerate(segments[:3]):
            for c in seg["clips"][:1]:
                if c.get("path"):
                    out = os.path.join(work, f"frame{k}.jpg")
                    try:
                        render.run(["ffmpeg", "-y", "-v", "error", "-ss", "2", "-i", c["path"], "-frames:v", "1", out])
                        pics.append(out)
                    except RuntimeError:
                        pass
    # biggest pictures first: they look sharpest
    try:
        from PIL import Image
        pics.sort(key=lambda p: -Image.open(p).size[0])
    except Exception:
        pass
    cands += pics[:6]
    texts = pkg.get("thumbnail_texts") or [pkg["title"].split(":")[0]]
    try:
        return thumbs.make_variants(cands, texts, os.path.join(work, "thumbs"))
    except Exception as e:
        log.warning("Thumbnail creation failed: %s", e)
        return []


def save_thumbnails(variants, video_id):
    if not variants:
        return []
    d = os.path.join("thumbnails", video_id)
    os.makedirs(d, exist_ok=True)
    out = []
    for v in variants:
        dst = os.path.join(d, os.path.basename(v))
        shutil.copy(v, dst)
        out.append(dst)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", choices=["morning", "evening", "auto"], default="auto")
    ap.add_argument("--now", action="store_true", help="publish immediately instead of scheduling")
    ap.add_argument("--no-upload", action="store_true", help="render only (test)")
    ap.add_argument("--package", help="use an existing package.json instead of asking Claude")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    tz = ZoneInfo(config.TIMEZONE)
    slot = args.slot
    if slot == "auto":
        h = dt.datetime.now(tz).hour
        slot = "morning" if (h >= 17 + 0 or h < 5) else "evening"
    when = None if args.now else publish_time(slot)
    log.info("Slot %s, publish at %s", slot, when or "now")

    work = config.WORK_DIR
    os.makedirs(work, exist_ok=True)

    yt = None
    if not args.no_upload or not args.package:
        from .youtube import YouTube
        yt = YouTube()

    if args.package:
        pkg = json.load(open(args.package))
        if args.slot == "auto" and pkg.get("slot") in config.PUBLISH_HOURS:
            slot = pkg["slot"]
            when = None if args.now else publish_time(slot)
            log.info("Slot from package: %s, publish at %s", slot, when or "now")
        if pkg.get("publish_now"):
            when = None
    else:
        from .writer import write_package
        top = yt.my_top_videos()
        trend = yt.trending()
        past = yt.my_recent_titles()
        pkg = write_package(top, trend, past, slot)
    json.dump(pkg, open(os.path.join(work, "package.json"), "w"), indent=2)
    if pkg.get("publish_at") and not args.now and not pkg.get("publish_now"):
        when = dt.datetime.fromisoformat(pkg["publish_at"])
        if when < dt.datetime.now(tz) + dt.timedelta(minutes=25):
            when = None  # slot already passed while rendering: publish right away
        log.info("Publish time from package: %s", when or "now")

    if pkg.get("short_only"):
        # a stand-alone Short that sends viewers to a long video already on the channel ("long_link")
        from .kit import build as kit
        _, short_mp4, _, qa_report = kit.make_checked(pkg, work, kinds=("short",))
        if args.no_upload:
            log.info("Rendered: %s (no upload)", short_mp4)
            return
        s = pkg["short"]
        short_desc = f"Watch the full documentary: {pkg['long_link']}\n\n{s['description']}"
        short_title = s["title"] if "#shorts" in s["title"].lower() else (s["title"][:90] + " #shorts")
        for t in pkg.get("take_down_titles") or []:  # a published version with errors goes back to private
            yt.make_private(title=t)
        review = pkg.get("review", True)  # always private first: a Claude session watches it, then it goes public
        short_id = yt.upload(short_mp4, short_title, short_desc, pkg.get("tags", []), None if review else when,
                             private=review)
        if review:
            from .kit import review as rv
            rv.save_review(pkg, work, None, short_mp4, None, short_id, [], args.package)
        os.makedirs("data", exist_ok=True)
        json.dump({"title": short_title, "short": f"https://youtube.com/shorts/{short_id}", "long": pkg["long_link"],
                   "qa": qa_report, "publish_at": when.isoformat() if when else "now",
                   "uploaded_at": dt.datetime.now(tz).isoformat()}, open("data/last_short.json", "w"), indent=1)
        log.info("Done. Short: https://youtube.com/shorts/%s", short_id)
        return

    if pkg.get("engine") == "kit":
        # cloud video kit: Kokoro voice, illustrated scenes, subtitles (see autoyt/kit/)
        from .kit import build as kit
        if pkg.get("review"):
            # technical check + automatic repair (black/frozen/silent/blurry/blank parts are re-rendered)
            long_mp4, short_mp4, variants, qa_report = kit.make_checked(pkg, work)
        else:
            variants = kit.make_thumbnails(pkg, work)
            short_mp4 = kit.make_short(pkg, work)
            long_mp4, _ = kit.make_long(pkg, work)
    else:
        long_mp4, segments = make_long(pkg, work, Footage(os.path.join(work, "cache_land"), "landscape"))
        short_mp4 = make_short(pkg, work, Footage(os.path.join(work, "cache_port"), "portrait"))
        variants = make_thumbnails(pkg, segments, work)
    thumb = variants[0] if variants else None

    if args.no_upload:
        log.info("Rendered: %s, %s (no upload)", long_mp4, short_mp4)
        return

    unsched = list(pkg.get("unschedule") or [])
    if pkg.get("replace_slot_video") and os.path.exists("data/last_upload.json"):
        # replace the video already scheduled for the same slot (it stays private, nothing is deleted)
        last = json.load(open("data/last_upload.json"))
        if last.get("publish_at") == pkg.get("publish_at"):
            unsched += [last["long"].rsplit("/", 1)[-1], last["short"].rsplit("/", 1)[-1]]
            pkg["replaced"] = {"title": last.get("title"), "long": last.get("long"), "short": last.get("short")}
    for vid in unsched:
        yt.unschedule(vid)
    review = bool(pkg.get("review"))  # upload private; a Claude session watches it, then publish.py makes it public
    long_id = yt.upload(long_mp4, pkg["title"], pkg["description"], pkg["tags"], when, thumb, private=review)
    link = f"https://youtu.be/{long_id}"
    s = pkg["short"]
    short_desc = f"Watch the full documentary: {link}\n\n{s['description']}"
    short_title = s["title"] if "#shorts" in s["title"].lower() else (s["title"][:90] + " #shorts")
    short_when = when + dt.timedelta(minutes=5) if when else None
    short_id = yt.upload(short_mp4, short_title, short_desc, pkg["tags"], short_when, private=review)
    log.info("Done. Long: %s  Short: https://youtu.be/%s", link, short_id)

    saved = save_thumbnails(variants, long_id)
    if review:
        from .kit import review as rv
        rv.save_review(pkg, work, long_mp4, short_mp4, long_id, short_id, saved, args.package)
    repo = "https://github.com/Ionut-hub/aUTOyt/blob/main/"
    os.makedirs("data", exist_ok=True)
    with open("data/last_upload.json", "w") as f:
        json.dump({"title": pkg["title"], "long": link, "short": f"https://youtube.com/shorts/{short_id}",
                   "thumbnail_uploaded": getattr(yt, "thumbnail_status", "no thumbnail"),
                   "thumbnail_variants_for_ab_test": [repo + p for p in saved],
                   "publish_at": "after review" if review else (when.isoformat() if when else "now"),
                   "replaced_and_kept_private": pkg.get("replaced"),
                   "uploaded_at": dt.datetime.now(tz).isoformat()}, f, indent=1)
    with open(os.environ.get("GITHUB_STEP_SUMMARY", os.devnull), "a") as f:
        f.write(f"### {pkg['title']}\n- Long: {link}\n- Short: https://youtube.com/shorts/{short_id}\n"
                f"- Publish: {when or 'now'}\n- Why: {pkg['why_this_topic']}\n")
    shutil.rmtree(os.path.join(work, "cache_land"), ignore_errors=True)
    shutil.rmtree(os.path.join(work, "cache_port"), ignore_errors=True)


if __name__ == "__main__":
    main()
