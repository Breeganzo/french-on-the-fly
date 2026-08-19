"""Central configuration for French on the Fly."""
import os
import tempfile
from pathlib import Path

APP_NAME = "French on the Fly"
APP_TAGLINE = "Your daily French partner — parle avec moi !"

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("FOF_DATA_DIR", ROOT / "data"))
TTS_CACHE_DIR = DATA_DIR / "tts_cache"
AVATAR_DIR = DATA_DIR / "avatars"
DB_PATH = DATA_DIR / "frenchonthefly.db"
CONTENT_DIR = ROOT / "content"

def _prepare_dirs():
    """Create data dirs; if the preferred location isn't writable (some hosts
    mount the app folder read-only), fall back to the system temp dir."""
    global DATA_DIR, TTS_CACHE_DIR, AVATAR_DIR, DB_PATH
    for candidate in (DATA_DIR, Path(tempfile.gettempdir()) / "fof_data"):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write_probe"
            probe.write_text("ok")
            probe.unlink()
            DATA_DIR = candidate
            break
        except OSError:
            continue
    TTS_CACHE_DIR = DATA_DIR / "tts_cache"
    AVATAR_DIR = DATA_DIR / "avatars"
    DB_PATH = DATA_DIR / "frenchonthefly.db"
    for d in (TTS_CACHE_DIR, AVATAR_DIR):
        d.mkdir(parents=True, exist_ok=True)


_prepare_dirs()

# ---- Groq models ----
CHAT_MODEL = "openai/gpt-oss-120b"          # conversation, coaching
UTILITY_MODEL = "openai/gpt-oss-20b"        # summaries, hints, cheap tasks
WHISPER_MODEL = "whisper-large-v3-turbo"    # speech-to-text

# ---- Voices (edge-tts, free Microsoft neural voices) ----
VOICES = {
    "Henri":    {"id": "fr-FR-HenriNeural",    "gender": "male",   "emoji": "👨🏻"},
    "Rémy":     {"id": "fr-FR-RemyMultilingualNeural", "gender": "male", "emoji": "🧔🏻"},
    "Denise":   {"id": "fr-FR-DeniseNeural",   "gender": "female", "emoji": "👩🏻"},
    "Vivienne": {"id": "fr-FR-VivienneMultilingualNeural", "gender": "female", "emoji": "👩🏼"},
}
DEFAULT_VOICE = "Henri"

CEFR_LEVELS = ["A0", "A1", "A2", "B1", "B2", "C1"]

# Daily mission time blocks (minutes) for the 3-4 h/day plan
DAILY_BLOCKS = [
    ("📖 Learn", "Today's lesson", 45),
    ("🃏 Drills", "SRS reviews + drills", 45),
    ("💬 Talk", "Conversation practice", 75),
    ("🎙️ Pronounce", "Pronunciation studio", 30),
    ("🗣️ Street French", "Everyday spoken French", 15),
]


def get_groq_key() -> str | None:
    """Resolve Groq API key: user's own key (session) > env / secrets."""
    try:
        import streamlit as st
        user_key = st.session_state.get("user_groq_key")
        if user_key:
            return user_key
        try:
            if "GROQ_API_KEY" in st.secrets:
                return st.secrets["GROQ_API_KEY"]
        except Exception:
            pass
    except Exception:
        pass
    return os.environ.get("GROQ_API_KEY")
