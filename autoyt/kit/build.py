"""Cloud video kit: Kokoro voice + illustrated scenes + animated graphics + subtitles + score/SFX.

Package fields used (on top of the normal ones): engine="kit",
kit.scenes = [[scene, ...] per section], kit.short_scenes = [scene, ...], kit.thumb_scenes = [scene x3].
A scene is an svgkit spec plus optional: move (in/out/left/right/up/down), fx [rain, flash, dust, fireflies],
amb [rain, thunder, jungle, wind], focus [x, y].
"""
import json
import logging
import re
import os
import shutil
import subprocess
import sys

from .. import graphics, thumbs
from . import audio, compose, subs, tts

log = logging.getLogger("autoyt.kit")
HERE = os.path.dirname(os.path.abspath(__file__))
GDUR = {"date": 5.5, "stat": 6.0, "map": 8.0, "timeline": 9.0}
MOVES = ["in", "left", "out", "right", "in", "up", "out", "down"]


STYLE = {}


def _render_scenes(items, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    med = [it for it in items if it["spec"].get("ai") or it["spec"].get("photo")]
    if med:
        from . import media
        media.render(med, out_dir, STYLE.get("style"))
    items = [it for it in items if it not in med]
    if not items:
        return
    spec_file = os.path.join(out_dir, "specs.json")
    json.dump(items, open(spec_file, "w"))
    env = dict(os.environ)
    try:
        env["NODE_PATH"] = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
    except Exception:
        pass
    subprocess.run(["node", os.path.join(HERE, "render.cjs"), spec_file, out_dir], check=True, env=env)


def _reseed(work):
    p = os.path.join(work, "reseed.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def _norm(t):
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"[-\u2014\u2013]", " ", t.lower())).split()


def cue_time(timeline, phrase, after=0.0, si=None):
    """Time when `phrase` is spoken (first match at or after `after`), from the sentence timeline.
    Inside a sentence the moment is estimated from the word position. None if the phrase is not found."""
    want = _norm(phrase)
    if not want:
        return None
    for s in timeline["sentences"]:
        if s["end"] < after or (si is not None and s.get("section") != si):
            continue
        words = _norm(s["text"])
        for k in range(len(words) - len(want) + 1):
            if words[k:k + len(want)] == want:
                chars = [len(w) + 1 for w in words]
                t = s["start"] + (s["end"] - s["start"]) * sum(chars[:k]) / max(1, sum(chars))
                if k <= 1:
                    t = s["start"]  # phrase opens the sentence: cut exactly on the sentence
                t = max(t - 0.12, after)
                if t >= after:
                    return t
    return None


def _cued(items, timeline, t0, t1, si=None, min_dur=1.2):
    """Start times for scenes (or graphics) that carry "say": the narration phrase they illustrate.
    Pictures change only when the narration moves to something new. Scenes without a cue are
    spread over the sentences between their neighbours and snapped to sentence starts."""
    n = len(items)
    times = [None] * n
    last = t0
    for k, it in enumerate(items):
        if k == 0:
            times[0] = t0
            continue
        c = cue_time(timeline, it.get("say", ""), last + min_dur, si) if it.get("say") else None
        if c is not None and c < t1 - min_dur:
            times[k] = c
            last = c
    # fill gaps: snap uncued scenes to sentence starts between the known neighbours
    starts = [x["start"] for x in timeline["sentences"] if t0 <= x["start"] < t1 and (si is None or x.get("section") == si)]
    k = 0
    while k < n:
        if times[k] is None:
            j = k
            while j < n and times[j] is None:
                j += 1
            lo = times[k - 1]
            hi = times[j] if j < n else t1
            cand = [x for x in starts if lo + min_dur <= x <= hi - min_dur]
            m = j - k
            for q in range(m):
                ideal = lo + (hi - lo) * (q + 1) / (m + 1)
                pick = min(cand, key=lambda x: abs(x - ideal)) if cand else ideal
                times[k + q] = max(pick, (times[k + q - 1] or lo) + min_dur * 0.5)
            k = j
        k += 1
    return times


