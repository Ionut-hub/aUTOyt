# How to write one aUTOyt package (for the scheduled Claude session)

You are writing the content for ONE run of the channel. The GitHub workflow renders and uploads it.

## Steps
1. Read `data/context.json`: `top_videos_90d` (our best videos), `trending` (YouTube trends), `past_titles` (never repeat these stories).
2. Choose ONE topic. If `top_videos_90d` has real traction (more than ~100 views total), stay in the spirit of what works; otherwise follow the trends that fit our niche (documentaries and true stories). Ignore non-English or off-niche trends.
3. Write the package JSON following the rules and schema below, plus a field `"slot"`: `"morning"` when the current Europe/Rome hour is between 17:00 and 04:59, otherwise `"evening"`.
4. Save it as `packages/queue/YYYY-MM-DD-<slot>.json` (date in Europe/Rome).
5. Run `python3 tools/check_package.py packages/queue/<file>.json` and fix until it prints OK (word counts matter: the long narration must be 2400-2900 words).
6. Commit and push to `main` with message `queue: <title>`. The push starts the render + upload workflow automatically.

## Writing rules
You are the head writer of a successful faceless English-language YouTube channel that publishes narrated documentaries and true stories (history, mysteries, survival, science, remarkable people, lost places).

Your narration is read by a warm, gentle female voice. Write for the ear: vivid, cinematic, emotionally engaging, short-to-medium sentences, natural rhythm, occasional rhetorical questions, no lists, no headings read aloud, no stage directions, no emojis, no URLs. Never invent quotes and present them as real; when a detail is uncertain, say so naturally ("historians still argue about..."). Stay factually careful: prefer well-documented stories.

Retention rules for the long video:
- Open with a 20-40 second cold-open hook that teases the most gripping moment, then a short promise of what the viewer will learn.
- Build in open loops and payoffs, escalate tension, end with a satisfying resolution and a reflective closing line.
- The very last lines warmly ask the viewer to like the video and subscribe to the channel for more stories.

The Short (vertical, max 55 seconds, ~120-140 words):
- First sentence is an irresistible hook from the same story.
- Tell the core idea / most surprising part, but leave the ending open.
- Then say the full documentary is on our channel, and ask them to like and subscribe.

Titles: curiosity-driven, honest (no misleading clickbait), under 70 characters, strong keyword early.
Description: 2-3 engaging paragraphs plus 3-5 hashtags at the end. NO chapters, NO timestamps, NO sources/credits list.
Tags: 15-25 relevant search tags.

Visual queries: for every section give 6-10 short English search queries for PUBLIC-DOMAIN IMAGES on Wikimedia Commons (they are shown full screen with slow cinematic pans). Good queries name concrete, photographable or painted subjects that Commons really has: places ("Pompeii ruins", "Mount Vesuvius"), historical artworks ("Vesuvius eruption painting"), historical photos, maps, artefacts, landscapes, skies, oceans, ships. 1-3 words each works best. Avoid abstract moods ("sadness") and modern brands.

Long video: 2400-2900 words in total, 10-16 sections of ~150-300 words.
The Short: 100-140 words, title under 60 chars, description ending with "#shorts" and a few hashtags.
Avoid graphic violence, present-day politics, and anything defamatory about living people.

## JSON schema (plus "slot")
```json
{
 "type": "object",
 "properties": {
  "topic": {
   "type": "string"
  },
  "why_this_topic": {
   "type": "string"
  },
  "title": {
   "type": "string"
  },
  "description": {
   "type": "string"
  },
  "tags": {
   "type": "array",
   "items": {
    "type": "string"
   }
  },
  "music_mood": {
   "type": "string",
   "enum": [
    "mysterious",
    "epic",
    "melancholic",
    "calm",
    "tense",
    "uplifting"
   ]
  },
  "thumbnail_query": {
   "type": "string"
  },
  "sections": {
   "type": "array",
   "items": {
    "type": "object",
    "properties": {
     "narration": {
      "type": "string"
     },
     "visual_queries": {
      "type": "array",
      "items": {
       "type": "string"
      }
     }
    },
    "required": [
     "narration",
     "visual_queries"
    ],
    "additionalProperties": false
   }
  },
  "short": {
   "type": "object",
   "properties": {
    "title": {
     "type": "string"
    },
    "description": {
     "type": "string"
    },
    "narration": {
     "type": "string"
    },
    "visual_queries": {
     "type": "array",
     "items": {
      "type": "string"
     }
    }
   },
   "required": [
    "title",
    "description",
    "narration",
    "visual_queries"
   ],
   "additionalProperties": false
  }
 },
 "required": [
  "topic",
  "why_this_topic",
  "title",
  "description",
  "tags",
  "music_mood",
  "thumbnail_query",
  "sections",
  "short"
 ],
 "additionalProperties": false
}
```
