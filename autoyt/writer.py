"""Claude picks the topic and writes everything: long script, Short script, title, description, tags."""
import json
import logging

import anthropic

from . import config

log = logging.getLogger(__name__)

SYSTEM = """You are the head writer of a successful faceless English-language YouTube channel that publishes \
narrated documentaries and true stories (history, mysteries, survival, science, remarkable people, lost places).

Your narration is read by a warm, gentle female voice. Write for the ear: vivid, cinematic, emotionally engaging, \
short-to-medium sentences, natural rhythm, occasional rhetorical questions, no lists, no headings read aloud, \
no stage directions, no emojis, no URLs. Never invent quotes and present them as real; when a detail is uncertain, \
say so naturally ("historians still argue about..."). Stay factually careful: prefer well-documented stories.

Retention rules for the long video:
- Open with a 20-40 second cold-open hook that teases the most gripping moment, then a short promise of what the viewer will learn.
- Build in open loops and payoffs, escalate tension, end with a satisfying resolution and a reflective closing line.
- The very last lines warmly ask the viewer to like the video and subscribe to the channel for more stories.

The Short (vertical, max 55 seconds, ~120-140 words):
- First sentence is an irresistible hook from the same story.
- Tell the core idea / most surprising part, but leave the ending open.
- Then say the full documentary is on our channel, and ask them to like and subscribe.

Thumbnails: "thumbnail_query" = the most dramatic, recognisable picture to search on Wikimedia Commons \
(1-3 words). "thumbnail_texts" = exactly 3 DIFFERENT hooks for an A/B/C test, 2-4 words each, big-bold-text \
style, complementing (not repeating) the title, e.g. "18 YEARS ALONE", "LEFT BEHIND", "THE LAST OF HER PEOPLE".

Titles: curiosity-driven, honest (no misleading clickbait), under 70 characters, strong keyword early.
Description: 2-3 engaging paragraphs plus 3-5 hashtags at the end. NO chapters, NO timestamps, NO sources/credits list.
Tags: 15-25 relevant search tags.

Animated graphics (long video only): give 8-12 per video, at most 2 per section, placed in the section \
where the narration mentions them. They appear as elegant animated cards between the pictures:
- "map": zoom from a wide view to the place. Fill "place" (2-4 words), "lat"/"lon" (accurate decimal \
degrees!), "zoom_span" (degrees of longitude visible at the end: 1-3 for a town/island, 5-10 for a region, \
20-40 for a country), "title" a short subtitle (e.g. "60 miles off the California coast"). Use 2-3 maps per video.
- "date": a key year or date in "value" ("1835", "24 August 79 AD") with a 3-7 word "title".
- "stat": a striking number in "value" (digits only, e.g. "18", "2.5", "300000"), unit in "suffix" \
("years", "people", "miles"), and a 3-7 word "title". Only well-established numbers.
- "timeline": 3-5 "events" ({year, label} with labels of 2-5 words), plus a short "title". Use 1 per video.
Unused fields: empty strings, 0, or []. Keep all on-screen words short; the long video has NO other text.

Visual queries: for every section give 6-10 short English search queries for PUBLIC-DOMAIN IMAGES on \
Wikimedia Commons (they are shown full screen with slow cinematic pans). Good queries name concrete, \
photographable or painted subjects that Commons really has: places ("Pompeii ruins", "Mount Vesuvius"), \
historical artworks ("Vesuvius eruption painting"), historical photos, maps, artefacts, landscapes, \
skies, oceans, ships. 1-3 words each works best. Avoid abstract moods ("sadness") and modern brands."""

GRAPHIC = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": ["map", "date", "stat", "timeline"]},
        "title": {"type": "string"},
        "value": {"type": "string"},
        "suffix": {"type": "string"},
        "place": {"type": "string"},
        "lat": {"type": "number"},
        "lon": {"type": "number"},
        "zoom_span": {"type": "number"},
        "events": {"type": "array", "items": {
            "type": "object", "properties": {"year": {"type": "string"}, "label": {"type": "string"}},
            "required": ["year", "label"], "additionalProperties": False}},
    },
    "required": ["type", "title", "value", "suffix", "place", "lat", "lon", "zoom_span", "events"],
    "additionalProperties": False,
}

