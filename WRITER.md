# How to write one aUTOyt package (for the scheduled Claude session)

You are writing the content for ONE run of the channel. The GitHub workflow renders and uploads it.

## Steps
1. Read `data/context.json`: `top_videos_90d` (our best videos), `trending` (YouTube trends), `past_titles` (never repeat these stories).
2. Choose ONE topic. If `top_videos_90d` has real traction (more than ~100 views total), stay in the spirit of what works; otherwise follow the trends that fit our niche (documentaries and true stories). Ignore non-English or off-niche trends.
3. Write the package JSON following the rules and schema below, plus these fields:
   `"slot": "main"`, `"engine": "kit"`, `"review": true`, and `"kit"` (illustrated scenes, see "Cloud video kit" below).
   The channel posts ONE long video + ONE Short every 2 days. `"review": true` means: GitHub renders, runs the
   automatic technical check and repairs, uploads both videos PRIVATE, and you then watch them (step 7).
4. Save it as `packages/queue/YYYY-MM-DD-main.json` (date in Europe/Rome).
5. Run `python3 tools/check_package.py packages/queue/<file>.json` and fix until it prints OK (word counts matter: the long narration must be 2400-2900 words).
6. Commit and push to `main` with message `queue: <title>`. The push starts the render + check + upload workflow automatically
   (about 60-80 minutes).
7. Watch the result (see "Review" at the end) as soon as `review/<YYYY-MM-DD-main>/info.json` appears on main, then push
   `review/<YYYY-MM-DD-main>/verdict.json`. "publish" makes both videos public right away.

## Writing rules
You are the head writer of a successful faceless English-language YouTube channel that publishes narrated documentaries and true stories (history, mysteries, survival, science, remarkable people, lost places).

Your narration is read by a warm, gentle female voice. Write for the ear: vivid, cinematic, emotionally engaging, short-to-medium sentences, natural rhythm, occasional rhetorical questions, no lists, no headings read aloud, no stage directions, no emojis, no URLs. Never invent quotes and present them as real; when a detail is uncertain, say so naturally ("historians still argue about..."). Stay factually careful: prefer well-documented stories.

Retention rules for the long video:
- The FIRST sentence is the hook: at most 12 words, drops the viewer into the most gripping moment or a striking
  contradiction ("She couldn't shoot a rifle. She outlived them all."). Never start with "In this video", "Welcome",
  a date or background. The first 30 seconds tease the climax, raise one big question, and promise the answer
  ("by the end, you'll know why...").
