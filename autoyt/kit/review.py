"""Review material for the Claude session that watches each video before it goes public.

review/<package name>/ gets: contact sheets of the long video and the Short (a frame every few seconds with
its time), audio loudness per 30 s, the subtitle text, the technical QA report and info.json (video ids,
status). The session writes verdict.json there ({"decision": "publish" | "hold", "notes": "..."}) and
pushes; the publish workflow then makes both videos public (or keeps them private on "hold").
"""
import datetime as dt
import json
import os
import shutil
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts", "InterDisplay-Bold.otf")


def _frames(path, every):
    cap = cv2.VideoCapture(path)
    dur = cap.get(cv2.CAP_PROP_FRAME_COUNT) / max(1, cap.get(cv2.CAP_PROP_FPS))
    t, out = 1.0, []
    while t < dur:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        if ok:
            out.append((t, Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB))))
        t += every
    cap.release()
    return out, dur


def _sheets(frames, cell, cols, rows, prefix):
    f = ImageFont.truetype(FONT, 22)
    paths = []
    per = cols * rows
    for k in range(0, len(frames), per):
        sheet = Image.new("RGB", (cols * cell[0], rows * cell[1]), (0, 0, 0))
        d = ImageDraw.Draw(sheet)
        for i, (t, im) in enumerate(frames[k:k + per]):
            x, y = (i % cols) * cell[0], (i // cols) * cell[1]
            sheet.paste(im.resize(cell, Image.LANCZOS), (x, y))
            d.rectangle([x, y, x + 92, y + 30], fill=(0, 0, 0))
            d.text((x + 6, y + 3), f"{int(t // 60)}:{int(t % 60):02d}", font=f, fill=(255, 220, 0))
        p = f"{prefix}_{k // per + 1:02d}.jpg"
        sheet.save(p, quality=82)
        paths.append(p)
    return paths


def _audio_levels(path, window=30.0):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    n = int(window * 8000)
    out = []
    for k in range(0, len(x), n):
        seg = x[k:k + n]
        if len(seg) < 800:
            break
        rms = float(np.sqrt(np.mean(seg ** 2)) + 1e-9)
        out.append({"from": f"{int(k / 8000 // 60)}:{int(k / 8000 % 60):02d}", "rms_db": round(20 * np.log10(rms), 1),
                    "peak": round(float(np.abs(seg).max()), 3)})
    return out


def save_review(pkg, work, long_mp4, short_mp4, long_id, short_id, thumbs, package_path):
    name = os.path.splitext(os.path.basename(package_path or "package.json"))[0]
    d = os.path.join("review", name)
    os.makedirs(d, exist_ok=True)
    lf, ldur = _frames(long_mp4, 15.0) if long_mp4 else ([], 0.0)
    sf, sdur = _frames(short_mp4, 2.0)
    long_sheets = _sheets(lf, (480, 270), 4, 4, os.path.join(d, "long_sheet")) if lf else []
    short_sheets = _sheets(sf, (270, 480), 6, 2, os.path.join(d, "short_sheet"))
    for f in ("long.ass", "short/short.ass"):
        src = os.path.join(work, f)
        if os.path.exists(src):
            lines = [l.split(",", 9)[-1].strip() for l in open(src, encoding="utf-8") if l.startswith("Dialogue:")]
            open(os.path.join(d, os.path.basename(f).replace(".ass", "_subtitles.txt")), "w").write("\n".join(lines))
    for src, dst in (("scenes/media_log.json", "media_log_long.json"), ("short/scenes/media_log.json", "media_log_short.json"),
                     ("thumb_scenes/media_log.json", "media_log_thumbs.json")):
        if os.path.exists(os.path.join(work, src)):
            shutil.copy(os.path.join(work, src), os.path.join(d, dst))
    qa = os.path.join(work, "qa_report.json")
    if os.path.exists(qa):
        shutil.copy(qa, os.path.join(d, "qa_report.json"))
    info = {
        "title": pkg["title"], "short_title": pkg["short"]["title"],
        "long": f"https://youtu.be/{long_id}" if long_id else pkg.get("long_link"),
        "short": f"https://youtube.com/shorts/{short_id}", "short_only": not long_id,
        "long_id": long_id, "short_id": short_id,
        "long_minutes": round(ldur / 60, 2), "short_seconds": round(sdur, 1),
        "thumbnails": thumbs, "long_sheets": long_sheets, "short_sheets": short_sheets,
        "audio_levels_long": _audio_levels(long_mp4) if long_mp4 else [], "audio_levels_short": _audio_levels(short_mp4, 10.0),
        "package": package_path, "status": "waiting_for_review",
        "uploaded_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    json.dump(info, open(os.path.join(d, "info.json"), "w"), indent=1)
    return d
