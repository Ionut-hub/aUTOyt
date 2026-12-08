# aUTOyt

Fully automated faceless documentary channel: topic from channel analytics / trends → Claude script →
warm female English narration → Pexels footage → ffmpeg montage with music + SFX → 15–20 min video + Short →
scheduled YouTube upload at 05:00 and 17:00 Europe/Rome via GitHub Actions.

Setup guide (Romanian): [GHID.md](GHID.md)

Local test render without uploading (needs ffmpeg + keys in env):

    pip install -r requirements.txt
    python -m autoyt.main --slot evening --no-upload

Code: `autoyt/writer.py` (Claude), `tts.py` (voice), `visuals.py` (Pexels), `sound.py` (music/SFX),
`render.py` (ffmpeg), `youtube.py` (analytics, trends, upload), `main.py` (orchestration).