def _img_shot(sc, sid, path, start, dur, n):
    real = bool(sc.get("ai") or sc.get("photo"))
    return {"kind": "img", "path": path, "start": start, "dur": dur, "move": sc.get("move", MOVES[n % len(MOVES)]),
            "fx": sc.get("fx") if real else sc.get("fx") or (["rain", "flash"] if sc.get("sky") == "storm" else ["dust"]),
            "amb": sc.get("amb") if real else sc.get("amb") or (["rain", "thunder"] if sc.get("sky") == "storm" else ["jungle"] if "jungle" in (sc.get("layers") or []) or sc.get("floor") else ["wind"]),
            "focus": sc.get("focus", [0.5, 0.5]), "seed": n, "say": sc.get("say", "")}


def _plan(sections_scenes, section_graphics, timeline, scene_dir, work, W, H):
    """One picture per idea, shown from the moment the narration reaches it ("say" cue) until the next idea.
    Animated graphics appear on their own cue and the picture underneath continues after them."""
    shots, items = [], []
    reseed = _reseed(work)
    n = 0
    for si, (scenes, sec) in enumerate(zip(sections_scenes, timeline["sections"])):
        s0, s1 = sec["start"], sec["end"]
        gfx = (section_graphics[si] if si < len(section_graphics) else None) or []
        st = _cued(scenes, timeline, s0, s1, si, min_dur=3.0)
        ev = []  # (time, kind, payload)
        for k, sc in enumerate(scenes):
            ev.append((st[k], 0, sc))
        gt = s0 + 0.0
        for g in gfx[:2]:
            c = cue_time(timeline, g.get("say", "") or g.get("value", ""), gt, si) if (g.get("say") or g.get("value")) else None
            if c is None:
                c = st[min(1, len(st) - 1)] if gt == s0 else gt + 8
            c = min(max(c, s0 + 1.5), s1 - GDUR.get(g.get("type"), 6) - 0.5)
            ev.append((c, 1, g))
            gt = c + GDUR.get(g.get("type"), 6)
        ev.sort(key=lambda e: (e[0], e[1]))
        cur = None  # (sc, sid, path)
        t = s0
        gfx_until = -1
        for i, (et, kind, pay) in enumerate(ev):
            nxt = ev[i + 1][0] if i + 1 < len(ev) else s1
            if kind == 0:
                sid = f"s{n:03d}"
                spec = {k: v for k, v in pay.items() if k not in ("move", "fx", "amb", "focus", "say")}
                spec["seed"] = spec.get("seed", n * 7 + 3) + 1000 * reseed.get(sid, 0)
                items.append({"id": sid, "w": int(W * 1.2), "h": int(H * 1.2), "spec": spec})
                cur = (pay, sid, os.path.join(scene_dir, sid + ".png"), n)
                start = max(et, gfx_until)
                if nxt > start + 0.3:
                    shots.append(_img_shot(pay, sid, cur[2], start, nxt - start, n))
            else:
                d = GDUR.get(pay.get("type"), 6)
                sid = f"g{n:03d}"
                shots.append({"kind": "clip", "path": os.path.join(work, f"gfx_{sid}.mp4"), "start": et, "dur": d, "gfx": pay,
                              "bg": cur[2] if cur else None, "fx": [], "amb": shots[-1]["amb"] if shots else [], "seed": n, "sfx": "whoosh"})
                gfx_until = et + d
                # the picture continues after the graphic until the next idea
                if cur and nxt > gfx_until + 0.8:
                    shots.append(dict(_img_shot(cur[0], cur[1], cur[2], gfx_until, nxt - gfx_until, cur[3]), move="out"))
            n += 1
        # trim overlaps (a picture never runs under a later shot)
    shots.sort(key=lambda x: x["start"])
    # no flicker: a picture shorter than 1.5 s is dropped and the shot before it simply runs longer
    keep = []
    for k, sh in enumerate(shots):
        nxt = shots[k + 1]["start"] if k + 1 < len(shots) else timeline["total"]
        if keep and sh["kind"] == "img" and nxt - sh["start"] < 1.5:
            continue
        keep.append(sh)
    shots = keep
    for a, b in zip(shots, shots[1:]):
        a["dur"] = max(0.5, b["start"] - a["start"])
    if shots:
        shots[-1]["dur"] = max(0.5, timeline["total"] - shots[-1]["start"])
    return shots, items