SCHEMA = {
    "type": "object",
    "properties": {
        "topic": {"type": "string"},
        "why_this_topic": {"type": "string"},
        "title": {"type": "string"},
        "description": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "music_mood": {"type": "string", "enum": ["mysterious", "epic", "melancholic", "calm", "tense", "uplifting"]},
        "thumbnail_query": {"type": "string"},
        "thumbnail_texts": {"type": "array", "items": {"type": "string"}},
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "narration": {"type": "string"},
                    "visual_queries": {"type": "array", "items": {"type": "string"}},
                    "graphics": {"type": "array", "items": GRAPHIC},
                },
                "required": ["narration", "visual_queries", "graphics"],
                "additionalProperties": False,
            },
        },
        "short": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "description": {"type": "string"},
                "narration": {"type": "string"},
                "visual_queries": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "description", "narration", "visual_queries"],
            "additionalProperties": False,
        },
    },
    "required": ["topic", "why_this_topic", "title", "description", "tags", "music_mood",
                 "thumbnail_query", "thumbnail_texts", "sections", "short"],
    "additionalProperties": False,
}


def write_package(top_videos: list[dict], trending: list[dict], past_titles: list[str], slot: str) -> dict:
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY or None)

    if top_videos:
        signal = ("Our channel's best performing videos of the last 90 days (views, minutes watched, avg % viewed):\n"
                  + "\n".join(f"- {v['title']} | {v['views']} views | {v['minutes_watched']} min | {v['avg_view_pct']}%"
                              for v in top_videos)
                  + "\n\nPick a NEW topic in the same spirit as what works best for us (same themes/angles), "
                    "optionally also inspired by these current YouTube trends:\n")
    else:
        signal = "Our channel has no performance data yet. Pick a topic inspired by what is trending on YouTube right now:\n"
    signal += "\n".join(f"- {t['title']}" + (f" ({t['views']:,} views)" if t.get("views") else "")
                        for t in trending[:60])

    prompt = f"""{signal}

Titles we ALREADY published (never repeat a story or angle):
{chr(10).join('- ' + t for t in past_titles[:100]) or '- (none yet)'}

This video goes live at {'5 AM' if slot == 'morning' else '5 PM'} Italy time; audience is worldwide English speakers.

Choose ONE documentary/true-story topic with high click and retention potential that fits our niche ({config.NICHE}). \
Avoid graphic violence details, politics of the current day, and anything that could be defamatory about living people.

Write the full package:
- Long video narration: {config.LONG_MIN_WORDS}-{config.LONG_MAX_WORDS} words in total (this is critical: 15-20 minutes), \
split into 10-16 sections of roughly 150-300 words each.
- The Short, plus its title (under 60 chars) and a short description that ends with "#shorts" and other hashtags.
- Title, description and tags for the long video as described."""

    with client.beta.messages.stream(
        model=config.CLAUDE_MODEL,
        max_tokens=64000,
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    ) as stream:
        msg = stream.get_final_message()

    if msg.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request; will retry next run")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("Script was cut off (max_tokens)")
    text = next(b.text for b in msg.content if b.type == "text")
    pkg = json.loads(text)
    words = sum(len(s["narration"].split()) for s in pkg["sections"])
    log.info("Topic: %s | %d words | title: %s", pkg["topic"], words, pkg["title"])
    if words < config.LONG_MIN_WORDS * 0.85:
        pkg = _extend(client, pkg, words)
    return pkg


def _extend(client, pkg: dict, words: int) -> dict:
    """If the script came out too short, ask Claude to expand each section."""
    log.info("Script too short (%d words), expanding", words)
    schema = {"type": "object", "properties": {"sections": SCHEMA["properties"]["sections"]},
              "required": ["sections"], "additionalProperties": False}
    with client.beta.messages.stream(
        model=config.CLAUDE_MODEL, max_tokens=64000, system=SYSTEM,
        messages=[{"role": "user", "content":
                   f"This documentary script has only {words} words. Expand it to "
                   f"{config.LONG_MIN_WORDS}-{config.LONG_MAX_WORDS} words with more vivid detail, context and "
                   f"tension, keeping the same structure, hook and ending. Return all sections.\n\n"
                   + json.dumps({"sections": pkg["sections"]})}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": schema}},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason in ("refusal", "max_tokens"):
        return pkg
    pkg["sections"] = json.loads(next(b.text for b in msg.content if b.type == "text"))["sections"]
    return pkg
