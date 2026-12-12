"""ASS subtitles from the sentence timeline + LIKE/SUBSCRIBE card."""
import os
import re

from PIL import Image, ImageDraw, ImageFont

FONTS = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts")


def _ts(v):
    v = max(0.0, v)
    return f"{int(v // 3600)}:{int(v % 3600 // 60):02d}:{v % 60:05.2f}"


WEAK = {"a", "an", "the", "of", "to", "in", "on", "at", "by", "for", "and", "or", "but", "is", "was", "were", "are",
        "her", "his", "their", "its", "my", "your", "our", "with", "from", "into", "that", "this", "as", "be", "had",
        "has", "have", "not", "no", "than", "then", "so", "if", "who", "which", "would", "could", "will", "can"}


def _chunks(text, max_words):
    """Split a sentence into caption lines; never end a line on a weak word ("the", "of", "is"...)."""
    words = text.split()
    out, cur = [], []
    weak = lambda w: re.sub(r"[^a-z']", "", w.lower()) in WEAK
    for i, w in enumerate(words):
        cur.append(w)
        brk = len(cur) >= max_words or (len(cur) >= max(3, max_words - 3) and re.search(r"[,;:]$", w))
        # a line may grow by up to 2 words rather than end on a weak word
        if brk and i < len(words) - 1 and weak(w) and len(cur) < max_words + 2:
            continue
        if brk and i < len(words) - 1:
            out.append(cur)
            cur = []
    if cur:
        if out and len(cur) <= 2 and len(out[-1]) + len(cur) <= max_words + 2:
            out[-1] += cur
        else:
            out.append(cur)
    return [" ".join(c) for c in out]


def _esc(t):
    return t.replace("{", "(").replace("}", ")").replace("\\", "/")


def make_ass(timeline, out, W, H, short=False, hook=None, hook_dur=2.8):
    """Long: calm 2-line max captions at the bottom. Short: big centred word-by-word captions (the spoken word lights
    up in gold) + a hook title at the top for the first seconds."""
    if short:
        style = (f"Style: S,Inter Display Black,{int(H * 0.043)},&H00FFFFFF,&H0000D7FF,&H00000000,&H64000000,"
                 f"0,0,0,0,100,100,0,0,1,{int(H * 0.0048)},2,5,70,70,0,1\n"
                 f"Style: H,Inter Display Black,{int(H * 0.05)},&H00FFFFFF,&H00FFFFFF,&H00000000,&HB0000000,"
                 f"0,0,0,0,100,100,0,0,3,{int(H * 0.012)},0,8,80,80,{int(H * 0.13)},1")
        max_words = 3
    else:
        style = (f"Style: S,Inter Display,{int(H * 0.045)},&H00F2F2F2,&H000000FF,&H00101010,&H80000000,"
                 f"-1,0,0,0,100,100,0.5,0,1,{H * 0.0028:.1f},1.5,2,200,200,{int(H * 0.06)},1")
        max_words = 9
    ev = []
    if short and hook:
        ev.append(f"Dialogue: 1,{_ts(0)},{_ts(hook_dur)},H,,0,0,0,,{{\\fad(0,250)\\fscx60\\fscy60"
                  f"\\t(0,160,\\fscx108\\fscy108)\\t(160,260,\\fscx100\\fscy100)}}{_esc(hook.upper())}")
    for s in timeline["sentences"]:
        parts = _chunks(s["text"], max_words)
        total_chars = sum(len(p) + 1 for p in parts) or 1
        t = s["start"]
        dur = s["end"] - s["start"]
        for p in parts:
            d = dur * (len(p) + 1) / total_chars
            if not short:
                ev.append(f"Dialogue: 0,{_ts(t)},{_ts(t + d - 0.02)},S,,0,0,0,,{_esc(p)}")
                t += d
                continue
            words = p.upper().split()
            wl = [len(w) + 1 for w in words]
            tw = t
            pos = f"\\pos({W // 2},{int(H * 0.765)})"  # below the subjects (feet at ~0.62-0.66), above the YouTube UI
            for k, w in enumerate(words):
                wd = d * wl[k] / sum(wl)
                txt = " ".join((f"{{\\c&H0000D7FF&}}{_esc(x)}{{\\c&H00FFFFFF&}}" if j == k else _esc(x))
                               for j, x in enumerate(words))
                pop = "\\fscx82\\fscy82\\t(0,90,\\fscx100\\fscy100)" if k == 0 else ""
                ev.append(f"Dialogue: 0,{_ts(tw)},{_ts(tw + wd - 0.01)},S,,0,0,0,,{{{pos}{pop}}}{txt}")
                tw += wd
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
