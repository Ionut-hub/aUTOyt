"""Cloud video kit: Kokoro voice + illustrated scenes + animated graphics + subtitles + score/SFX.

Package fields used (on top of the normal ones): engine="kit",
kit.scenes = [[scene, ...] per section], kit.short_scenes = [scene, ...], kit.thumb_scenes = [scene x3].
A scene is an svgkit spec plus optional: move (in/out/left/right/up/down), fx [rain, flash, dust, fireflies],
amb [rain, thunder, jungle, wind], focus [x, y].
"""
import json
import logging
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


def _render_scenes(items, out_dir):
    os.makedirs(out_dir, exist_ok=True)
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


def _plan(sections_scenes, section_graphics, timeline, scene_dir, work, W, H):
    shots, items = [], []
    reseed = _reseed(work)
    n = 0
    for si, (scenes, sec) in enumerate(zip(sections_scenes, timeline["sections"])):
        s0, s1 = sec["start"], sec["end"]
        gfx = (section_graphics[si] if si < len(section_graphics) else None) or []
        gdur = sum(GDUR.get(g.get("type"), 6) for g in gfx[:2])
        free = (s1 - s0) - gdur
        per = free / max(1, len(scenes))
        seq = []
        slots = {0: gfx[0]} if gfx else {}
        if len(gfx) > 1:
            slots[min(2, len(scenes) - 1)] = gfx[1]
        for k, sc in enumerate(scenes):
            seq.append(("img", sc, per))
            if k in slots:
                seq.append(("gfx", slots[k], GDUR.get(slots[k].get("type"), 6)))
        t = s0
        last_img = None
        for kind, sc, d in seq:
            sid = f"s{n:03d}"
            if kind == "img":
                spec = {k: v for k, v in sc.items() if k not in ("move", "fx", "amb", "focus")}
                spec["seed"] = spec.get("seed", n * 7 + 3) + 1000 * reseed.get(sid, 0)
                items.append({"id": sid, "w": int(W * 1.2), "h": int(H * 1.2), "spec": spec})
                path = os.path.join(scene_dir, sid + ".png")
                last_img = path
                shots.append({"kind": "img", "path": path, "start": t, "dur": d, "move": sc.get("move", MOVES[n % len(MOVES)]),
                              "fx": sc.get("fx") or (["rain", "flash"] if sc.get("sky") == "storm" else ["dust"]),
                              "amb": sc.get("amb") or (["rain", "thunder"] if sc.get("sky") == "storm" else ["jungle"] if "jungle" in (sc.get("layers") or []) or sc.get("floor") else ["wind"]),
                              "focus": sc.get("focus", [0.5, 0.5]), "seed": n})
            else:
                path = os.path.join(work, f"gfx_{sid}.mp4")
                shots.append({"kind": "clip", "path": path, "start": t, "dur": d, "gfx": sc, "bg": last_img,
                              "fx": [], "amb": shots[-1]["amb"] if shots else [], "seed": n})
            t += d
            n += 1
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
        if sh["kind"] == "clip" or round(sh["start"], 2) in sec_starts:
            sh["sfx"] = "whoosh"
    # cold open: a new framing every ~4 s for the first 40 s, then every ~7 s
    vshots = _split(shots, lambda t0: 4.2 if t0 < 40 else 7.0, 0.5)
    ass = subs.make_ass(tl, os.path.join(work, "long.ass"), W, H)
    card = subs.like_subscribe_card(os.path.join(work, "card.png"), 1.0)
    end_s = next((s for s in reversed(tl["sentences"]) if "subscribe" in s["text"].lower()), tl["sentences"][-1])
    video = compose.render(vshots, total, W, H, os.path.join(work, "long_video.mp4"), work, ass=ass,
                           chunks=int(os.environ.get("KIT_CHUNKS", "4")), overlay=card,
                           overlay_t=(end_s["start"] - 1.0, total - 0.5))
    a = audio.mix(voice, shots, total, pkg.get("music_mood", "melancholic"), work, os.path.join(work, "long_audio.m4a"))
    return _mux(video, a, os.path.join(work, "long_final.mp4")), vshots


def make_short(pkg, work, with_shots=False):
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
    per = total / len(scenes)
    shots, items = [], []
    for k, sc in enumerate(scenes):
        sid = f"v{k:02d}"
        spec = {x: v for x, v in sc.items() if x not in ("move", "fx", "amb", "focus")}
        spec["seed"] = spec.get("seed", k * 11 + 5) + 1000 * reseed.get(sid, 0)
        items.append({"id": sid, "w": int(W * 1.2), "h": int(H * 1.2), "spec": spec})
        shots.append({"kind": "img", "path": os.path.join(sw, "scenes", sid + ".png"), "start": k * per, "dur": per,
                      "move": sc.get("move", ["in", "out"][k % 2]),
                      "fx": sc.get("fx") or (["rain", "flash"] if sc.get("sky") == "storm" else ["dust"]),
                      "amb": sc.get("amb") or (["rain", "thunder"] if sc.get("sky") == "storm" else ["jungle"]),
                      "focus": sc.get("focus", [0.5, 0.5]), "seed": 100 + k, "xf": 0.25, "punch": True,
                      "sfx": "impact" if k == 0 else "whoosh"})
    _render_scenes(items, os.path.join(sw, "scenes"))
    # fast Short pacing: a new picture or framing every ~2.5 s, hard-ish cuts with a small punch-in
    ashots = shots  # ambience follows the pictures, not the framings
    shots = _split(shots, 2.6, 0.12, punch=True)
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
