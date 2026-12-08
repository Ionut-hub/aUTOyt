"""Narration: warm female English voice. Free Microsoft neural voice by default, ElevenLabs if a key is set."""
import asyncio
import base64
import logging
import os
import subprocess
import time

import requests

from . import config

log = logging.getLogger(__name__)


def duration(path: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def speak(text: str, out_mp3: str) -> list[dict]:
    """Writes out_mp3, returns word timings [{word, start, end}] in seconds."""
    for attempt in range(5):
        try:
            if config.ELEVENLABS_API_KEY and config.ELEVENLABS_VOICE_ID:
                return _eleven(text, out_mp3)
            return asyncio.run(_edge(text, out_mp3))
        except Exception as e:  # network hiccups
            log.warning("TTS attempt %d failed: %s", attempt + 1, e)
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("TTS failed")


async def _edge(text: str, out_mp3: str) -> list[dict]:
    import edge_tts
    com = edge_tts.Communicate(text, config.VOICE, rate=config.VOICE_RATE, pitch=config.VOICE_PITCH,
                               boundary="WordBoundary", proxy=os.environ.get("HTTPS_PROXY"))
    words = []
    with open(out_mp3, "wb") as f:
        async for ch in com.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                s = ch["offset"] / 1e7
                words.append({"word": ch["text"], "start": s, "end": s + ch["duration"] / 1e7})
    if os.path.getsize(out_mp3) < 1000:
        raise RuntimeError("empty audio")
    return words


def _eleven(text: str, out_mp3: str) -> list[dict]:
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{config.ELEVENLABS_VOICE_ID}/with-timestamps",
        headers={"xi-api-key": config.ELEVENLABS_API_KEY},
        json={"text": text, "model_id": "eleven_multilingual_v2",
              "voice_settings": {"stability": 0.55, "similarity_boost": 0.8, "style": 0.25}},
        timeout=300)
    r.raise_for_status()
    data = r.json()
    with open(out_mp3, "wb") as f:
        f.write(base64.b64decode(data["audio_base64"]))
    al = data.get("alignment") or {}
    words, cur, start, end = [], "", None, 0.0
    for c, s, e in zip(al.get("characters", []), al.get("character_start_times_seconds", []),
                       al.get("character_end_times_seconds", [])):
        if c.isspace():
            if cur:
                words.append({"word": cur, "start": start, "end": end})
            cur, start = "", None
        else:
            cur += c
            start = s if start is None else start
            end = e
    if cur:
        words.append({"word": cur, "start": start, "end": end})
    return words
