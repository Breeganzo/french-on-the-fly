"""Central configuration for French on the Fly."""
import os
import tempfile
from functools import lru_cache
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


# ---- pricing (one-time lifetime unlock) ----
PRICE_ORIGINAL = 1999      # struck-through "real" price, INR
PRICE_NOW = 499            # launch offer, INR
CURRENCY = "INR"

# ---- payment destination (UPI) ----
UPI_VPA = "9108615757@ptaxis"
UPI_PAYEE_NAME = "Anthony Breeganzo T"
UPI_NOTE = "French on the Fly lifetime"


def secret(name: str, default: str = "") -> str:
    """Read a setting from the environment first, then Streamlit secrets.

    Env wins so a local `.env` can override whatever Cloud has configured.
    Reading `st.secrets` throws when no secrets file exists, hence the guard.
    """
    val = os.environ.get(name)
    if not val:
        try:
            import streamlit as st
            val = st.secrets.get(name)
        except Exception:
            pass
    return (val or default).strip()


@lru_cache(maxsize=1)
def turso_creds() -> tuple[str, str]:
    """(database_url, auth_token) for Turso, or ("", "") to use local SQLite.

    Streamlit Community Cloud has an ephemeral filesystem: the container is
    rebuilt on every redeploy/sleep and any local SQLite file is destroyed with
    it, taking every account, streak and payment along. Turso keeps the data
    off-box so a restart is harmless.

    Cached because this is consulted on every single query.
    """
    url = secret("TURSO_DATABASE_URL")
    token = secret("TURSO_AUTH_TOKEN")
    if url.startswith("https://"):          # accept either scheme from the CLI
        url = "libsql://" + url[len("https://"):]
    if not (url and token):
        print(f"[fof] Turso NOT configured — url={'found' if url else 'MISSING'}, "
              f"token={'found' if token else 'MISSING'}", flush=True)
    return (url, token) if url and token else ("", "")


def get_admin_email() -> str:
    """The account that sees the Admin panel (payments, unlock codes, users)."""
    mail = secret("FOF_ADMIN")
    return (mail or "anthonybreeganzo02@gmail.com").strip().lower()


def is_admin(user: dict | None) -> bool:
    return bool(user and (user.get("email") or "").strip().lower() == get_admin_email())


# ---- app distribution ----
# Public URL learners share and install from.
APP_URL = "https://french-on-the-fly.streamlit.app/"


def apk_url() -> str:
    """Direct download for the Android APK, or "" when none is published yet.

    Set FOF_APK_URL (env or Streamlit secrets) to a GitHub Releases asset link.
    Kept out of the code so publishing a new build needs no redeploy.
    """
    url = os.environ.get("FOF_APK_URL")
    if not url:
        try:
            import streamlit as st
            url = st.secrets.get("FOF_APK_URL")
        except Exception:
            pass
    return (url or "").strip()


def upi_uri(amount: int | None = None) -> str:
    """UPI deep link with the amount pre-filled — fewer wrong-amount payments."""
    from urllib.parse import quote
    amt = PRICE_NOW if amount is None else amount
    return (f"upi://pay?pa={quote(UPI_VPA)}&pn={quote(UPI_PAYEE_NAME)}"
            f"&am={amt}&cu={CURRENCY}&tn={quote(UPI_NOTE)}")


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
