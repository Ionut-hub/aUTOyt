"""Validate a package JSON before committing it:  python tools/check_package.py packages/queue/<file>.json"""
import json
import sys

sys.path.insert(0, ".")
from autoyt import config  # noqa: E402
try:
    from autoyt.writer import SCHEMA  # noqa: E402
except ImportError:  # the anthropic package is not needed just to check a package
    SCHEMA = {"required": ["topic", "why_this_topic", "title", "description", "tags", "music_mood", "thumbnail_query",
                           "thumbnail_texts", "sections", "short"],
              "properties": {"music_mood": {"enum": ["mysterious", "epic", "melancholic", "calm", "tense", "uplifting"]}}}

p = json.load(open(sys.argv[1]))
errs = []
if p.get("review") is not True:
    errs.append('"review": true is required: every video is uploaded private, watched, then published')
if p.get("short_only"):
    # stand-alone Short: needs short, kit.short_scenes, long_link, tags
    for k in ("short", "kit", "long_link", "tags", "music_mood"):
        if k not in p:
            errs.append(f"missing {k}")
    p.setdefault("sections", [])
    p.setdefault("slot", "main")
for k in ([] if p.get("short_only") else SCHEMA["required"]) + ["slot"]:
    if k not in p:
        errs.append(f"missing {k}")
if p.get("slot") not in ("morning", "evening", "main"):
    errs.append("slot must be main (or morning/evening)")
if p.get("engine") == "kit":
    SKY = {"day", "dawn", "dusk", "night", "storm", "overcast", "green", "arctic", "winter"}
    LAYERS = {"mountains", "hills", "jungle", "junglenear", "river", "stream", "city", "ground", "snow", "ice", "trench",
              "wire"}
    SPECIAL = {"cabin", "window", "book", "fall", "portrait", "canopytop"}
    PROPS = {"plane", "figure", "seats", "birds", "vultures", "hut", "boat", "caiman", "bats", "hospital", "building",
             "tower", "bolt", "fire", "heli", "searchlight", "soldier", "soldiers", "tree", "lantern", "crosses", "tent",
             "bear", "ship", "ball"}
    POSES = {"walk", "wade", "sit", "lie", "stand", "man", "woman", "wave"}
    FX = {"rain", "flash", "dust", "fireflies", "snow"}
    AMB = {"rain", "thunder", "jungle", "wind"}
    MOVES = {"in", "out", "left", "right", "up", "down"}
    kit = p.get("kit") or {}

    def chk(sc, where):
        # ion (2026-12-12): no drawn/animated scenes any more, only real photos or realistic AI images
        if not (sc.get("ai") or sc.get("photo")):
            errs.append(f"{where}: needs \"ai\" (realistic AI picture prompt) or \"photo\" (Commons search)")
            return
        if sc.get("ai") and len(sc["ai"].split()) < 8:
            errs.append(f"{where}: ai prompt too short, describe the shot (subject, place, time, light, camera)")
        for x in sc.get("fx", []):
            if x not in FX:
                errs.append(f"{where}: fx {x}")
        for x in sc.get("amb", []):
            if x not in AMB:
                errs.append(f"{where}: amb {x}")
        if sc.get("move", "in") not in MOVES:
            errs.append(f"{where}: move {sc.get('move')}")
        return
        if sc.get("sky", "day") not in SKY:
            errs.append(f"{where}: sky {sc.get('sky')}")
        if sc.get("special") and sc["special"] not in SPECIAL:
            errs.append(f"{where}: special {sc['special']}")
        for l in sc.get("layers", []):
            if l not in LAYERS:
                errs.append(f"{where}: layer {l}")
        for pr in sc.get("props", []):
            if pr.get("t") not in PROPS:
                errs.append(f"{where}: prop {pr.get('t')}")
            if pr.get("t") == "figure" and pr.get("pose", "walk") not in POSES:
                errs.append(f"{where}: pose {pr.get('pose')}")
        for x in sc.get("fx", []):
            if x not in FX:
                errs.append(f"{where}: fx {x}")
        for x in sc.get("amb", []):
            if x not in AMB:
                errs.append(f"{where}: amb {x}")
        if sc.get("move", "in") not in MOVES:
            errs.append(f"{where}: move {sc.get('move')}")
    sc_all = kit.get("scenes", [])
    if not p.get("short_only") and len(sc_all) != len(p.get("sections", [])):
        errs.append("kit.scenes needs one list of scenes per section")
    for i, lst in enumerate(sc_all):
        if not (2 if i == len(sc_all) - 1 else 5) <= len(lst) <= 14:
            errs.append(f"kit.scenes[{i}]: need 5-14 scenes, one per idea (the last, short outro section: 2+)")
        for j, sc in enumerate(lst):
            chk(sc, f"kit.scenes[{i}][{j}]")
    if not 6 <= len(kit.get("short_scenes", [])) <= 14:
        errs.append("kit.short_scenes: need 6-14 (one per idea of the narration)")
    hook = (p.get("short") or {}).get("hook_text", "")
    if not hook or len(hook.split()) > 6:
        errs.append("short.hook_text: need a 2-6 word on-screen hook for the first 3 seconds")
    for j, sc in enumerate(kit.get("short_scenes", [])):
        chk(sc, f"kit.short_scenes[{j}]")
    if not p.get("short_only") and len(kit.get("thumb_scenes", [])) != 3:
        errs.append("kit.thumb_scenes: need exactly 3")
    for j, sc in enumerate(kit.get("thumb_scenes", [])):
        chk(sc, f"kit.thumb_scenes[{j}]")
