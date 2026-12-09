"""Kokoro ONNX narration (voice af_heart): one clip per sentence + timeline.json with sentence timings."""
import json
import os
import re
import sys
import urllib.request

import numpy as np
import soundfile as sf

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_DIR = os.environ.get("KOKORO_DIR", os.path.expanduser("~/.cache/kokoro"))
VOICE = os.environ.get("KOKORO_VOICE", "af_heart")
SR = 24000
_k = None


def _model():
    global _k
    if _k is None:
        from kokoro_onnx import Kokoro
        os.makedirs(MODEL_DIR, exist_ok=True)
        for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
            p = os.path.join(MODEL_DIR, f)
            if not os.path.exists(p):
                urllib.request.urlretrieve(MODEL_URL + f, p + ".part")
                os.rename(p + ".part", p)
        _k = Kokoro(os.path.join(MODEL_DIR, "kokoro-v1.0.onnx"), os.path.join(MODEL_DIR, "voices-v1.0.bin"))
    return _k


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def say(text, speed=0.94):
    samples, sr = _model().create(text, voice=VOICE, speed=speed, lang="en-us")
    assert sr == SR
    # trim silence at both ends
    a = np.abs(samples)
    idx = np.where(a > 0.01)[0]
    if len(idx):
        samples = samples[max(0, idx[0] - 240): idx[-1] + 1200]
    return samples.astype(np.float32)


def narrate(sections, out_wav, timeline_json, lead_in=1.2, gap=0.55, section_gap=1.4, speed=0.9, tail=4.0):
    """sections: list of narration strings. Returns timeline dict."""
    audio = [np.zeros(int(lead_in * SR), np.float32)]
    t = lead_in
    tl = {"sections": [], "sentences": []}
    for si, text in enumerate(sections):
        s0 = t
        for k, sent in enumerate(sentences(text)):
            clip = say(sent, speed)
            d = len(clip) / SR
            tl["sentences"].append({"section": si, "text": sent, "start": round(t, 3), "end": round(t + d, 3)})
            audio += [clip, np.zeros(int(gap * SR), np.float32)]
            t += d + gap
            print(f"  [{si}.{k}] {d:5.1f}s {sent[:60]}", flush=True)
        if si < len(sections) - 1:
            audio.append(np.zeros(int(section_gap * SR), np.float32))
            t += section_gap
        tl["sections"].append({"start": round(s0, 3), "end": round(t, 3)})
    audio.append(np.zeros(int(tail * SR), np.float32))
    t += tail
    tl["sections"][-1]["end"] = round(t, 3)
    tl["total"] = round(t, 3)
    sf.write(out_wav, np.concatenate(audio), SR)
    json.dump(tl, open(timeline_json, "w"), indent=1)
    return tl


if __name__ == "__main__":
    pkg = json.load(open(sys.argv[1]))
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    if len(sys.argv) > 3 and sys.argv[3] == "short":
        narrate([pkg["short"]["narration"]], f"{out}/short_voice.wav", f"{out}/short_timeline.json",
                lead_in=0.4, gap=0.25, speed=1.0, tail=1.5)
    else:
        narrate([s["narration"] for s in pkg["sections"]], f"{out}/voice.wav", f"{out}/timeline.json")
