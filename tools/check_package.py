"""Validate a package JSON before committing it:  python tools/check_package.py packages/queue/<file>.json"""
import json
import sys

sys.path.insert(0, ".")
from autoyt import config  # noqa: E402
from autoyt.writer import SCHEMA  # noqa: E402

p = json.load(open(sys.argv[1]))
errs = []
for k in SCHEMA["required"] + ["slot"]:
    if k not in p:
        errs.append(f"missing {k}")
if p.get("slot") not in ("morning", "evening"):
    errs.append("slot must be morning or evening")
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
