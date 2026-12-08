"""ffmpeg montage: shots -> sections -> final video with narration, music and sound effects."""
import logging
import os
import random
import subprocess

from . import config, sound
from .tts import duration

log = logging.getLogger(__name__)
GRADE = "eq=contrast=1.06:saturation=0.92:brightness=-0.01,vignette=PI/5"


def run(cmd):
    log.debug(" ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {' '.join(cmd)[:300]}\n{p.stderr[-2000:]}")


def _still(src, frames, w, h, out, fade_in=False, fade_out=False):
    """Slow Ken Burns pan across a still image."""
    secs = frames / config.FPS
    over = 1.22
    W2, H2 = int(w * over) // 2 * 2, int(h * over) // 2 * 2
    d = max(secs, 0.1)
    p = f"(t/{d:.3f})"
    moves = [(f"(iw-{w})*{p}", f"(ih-{h})/2"), (f"(iw-{w})*(1-{p})", f"(ih-{h})/2"),
             (f"(iw-{w})/2", f"(ih-{h})*{p}"), (f"(iw-{w})*{p}", f"(ih-{h})*(1-{p})"),
             (f"(iw-{w})*(1-{p})", f"(ih-{h})*{p}")]
    x, y = random.choice(moves)
    vf = [f"scale={W2}:{H2}:force_original_aspect_ratio=increase:flags=lanczos", f"crop={W2}:{H2}",
          f"crop={w}:{h}:x='{x}':y='{y}'", "setsar=1", GRADE, "format=yuv420p"]
    if fade_in:
        vf.append("fade=t=in:st=0:d=0.6")
    if fade_out:
        vf.append(f"fade=t=out:st={max(0, secs - 0.6):.3f}:d=0.6")
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(config.FPS), "-i", src,
         "-vf", ",".join(vf), "-frames:v", str(frames), "-c:v", "libx264", "-preset", config.X264_PRESET,
         "-crf", str(config.X264_CRF), "-tune", "stillimage", "-pix_fmt", "yuv420p", "-r", str(config.FPS), out])


def _shot(src, src_dur, frames, w, h, out, fade_in=False, fade_out=False, crf=None, preset=None, kind="video",
          spec=None, bg=None):
    if kind == "graphic":
        from . import graphics
        return graphics.render(spec, frames, w, h, out, bg)
    if kind == "image":
        return _still(src, frames, w, h, out, fade_in, fade_out)
    secs = frames / config.FPS
    start = 0.0
    if src_dur > secs + 1.0:
        start = random.uniform(0.3, src_dur - secs - 0.5)
    vf = [f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos", f"crop={w}:{h}",
          f"fps={config.FPS}", "setsar=1", GRADE]
    if fade_in:
        vf.append("fade=t=in:st=0:d=0.6")
    if fade_out:
        vf.append(f"fade=t=out:st={max(0, secs - 0.6):.3f}:d=0.6")
    loop = ["-stream_loop", "-1"] if src_dur < secs + 0.2 else []
    run(["ffmpeg", "-y", "-v", "error", *loop, "-ss", f"{start:.2f}", "-i", src, "-an", "-vf", ",".join(vf),
         "-frames:v", str(frames), "-c:v", "libx264", "-preset", preset or config.X264_PRESET,
         "-crf", str(crf or config.X264_CRF), "-pix_fmt", "yuv420p", "-r", str(config.FPS), out])


def build_track(segments, w, h, work, tag, shot_len):
    """segments: [{clips:[{path,duration}], seconds}] -> concatenated silent video (stream copy)."""
    os.makedirs(work, exist_ok=True)
    listfile = os.path.join(work, f"{tag}_list.txt")
    total_frames_done, t_cursor, idx = 0, 0.0, 0
    with open(listfile, "w") as lf:
        for si, seg in enumerate(segments):
            t_cursor += seg["seconds"]
            target_end = round(t_cursor * config.FPS)
            clips = seg["clips"] or next((x["clips"] for x in segments[si::-1] + segments if x["clips"]), None)
            if not clips:
                raise RuntimeError("no visuals at all")
            ci = 0
            first = True
            used_graphics = set()
            while total_frames_done < target_end:
                remaining = target_end - total_frames_done
                c = clips[ci % len(clips)]
                ci += 1
                if c.get("kind") == "graphic":
                    if id(c) in used_graphics or remaining < 5 * config.FPS:
                        if all(x.get("kind") == "graphic" for x in clips):
                            c = {"path": None, "duration": 0.0, "kind": "graphic", "spec": {"type": "date", "value": "", "title": ""}}
                        else:
                            continue
                    used_graphics.add(id(c))
                want = random.uniform(shot_len * 0.75, shot_len * 1.3)
                if c.get("kind") == "graphic":
                    want = 7.0 if c["spec"].get("type") in ("map", "timeline") else 5.5
                elif c.get("kind") != "image":
                    want = min(want, max(2.0, c["duration"] - 0.6))
                frames = int(want * config.FPS)
                if remaining - frames < int(2.0 * config.FPS):  # don't leave a tiny last shot
                    frames = remaining
                out = os.path.join(work, f"{tag}_{idx:04d}.mp4")
                _shot(c["path"], c["duration"], frames, w, h, out,
                      fade_in=first and si == 0, fade_out=(frames == remaining and si == len(segments) - 1),
                      kind=c.get("kind", "video"), spec=c.get("spec"), bg=c.get("bg"))
                lf.write(f"file '{os.path.abspath(out)}'\n")
                total_frames_done += frames
                idx += 1
                first = False
    out = os.path.join(work, f"{tag}_video.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listfile, "-c", "copy", out])
    for i in range(idx):
        os.remove(os.path.join(work, f"{tag}_{i:04d}.mp4"))
    return out


def join_narration(parts: list[str], gap: float, out_wav: str) -> list[float]:
    """Concatenate section mp3s with silent gaps. Returns each section's length incl. gap."""
    inputs, filt, lens = [], [], []
    for i, p in enumerate(parts):
        inputs += ["-i", p]
        filt.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={gap}[a{i}]")
        lens.append(duration(p) + gap)
    filt.append("".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]")
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filt), "-map", "[out]", out_wav])
    return lens


