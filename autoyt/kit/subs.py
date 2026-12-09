"""ASS subtitles from the sentence timeline + LIKE/SUBSCRIBE card."""
import os
import re

from PIL import Image, ImageDraw, ImageFont

FONTS = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts")


def _ts(v):
    v = max(0.0, v)
    return f"{int(v // 3600)}:{int(v % 3600 // 60):02d}:{v % 60:05.2f}"


def _chunks(text, max_words):
    words = text.split()
    out, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or (len(cur) >= max(3, max_words - 3) and re.search(r"[,;:]$", w)):
            out.append(cur)
            cur = []
    if cur:
        if out and len(cur) <= 2:
            out[-1] += cur
        else:
            out.append(cur)
    return [" ".join(c) for c in out]


def make_ass(timeline, out, W, H, short=False):
    if short:
        style = (f"Style: S,Inter Display Black,{int(H * 0.042)},&H00FFFFFF,&H0000D7FF,&H00000000,&H64000000,"
                 f"0,0,0,0,100,100,0,0,1,{int(H * 0.0045)},2,5,60,60,0,1")
        max_words = 4
    else:
        style = (f"Style: S,Inter Display,{int(H * 0.046)},&H00F2F2F2,&H000000FF,&H00101010,&H80000000,"
                 f"-1,0,0,0,100,100,0.5,0,1,{H * 0.0028:.1f},1.5,2,160,160,{int(H * 0.065)},1")
        max_words = 8
    ev = []
    for s in timeline["sentences"]:
        parts = _chunks(s["text"], max_words)
        total_chars = sum(len(p) for p in parts) or 1
        t = s["start"]
        dur = s["end"] - s["start"]
        for p in parts:
            d = dur * len(p) / total_chars
            text = p.upper() if short else p
            if short:
                pos = f"{{\\pos({W // 2},{int(H * 0.72)})\\fscx80\\fscy80\\t(0,90,\\fscx100\\fscy100)}}"
                text = pos + text
            ev.append(f"Dialogue: 0,{_ts(t)},{_ts(t + d - 0.02)},S,,0,0,0,,{text}")
            t += d
    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{style}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    open(out, "w", encoding="utf-8").write(hdr + "\n".join(ev) + "\n")
    return out


def like_subscribe_card(out, scale=1.0):
    """Transparent PNG: thumbs-up LIKE pill + red SUBSCRIBE button + bell."""
    s = scale
    W, H = int(860 * s), int(150 * s)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(os.path.join(FONTS, "InterDisplay-Black.otf"), int(54 * s))
    # LIKE pill
    d.rounded_rectangle([int(10 * s), int(20 * s), int(320 * s), int(130 * s)], radius=int(55 * s), fill=(245, 245, 245, 245))
    # thumb icon
    x0, y0 = int(48 * s), int(48 * s)
    d.rectangle([x0, y0 + int(18 * s), x0 + int(16 * s), y0 + int(58 * s)], fill=(20, 20, 20, 255))
    d.rounded_rectangle([x0 + int(22 * s), y0 + int(16 * s), x0 + int(70 * s), y0 + int(58 * s)], radius=int(8 * s), fill=(20, 20, 20, 255))
    d.polygon([(x0 + int(22 * s), y0 + int(20 * s)), (x0 + int(38 * s), y0 - int(6 * s)), (x0 + int(48 * s), y0), (x0 + int(44 * s), y0 + int(20 * s))], fill=(20, 20, 20, 255))
    d.text((int(140 * s), int(75 * s)), "LIKE", font=f, fill=(20, 20, 20, 255), anchor="lm")
    # SUBSCRIBE
    d.rounded_rectangle([int(350 * s), int(20 * s), int(850 * s), int(130 * s)], radius=int(20 * s), fill=(230, 33, 23, 250))
    d.text((int(600 * s), int(75 * s)), "SUBSCRIBE", font=f, fill=(255, 255, 255, 255), anchor="mm")
    im.save(out)
    return out