VARIANTS = [("in", [0.5, 0.5]), ("left", [0.5, 0.45]), ("out", [0.4, 0.5]), ("right", [0.5, 0.55]),
            ("up", [0.6, 0.5]), ("down", [0.45, 0.4])]


def _split(shots, maxdur, sub_xf, punch=False):
    """Long holds on one picture lose viewers. Cut each long picture shot into several camera set-ups (another
    framing and camera move of the same picture) so something changes every few seconds.
    maxdur: number, or function(start) -> number (faster cutting in the opening hook)."""
    out = []
    for s in shots:
        md = maxdur(s["start"]) if callable(maxdur) else maxdur
        if s["kind"] != "img" or s["dur"] <= md * 1.25:
            out.append(s)
            continue
        n = int(-(-s["dur"] // md))
        d = s["dur"] / n
        base = next((k for k, v in enumerate(VARIANTS) if v[0] == s.get("move")), 0)
        for k in range(n):
            mv, fc = VARIANTS[(base + 2 * k) % len(VARIANTS)]
            sub = dict(s, start=s["start"] + k * d, dur=d)
            if k:
                sub.update(move=mv, focus=[(a + b) / 2 for a, b in zip(fc, s.get("focus", [0.5, 0.5]))], xf=sub_xf,
                           sfx=None, punch=punch)
            out.append(sub)
    return out


def _graphics(shots, W, H):
    for s in shots:
        if s["kind"] == "clip" and not os.path.exists(s["path"]):
            frames = int((s["dur"] + compose.XF + 0.3) * compose.FPS)
            graphics.render(s["gfx"], frames, W, H, s["path"], bg_path=s["bg"])


def _mux(video, audio_m4a, out):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", audio_m4a, "-map", "0:v", "-map", "1:a",
                    "-c", "copy", "-shortest", "-movflags", "+faststart", out], check=True)
    return out


def make_long(pkg, work):
    STYLE["style"] = pkg.get("style")
    W, H = 1920, 1080
    voice, tlf = os.path.join(work, "voice.wav"), os.path.join(work, "timeline.json")
    if not os.path.exists(tlf):
        tts.narrate([s["narration"] for s in pkg["sections"]], voice, tlf)
    tl = json.load(open(tlf))
    total = tl["total"]
    log.info("Long narration: %.1f min", total / 60)
    shots, items = _plan(pkg["kit"]["scenes"], [s.get("graphics") or [] for s in pkg["sections"]], tl,
                         os.path.join(work, "scenes"), work, W, H)
    _render_scenes(items, os.path.join(work, "scenes"))
    _graphics(shots, W, H)
    sec_starts = {round(x["start"], 2) for x in tl["sections"]}
    for sh in shots:
        if round(sh["start"], 2) in sec_starts:
            sh["sfx"] = "whoosh"
    vshots = shots  # no automatic re-framing: a picture changes only when the story moves on
    ass = subs.make_ass(tl, os.path.join(work, "long.ass"), W, H)
    card = subs.like_subscribe_card(os.path.join(work, "card.png"), 1.0)
    end_s = next((s for s in reversed(tl["sentences"]) if "subscribe" in s["text"].lower()), tl["sentences"][-1])
    video = compose.render(vshots, total, W, H, os.path.join(work, "long_video.mp4"), work, ass=ass,
                           chunks=int(os.environ.get("KIT_CHUNKS", "4")), overlay=card,
                           overlay_t=(end_s["start"] - 1.0, total - 0.5))
    a = audio.mix(voice, shots, total, pkg.get("music_mood", "melancholic"), work, os.path.join(work, "long_audio.m4a"))
    return _mux(video, a, os.path.join(work, "long_final.mp4")), vshots