def mix_audio(narration, music, sfx_events, total, out_m4a, music_db, lead_in=0.0):
    """narration starts at lead_in; music looped under it with ducking; sfx_events=[(path, t, gain_db)]."""
    inputs = ["-i", narration, "-stream_loop", "-1", "-i", music]
    filt = [f"[0:a]aresample=44100,aformat=channel_layouts=stereo,adelay={int(lead_in*1000)}:all=1,"
            f"apad=whole_dur={total:.3f},asplit=2[voice][key]",
            f"[1:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{total:.3f},volume={music_db}dB,"
            f"afade=t=in:d=2,afade=t=out:st={max(0,total-4):.3f}:d=4[mus]",
            "[mus][key]sidechaincompress=threshold=0.03:ratio=4:attack=30:release=600[ducked]"]
    labels = ["[voice]", "[ducked]"]
    for k, (path, t, gain) in enumerate(sfx_events):
        inputs += ["-i", path]
        filt.append(f"[{k+2}:a]aresample=44100,aformat=channel_layouts=stereo,volume={gain}dB,"
                    f"adelay={int(t*1000)}:all=1[s{k}]")
        labels.append(f"[s{k}]")
    filt.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,"
                f"atrim=0:{total:.3f},loudnorm=I=-14:TP=-1.5:LRA=11[out]")
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filt), "-map", "[out]",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out_m4a])


def mux(video, audio, out, subtitles=None, total=None):
    if subtitles:
        style_dir = os.path.dirname(config.FONT_FILE) if config.FONT_FILE else None
        sub = f"ass={subtitles}" + (f":fontsdir={style_dir}" if style_dir else "")
        run(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", audio, "-vf", sub, "-map", "0:v", "-map", "1:a",
             "-c:v", "libx264", "-preset", config.X264_PRESET, "-crf", "18", "-pix_fmt", "yuv420p",
             "-c:a", "copy", "-shortest", "-movflags", "+faststart", out])
    else:
        run(["ffmpeg", "-y", "-v", "error", "-i", video, "-i", audio, "-map", "0:v", "-map", "1:a",
             "-c", "copy", "-shortest", "-movflags", "+faststart", out])
    return out


def captions_ass(words, out_ass, offset=0.0, per_line=3):
    """Big, centered, word-by-word captions for the Short (karaoke highlight)."""
    font = "Montserrat ExtraBold" if config.FONT_FILE else "DejaVu Sans"
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {config.SHORT_W}
PlayResY: {config.SHORT_H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},92,&H0000E1FF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,1,0,1,7,3,2,60,60,560,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def ts(s):
        s = max(0, s)
        return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"

    lines = []
    for i in range(0, len(words), per_line):
        grp = words[i:i + per_line]
        start = grp[0]["start"] + offset
        end = (words[i + per_line]["start"] if i + per_line < len(words) else grp[-1]["end"] + 0.4) + offset
        parts = []
        for j, w in enumerate(grp):
            nxt = grp[j + 1]["start"] if j + 1 < len(grp) else w["end"]
            k = max(1, int((nxt - w["start"]) * 100))
            parts.append(f"{{\\kf{k}}}{w['word'].upper().replace('{', '').replace('}', '')}")
        lines.append(f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{{\\fad(60,0)}}" + " ".join(parts))
    with open(out_ass, "w", encoding="utf-8") as f:
        f.write(head + "\n".join(lines) + "\n")
    return out_ass


def thumbnail(src_image_or_video, out_jpg, is_video=False):
    if src_image_or_video.endswith(".img"):
        is_video = False
    if is_video:
        tmp = out_jpg + ".png"
        run(["ffmpeg", "-y", "-v", "error", "-ss", "2", "-i", src_image_or_video, "-frames:v", "1", tmp])
        src_image_or_video = tmp
    run(["ffmpeg", "-y", "-v", "error", "-i", src_image_or_video, "-vf",
         "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,"
         "eq=contrast=1.15:saturation=1.15,unsharp=5:5:0.8,vignette=PI/4", "-q:v", "3", out_jpg])
    return out_jpg