words = sum(len(s.get("narration", "").split()) for s in p.get("sections", []))
if p.get("short_only"):
    sw = len(p.get("short", {}).get("narration", "").split())
    if not 70 <= sw <= 145:
        errs.append(f"short narration has {sw} words, need 80-140")
    import re as _re
    _n = lambda t: " ".join(_re.sub(r"[^a-z0-9 ]+", "", _re.sub(r"[-\u2014\u2013]", " ", t.lower())).split())
    body, pos = _n(p["short"].get("narration", "")), 0
    for j, sc in enumerate(p["kit"].get("short_scenes", [])):
        say = _n(sc.get("say", ""))
        if not say and j:
            errs.append(f"kit.short_scenes[{j}]: add \"say\" (the narration words this picture shows)")
        elif say:
            k = body.find(say, pos)
            if k < 0:
                errs.append(f"kit.short_scenes[{j}]: say '{sc.get('say')}' not found in the narration (or out of order)")
            pos = max(pos, k + 1)
    print("\n".join(errs) or f"OK: Short only, {sw} words")
    sys.exit(1 if errs else 0)
if not config.LONG_MIN_WORDS <= words <= config.LONG_MAX_WORDS + 200:
    errs.append(f"long narration has {words} words, need {config.LONG_MIN_WORDS}-{config.LONG_MAX_WORDS}")
sw = len(p.get("short", {}).get("narration", "").split())
if not 90 <= sw <= 145:
    errs.append(f"short narration has {sw} words, need 100-140")
for i, s in enumerate(p.get("sections", [])):
    if len(s.get("visual_queries", [])) < 5:
        errs.append(f"section {i}: need 6-10 visual_queries")
gr = [g for s in p.get("sections", []) for g in s.get("graphics", [])]
if not 6 <= len(gr) <= 14:
    errs.append(f"{len(gr)} graphics, need 8-12")
for g in gr:
    t = g.get("type")
    if t not in ("map", "date", "stat", "timeline"):
        errs.append(f"bad graphic type {t}")
    if t == "map" and not (g.get("place") and -90 <= float(g.get("lat", 0)) <= 90 and
                           -180 <= float(g.get("lon", 0)) <= 180 and (g.get("lat") or g.get("lon"))):
        errs.append(f"map needs place + lat/lon: {g}")
    if t == "timeline" and not 3 <= len(g.get("events", [])) <= 5:
        errs.append("timeline needs 3-5 events")
    if t in ("date", "stat") and not g.get("value"):
        errs.append(f"{t} needs value")
if not any(g.get("type") == "map" for g in gr):
    errs.append("add at least one map")
tt = p.get("thumbnail_texts", [])
if len(tt) != 3 or any(not 1 <= len(t.split()) <= 5 for t in tt):
    errs.append("thumbnail_texts: exactly 3 hooks of 2-4 words")
if len(p.get("title", "")) > 70:
    errs.append("title over 70 chars")
if p.get("music_mood") not in SCHEMA["properties"]["music_mood"]["enum"]:
    errs.append("bad music_mood")
# every picture must say which words it illustrates ("say": a phrase copied from the narration), in order
import re as _re
_n = lambda t: " ".join(_re.sub(r"[^a-z0-9 ]+", "", _re.sub(r"[-\u2014\u2013]", " ", t.lower())).split())
def _cues(lst, text, where, first_free=True):
    pos, body = 0, _n(text)
    for j, sc in enumerate(lst):
        say = _n(sc.get("say", ""))
        if not say:
            if not (first_free and j == 0):
                errs.append(f"{where}[{j}]: add \"say\" (the narration words this picture shows)")
            continue
        k = body.find(say, pos)
        if k < 0:
            errs.append(f"{where}[{j}]: say '{sc.get('say')}' not found in the narration (or out of order)")
        else:
            pos = k + 1
for i, lst in enumerate((p.get("kit") or {}).get("scenes", [])):
    if i < len(p.get("sections", [])):
        _cues(lst, p["sections"][i]["narration"], f"kit.scenes[{i}]")
_cues((p.get("kit") or {}).get("short_scenes", []), p.get("short", {}).get("narration", ""), "kit.short_scenes")
print("\n".join(errs) or f"OK: {words} words long, {sw} words short")
sys.exit(1 if errs else 0)