- Every 60-90 seconds re-hook: a short line that opens a new question or hints at what is coming ("But that was not
  the worst of it."). Mix sentence lengths: short punchy lines (they get a dramatic pause in the voice) between
  longer flowing ones. Use "?" for real questions to the viewer (the voice pauses after them).
- Build in open loops and payoffs, escalate tension, end with a satisfying resolution and a reflective closing line.
- The very last lines warmly ask the viewer to like the video and subscribe to the channel for more stories.

The Short (vertical, max 50 seconds, ~100-130 words):
- First sentence is an irresistible hook from the same story, under 1.5 seconds to the first surprising word.
- "short.hook_text": 2-6 words shown big at the top for the first 3 seconds (the on-screen hook, e.g. "ALONE WITH POLAR BEARS").
- Short punchy sentences; no slow background. Captions are word-by-word, so plain words work best.
- Tell the core idea / most surprising part, but leave the ending open.
- Then say the full documentary is on our channel, and ask them to like and subscribe.

Thumbnails: "thumbnail_query" = the most dramatic, recognisable picture to search on Wikimedia Commons (1-3 words). "thumbnail_texts" = exactly 3 DIFFERENT hooks for an A/B/C test, 2-4 words each, big-bold-text style, complementing (not repeating) the title, e.g. "18 YEARS ALONE", "LEFT BEHIND", "THE LAST OF HER PEOPLE".

Titles: curiosity-driven, honest (no misleading clickbait), under 70 characters, strong keyword early.
Description: 2-3 engaging paragraphs plus 3-5 hashtags at the end. NO chapters, NO timestamps, NO sources/credits list.
Tags: 15-25 relevant search tags.

Animated graphics (long video only): give 8-12 per video, at most 2 per section, placed in the section where the narration mentions them. They appear as elegant animated cards between the pictures:
- "map": zoom from a wide view to the place. Fill "place" (2-4 words), "lat"/"lon" (accurate decimal degrees!), "zoom_span" (degrees of longitude visible at the end: 1-3 for a town/island, 5-10 for a region, 20-40 for a country), "title" a short subtitle (e.g. "60 miles off the California coast"). Use 2-3 maps per video.
- "date": a key year or date in "value" ("1835", "24 August 79 AD") with a 3-7 word "title".
- "stat": a striking number in "value" (digits only, e.g. "18", "2.5", "300000"), unit in "suffix" ("years", "people", "miles"), and a 3-7 word "title". Only well-established numbers.
- "timeline": 3-5 "events" ({year, label} with labels of 2-5 words), plus a short "title". Use 1 per video.
Unused fields: empty strings, 0, or []. Keep all on-screen words short; the long video has NO other text.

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
  "thumbnail_texts": {
   "type": "array",
   "items": {
    "type": "string"
   }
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
     },
     "graphics": {
      "type": "array",
      "items": {
       "type": "object",
       "properties": {
        "type": {
         "type": "string",
         "enum": [
          "map",
          "date",
          "stat",
          "timeline"
         ]
        },
        "title": {
         "type": "string"
        },
        "value": {
         "type": "string"
        },
        "suffix": {
         "type": "string"
        },
        "place": {
         "type": "string"
        },
        "lat": {
         "type": "number"
        },
        "lon": {
         "type": "number"
        },
        "zoom_span": {
         "type": "number"
        },
        "events": {
         "type": "array",
         "items": {
          "type": "object",
          "properties": {
           "year": {
            "type": "string"
           },
           "label": {
            "type": "string"
           }
          },
          "required": [
           "year",
           "label"
          ],
          "additionalProperties": false
         }
        }
       },
       "required": [
        "type",
        "title",
        "value",
        "suffix",
        "place",
        "lat",
        "lon",
        "zoom_span",
        "events"
       ],
       "additionalProperties": false
      }
     }
    },
    "required": [
     "narration",
     "visual_queries",
     "graphics"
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
  "thumbnail_texts",
  "sections",
  "short"
 ],
 "additionalProperties": false
}
```

## Pictures (`"engine": "kit"`): real photos and realistic AI images, NEVER drawings
Rule from ion (2026-12-12): no animated / drawn scenes. Every scene is a real photo or a photo-realistic AI image
that shows exactly what the voice says at that moment. `visual_queries` and `thumbnail_query` are still required by
the schema but not used. Give:
```
"style": "optional extra style words for every AI picture of this video (e.g. 'black and white WW1 photograph look')",
"kit": {
  "scenes": [[scene, ...], ...],   // one list per section, 5-14 scenes: ONE PICTURE PER IDEA of the narration
  "short_scenes": [scene x 6-14],  // vertical, one picture per idea of the Short's narration
  "thumb_scenes": [scene x 3]      // A: subject on the RIGHT (text goes left), B: subject LEFT, C: subject centre
}
```
A scene: `{"say": "<3-6 words copied exactly from the narration>", "ai": "<prompt>", "photo": "<optional Commons search>",
"move": in|out|left|right|up|down, "fx": [rain|snow|dust|flash], "amb": [rain|thunder|jungle|wind]}`
- "say" (every scene except the first of a list): the picture appears when those words are spoken and stays until the
  next scene's words, so it always matches the voice and changes only when the story moves on (never on a timer).
- "ai": START with the exact thing the words name ("A propeller airliner breaking apart in a lightning storm, ..."),
  one clear main subject the AI can draw; avoid impossible combinations it ignores (tiny objects far away, several
  separate actions). A concrete shot description, 15-40 words: subject, action, place, period, time of day, light, camera
  (wide / close-up / aerial / from behind). Photo-realistic documentary style is added automatically. Real people:
  never their face as if it were a real photo: show them from behind, in silhouette, at a distance, or their hands /
  objects. Period-correct clothes, vehicles, weapons. No text in the picture. No gore.
- "photo": for well-documented historical subjects, a 2-4 word Wikimedia Commons search for a real public-domain photo
  or painting (e.g. "Christmas truce 1914"); the "ai" prompt is the fallback when nothing fits.
- Vertical Shorts: captions sit at 76% of the height and the hook at the top: describe the subject in the middle
  of the frame.
- Graphics can also carry "say" (else they appear when their value is spoken).
check_package.py rejects scenes without "ai"/"photo" and a "say" that is not in the narration or out of order.
The review folder has `media_log.json` (which source each picture came from): a "FALLBACK" entry means the picture
could not be made and the previous one was reused: fix the prompt and re-render.

## Stand-alone Short (a Short for a video already on the channel)
`{"short_only": true, "slot": "main", "engine": "kit", "review": true, "long_link": "https://youtu.be/<id>",
"title", "music_mood", "tags", "short": {title, hook_text, description, narration, visual_queries}, "kit": {"short_scenes": [...]}}`
Save as `packages/queue/<date>-short-<name>.json`; check_package must print OK. It is uploaded PRIVATE with
review/<name>/ (short sheets every 2 s); watch it like any video and push verdict.json. NOTHING is ever published
without a review. Render it locally first and look at it:
`python3 -c "import json,sys; sys.path.insert(0,'.'); from autoyt.kit import build; build.make_checked(json.load(open('<file>')), '/tmp/w', kinds=('short',))"`
(needs `pip install -r requirements.txt`; Chromium/Playwright are preinstalled in Claude sessions).

## Review (step 7)
`review/<name>/` holds: `long_sheet_*.jpg` (a frame every 15 s, time in yellow), `short_sheet_*.jpg` (every 3 s),
`info.json` (links, length, `audio_levels_long` loudness per 30 s, thumbnails), `qa_report.json` (automatic
check: problems found and how many repair attempts), `*_subtitles.txt`, and the thumbnails in `thumbnails/<longId>/`.
Look at every sheet and thumbnail, frame by frame. Check (rule from ion: check ALL errors before posting anything):
captions never cover a face/figure or run off screen; every picture matches the words spoken at that moment; no
broken/odd drawings (stick-like limbs, floating objects, figures cut by the frame edge); no picture under 1.5 s; pictures match the story and are not empty, broken, black or blurry;
subtitles readable and matching the narration; LIKE/SUBSCRIBE card at the end; audio levels steady (no long drop
below -40 dB, peaks under 1.0); Short is vertical and under 60 s; thumbnail text readable.
- All good -> `{"decision": "publish", "notes": "<one line>"}`.
- Something ruins it -> fix it yourself: edit the package (other scenes/seeds, wording), save it as
  `packages/queue/<same date>-main-fix.json` with `"review": true`, push, and write
  `{"decision": "hold", "notes": "<why>"}` for the broken one. Then review the new render the same way.
- Nothing is ever published without a verdict (no automatic fallback). `{"decision": "publish", "at": "<ISO time>"}`
  schedules it for that hour instead of now.

## Report to ion (always include)
- From data/last_upload.json: title, long + Short links, publish time.
- Thumbnail: say whether variant A was uploaded (`thumbnail_uploaded` == "ok"); if not, quote the reason simply.
- A/B test: YouTube's "Test & compare" (up to 3 thumbnails) cannot be started through the API. Give ion the 3
  variant links from `thumbnail_variants_for_ab_test` and remind him: YouTube Studio -> the video -> Thumbnail ->
  "Test & compare" -> upload B and C next to A. Never skip the thumbnails.
- If a published video has no thumbnail, create `thumbnails/requests/<videoId>.json` with
  {"package": "<packages/done/...json>", "texts": [3 hooks]} and push: the workflow makes and uploads them.
