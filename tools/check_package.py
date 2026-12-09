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
for k in SCHEMA["required"] + ["slot"]:
    if k not in p:
        errs.append(f"missing {k}")
if p.get("slot") not in ("morning", "evening", "main"):
    errs.append("slot must be main (or morning/evening)")
if p.get("engine") == "kit":
    SKY = {"day", "dawn", "dusk", "night", "storm", "overcast", "green"}
    LAYERS = {"mountains", "hills", "jungle", "junglenear", "river", "stream", "city", "ground"}
    SPECIAL = {"cabin", "window", "book", "fall", "portrait", "canopytop"}
    PROPS = {"plane", "figure", "seats", "birds", "vultures", "hut", "boat", "caiman", "bats", "hospital", "building",
             "tower", "bolt", "fire", "heli", "searchlight"}
    POSES = {"walk", "wade", "sit", "lie", "stand", "man", "woman"}
    FX = {"rain", "flash", "dust", "fireflies"}
    AMB = {"rain", "thunder", "jungle", "wind"}
    MOVES = {"in", "out", "left", "right", "up", "down"}
    kit = p.get("kit") or {}

    def chk(sc, where):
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
    if len(sc_all) != len(p.get("sections", [])):
        errs.append("kit.scenes needs one list of scenes per section")
    for i, lst in enumerate(sc_all):
        if not 4 <= len(lst) <= 8:
            errs.append(f"kit.scenes[{i}]: need 4-8 scenes (about one every 9-12 s)")
        for j, sc in enumerate(lst):
            chk(sc, f"kit.scenes[{i}][{j}]")
    if not 6 <= len(kit.get("short_scenes", [])) <= 12:
        errs.append("kit.short_scenes: need 6-12")
    for j, sc in enumerate(kit.get("short_scenes", [])):
        chk(sc, f"kit.short_scenes[{j}]")
    if len(kit.get("thumb_scenes", [])) != 3:
        errs.append("kit.thumb_scenes: need exactly 3")
    for j, sc in enumerate(kit.get("thumb_scenes", [])):
        chk(sc, f"kit.thumb_scenes[{j}]")
words = sum(len(s.get("narration", "").split()) for s in p.get("sections", []))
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
print("\n".join(errs) or f"OK: {words} words long, {sw} words short")
sys.exit(1 if errs else 0)
