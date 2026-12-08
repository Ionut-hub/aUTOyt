"""All settings in one place. Secrets come from environment variables (GitHub Secrets)."""
import os

# --- Secrets / keys ---------------------------------------------------------
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "")
YT_CLIENT_ID = os.environ.get("YT_CLIENT_ID", "")
YT_CLIENT_SECRET = os.environ.get("YT_CLIENT_SECRET", "")
YT_REFRESH_TOKEN = os.environ.get("YT_REFRESH_TOKEN", "")
ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")  # optional, premium voice
ELEVENLABS_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "")

# --- Channel settings (from ion) -------------------------------------------
TIMEZONE = "Europe/Rome"
PUBLISH_HOURS = {"morning": 5, "evening": 17}
NICHE = "documentaries and true stories"
LONG_MIN_WORDS = 2400   # ~16 min at a calm documentary pace
LONG_MAX_WORDS = 2900   # ~19.5 min
CATEGORY_ID = "1"       # Film & Animation
LANGUAGE = "en"

# --- Voice -----------------------------------------------------------------
# Warm, soft female narrator (Microsoft neural voice, free).
VOICE = os.environ.get("TTS_VOICE", "en-US-AvaMultilingualNeural")
VOICE_RATE = os.environ.get("TTS_RATE", "-8%")    # a little slower = calmer, warmer
VOICE_PITCH = os.environ.get("TTS_PITCH", "-2Hz")

# --- Claude ----------------------------------------------------------------
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")

# --- Video -----------------------------------------------------------------
LONG_W, LONG_H = 1920, 1080
SHORT_W, SHORT_H = 1080, 1920
FPS = 30
CLIP_SECONDS = 6.0 if PEXELS_API_KEY else 8.0  # average shot length (stills hold a bit longer)
SHORT_CLIP_SECONDS = 3.5 if PEXELS_API_KEY else 4.0  # faster cuts in the Short
MUSIC_DB = -24            # background music level under the voice
X264_PRESET = os.environ.get("X264_PRESET", "veryfast")
X264_CRF = os.environ.get("X264_CRF", "20")

WORK_DIR = os.environ.get("WORK_DIR", "work")
ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
FONT_FILE = os.environ.get("FONT_FILE", "")  # optional custom font for Shorts captions
