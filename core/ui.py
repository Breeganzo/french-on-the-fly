"""Shared UI helpers: CSS, header with circular avatar, cards, audio buttons."""
import base64
import io

import streamlit as st

from core.config import ROOT, APP_NAME, VOICES
from core import db, tts


def inject_css():
    css = (ROOT / "assets" / "style.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def _avatar_html(user: dict) -> str:
    if user.get("avatar"):
        b64 = base64.b64encode(user["avatar"]).decode()
        return f'<img class="fof-avatar" src="data:image/png;base64,{b64}" alt="avatar"/>'
    initial = (user.get("display_name") or user.get("username") or "?")[0].upper()
    return f'<div class="fof-avatar-initial">{initial}</div>'


def apply_theme(user: dict | None):
    """Inject the dark stylesheet when the user has dark mode on."""
    if user and user.get("theme") == "dark":
        css = (ROOT / "assets" / "dark.css").read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def badge_shelf(badges: list[dict]):
    tiles = "".join(
        f'<div class="fof-badge-tile{"" if b["earned"] else " locked"}">'
        f'<div class="bicon">{b["icon"]}</div><div class="bname">{b["name"]}</div>'
        f'<div class="bdesc">{b["desc"]}</div></div>'
        for b in badges
    )
    st.markdown(f"<div>{tiles}</div>", unsafe_allow_html=True)


def header(user: dict | None = None):
    userbox = ""
    if user:
        lvl = user.get("level", "A0")
        userbox = (
            f'<div class="userbox"><span class="fof-badge">{lvl}</span>'
            f'<span>{user.get("display_name") or user["username"]}</span>'
            f"{_avatar_html(user)}</div>"
        )
    st.markdown(
        f"""<div class="fof-header">
              <div class="brand"><span class="flag">🇫🇷</span> {APP_NAME}</div>
              {userbox}
            </div>""",
        unsafe_allow_html=True,
    )


def back_home():
    """Consistent way home from every page — pairs with the sidebar drawer."""
    st.page_link("views/dashboard.py", label="Back to Dashboard", icon="🏠")


def card(title: str, body: str, accent: str = "blue", sub: str = ""):
    sub_html = f'<div class="sub">{sub}</div>' if sub else ""
    st.markdown(
        f'<div class="fof-card accent-{accent}"><h4>{title}</h4>{body}{sub_html}</div>',
        unsafe_allow_html=True,
    )


def stat(col, num, label):
    col.markdown(
        f'<div class="fof-stat"><div class="num">{num}</div><div class="lbl">{label}</div></div>',
        unsafe_allow_html=True,
    )


def play_audio(text: str, voice: str, key: str, slow: bool = False, label: str | None = None):
    """Button that synthesizes (cached) and plays audio."""
    lbl = label or ("🐢 Slow" if slow else "🔊 Listen")
    if st.button(lbl, key=key):
        with st.spinner("..."):
            audio = tts.speak_slow(text, voice) if slow else tts.speak(text, voice)
        if audio:
            st.session_state[f"{key}_audio"] = audio
        else:
            st.warning("Voice service unreachable — check your internet connection.")
    if st.session_state.get(f"{key}_audio"):
        st.audio(st.session_state[f"{key}_audio"], format="audio/mp3")


def auto_audio(text: str, voice: str):
    """Render audio player immediately (used for chat replies)."""
    audio = tts.speak(text, voice)
    if audio:
        st.audio(audio, format="audio/mp3")


def process_avatar(uploaded_file) -> bytes | None:
    """Center-crop to square, resize small, return PNG bytes."""
    try:
        from PIL import Image
        img = Image.open(uploaded_file).convert("RGB")
        w, h = img.size
        s = min(w, h)
        img = img.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2))
        img = img.resize((128, 128))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def voice_picker(user: dict, key: str = "voice_pick") -> str:
    names = list(VOICES)
    default = user.get("voice_pref") or names[0]
    idx = names.index(default) if default in names else 0
    return st.selectbox(
        "Voice", names, index=idx, key=key,
        format_func=lambda n: f"{VOICES[n]['emoji']} {n} ({VOICES[n]['gender']})",
    )


def require_groq_banner():
    from core.config import get_groq_key
    if not get_groq_key():
        st.warning(
            "🔑 **AI features need a free Groq API key.** Add it in ⚙️ Settings "
            "(get one free at console.groq.com — takes 1 minute). "
            "Voices and lessons work without it.",
            icon="🔑",
        )
        return False
    return True