def make_short(pkg, work, with_shots=False):
    STYLE["style"] = pkg.get("style")
    W, H = 1080, 1920
    sw = os.path.join(work, "short")
    os.makedirs(sw, exist_ok=True)
    voice, tlf = os.path.join(sw, "short_voice.wav"), os.path.join(sw, "short_timeline.json")
    if not os.path.exists(tlf):
        tts.narrate([pkg["short"]["narration"]], voice, tlf, lead_in=0.15, gap=0.22, speed=1.03, tail=1.2)
    tl = json.load(open(tlf))
    total = min(59.0, tl["total"])
    scenes = pkg["kit"]["short_scenes"]
    reseed = _reseed(work)
    st = _cued(scenes, tl, 0.0, total, None, min_dur=1.6) + [total]
    shots, items = [], []
    for k, sc in enumerate(scenes):
        sid = f"v{k:02d}"
        spec = {x: v for x, v in sc.items() if x not in ("move", "fx", "amb", "focus", "say")}
        spec["seed"] = spec.get("seed", k * 11 + 5) + 1000 * reseed.get(sid, 0)
        items.append({"id": sid, "w": int(W * 1.2), "h": int(H * 1.2), "spec": spec})
        shots.append({"kind": "img", "path": os.path.join(sw, "scenes", sid + ".png"), "start": st[k], "dur": st[k + 1] - st[k],
                      "move": sc.get("move", ["in", "out"][k % 2]),
                      "fx": sc.get("fx") if (sc.get("ai") or sc.get("photo")) else sc.get("fx") or (["rain", "flash"] if sc.get("sky") == "storm" else ["dust"]),
                      "amb": sc.get("amb") if (sc.get("ai") or sc.get("photo")) else sc.get("amb") or (["rain", "thunder"] if sc.get("sky") == "storm" else ["jungle"]),
                      "focus": sc.get("focus", [0.5, 0.5]), "seed": 100 + k, "xf": 0.18, "punch": k > 0,
                      "flash_in": bool(sc.get("flash")),
                      "sfx": "impact" if k == 0 else "whoosh", "say": sc.get("say", "")})
    _render_scenes(items, os.path.join(sw, "scenes"))
    ashots = shots
    hook = pkg["short"].get("hook_text") or ""
    ass = subs.make_ass(tl, os.path.join(sw, "short.ass"), W, H, short=True, hook=hook)
    card = subs.like_subscribe_card(os.path.join(sw, "card.png"), 1.15)
    end_s = next((s for s in reversed(tl["sentences"]) if "subscribe" in s["text"].lower()), tl["sentences"][-1])
    video = compose.render(shots, total, W, H, os.path.join(sw, "short_video.mp4"), sw, ass=ass, chunks=2,
                           overlay=card, overlay_t=(end_s["start"], total), short=True)
    a = audio.mix(voice, ashots, total, pkg.get("music_mood", "melancholic"), sw, os.path.join(sw, "short_audio.m4a"), music_db=-18)
    out = _mux(video, a, os.path.join(sw, "short_final.mp4"))
    return (out, shots, os.path.join(sw, "short.ass")) if with_shots else out


