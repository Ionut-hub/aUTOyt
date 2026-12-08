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
if len(p.get("title", "")) > 70:
    errs.append("title over 70 chars")
if p.get("music_mood") not in SCHEMA["properties"]["music_mood"]["enum"]:
    errs.append("bad music_mood")
print("\n".join(errs) or f"OK: {words} words long, {sw} words short")
sys.exit(1 if errs else 0)