def make_thumbnails(pkg, work):
    STYLE["style"] = pkg.get("style")
    td = os.path.join(work, "thumb_scenes")
    items = [{"id": f"t{k}", "w": 1920, "h": 1080, "spec": dict(sc, seed=sc.get("seed", 50 + k))}
             for k, sc in enumerate(pkg["kit"]["thumb_scenes"])]
    _render_scenes(items, td)
    imgs = [os.path.join(td, f"t{k}.png") for k in range(len(items))]
    texts = pkg.get("thumbnail_texts") or [pkg["title"].split(":")[0]]
    return thumbs.make_variants(imgs, texts, os.path.join(work, "thumbs"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    pkg = json.load(open(sys.argv[1]))
    work = sys.argv[2]
    what = sys.argv[3] if len(sys.argv) > 3 else "all"
    os.makedirs(work, exist_ok=True)
    if what in ("all", "thumbs"):
        print(make_thumbnails(pkg, work))
    if what in ("all", "short"):
        print(make_short(pkg, work))
    if what in ("all", "long"):
        print(make_long(pkg, work)[0])


# ---------------------------------------------------------------- check + automatic repair
SOFT = ("blurry frame", "blank frame")


def _reseed_file(work):
    return os.path.join(work, "reseed.json")


def _apply_fixes(probs, work, out_files):
    """Delete what has to be re-rendered. Picture problems get a new random seed for that scene."""
    rs = _reseed_file(work)
    reseed = json.load(open(rs)) if os.path.exists(rs) else {}
    for p in probs:
        sh = p.get("shot")
        if sh and os.path.exists(sh):
            os.remove(sh)
            if sh.endswith(".png"):
                key = os.path.basename(sh)[:-4]
                reseed[key] = reseed.get(key, 0) + 1
        if p["problem"].startswith(("silence", "no audio", "audio level")):
            for f in ("voice.wav", "timeline.json", "short/short_voice.wav", "short/short_timeline.json"):
                if os.path.exists(os.path.join(work, f)):
                    os.remove(os.path.join(work, f))
    json.dump(reseed, open(rs, "w"))
    for f in out_files:
        if os.path.exists(f):
            os.remove(f)


def make_checked(pkg, work, attempts=3, kinds=("short", "long")):
    """Render thumbnails, Short and long video; check each and repair automatically before publishing."""
    from . import qa
    report = {}
    thumbs_out = make_thumbnails(pkg, work) if "long" in kinds else []
    bad = [t for t in thumbs_out if qa.check_image(t, 1280, 720)]
    if bad:
        log.warning("Thumbnail problem in %s, re-rendering with new pictures", bad)
        shutil.rmtree(os.path.join(work, "thumb_scenes"), ignore_errors=True)
        for k, sc in enumerate(pkg["kit"]["thumb_scenes"]):
            sc["seed"] = sc.get("seed", 50 + k) + 97
        thumbs_out = make_thumbnails(pkg, work)
    for kind in kinds:
        for attempt in range(attempts):
            if kind == "short":
                out, shots, ass = make_short(pkg, work, with_shots=True)
            else:
                out, shots = make_long(pkg, work)
                ass = os.path.join(work, "long.ass")
            probs = qa.check(out, kind, shots, ass)
            hard = [p for p in probs if not p["problem"].startswith(SOFT)]
            report[kind] = {"attempts": attempt + 1, "problems": [p["problem"] for p in probs]}
            if not probs or (attempt == attempts - 1 and not hard):
                break
            if attempt == attempts - 1:
                raise RuntimeError(f"QA failed for the {kind} after {attempts} attempts: "
                                   + "; ".join(p["problem"] for p in hard))
            log.warning("QA %s attempt %d: %d problem(s), repairing", kind, attempt + 1, len(probs))
            d = os.path.join(work, "short") if kind == "short" else work
            _apply_fixes(probs, work, [out, os.path.join(d, f"{kind}_video.mp4")])
        report[kind]["file"] = out
    json.dump(report, open(os.path.join(work, "qa_report.json"), "w"), indent=1)
    return report.get("long", {}).get("file"), report["short"]["file"], thumbs_out, report
