"""Settings — profile, avatar, voice, Groq key, account."""
import streamlit as st

from core import db, tts, ui
from core.config import VOICES, get_groq_key

user = st.session_state["user"]

ui.back_home()
st.title("⚙️ Settings")

tab_profile, tab_voice, tab_ai, tab_account = st.tabs(
    ["👤 Profile", "🔊 Voice", "🤖 AI key", "🔐 Account"]
)

# ---------------- profile ----------------
with tab_profile:
    st.subheader("Your profile")
    col1, col2 = st.columns([1, 2])
    with col1:
        st.markdown("**Profile photo**")
        st.markdown(ui._avatar_html(user), unsafe_allow_html=True)
    with col2:
        new_name = st.text_input("Display name", value=user["display_name"])
        photo = st.file_uploader("Upload a new photo (optional — cropped to a circle)",
                                 type=["png", "jpg", "jpeg", "webp"])
        remove = st.checkbox("Remove current photo")
        dark = st.toggle("🌙 Dark mode", value=user.get("theme") == "dark",
                         help="Deep navy theme — easier on the eyes at night.")
        if dark != (user.get("theme") == "dark"):
            db.update_user(user["id"], theme="dark" if dark else "light")
            st.session_state["user"] = db.get_user(user["id"])
            st.rerun()
        if st.button("💾 Save profile", type="primary"):
            updates = {"display_name": new_name.strip() or user["username"]}
            if photo is not None:
                avatar = ui.process_avatar(photo)
                if avatar:
                    updates["avatar"] = avatar
                else:
                    st.error("Couldn't read that image — try another file.")
            elif remove:
                updates["avatar"] = None
            db.update_user(user["id"], **updates)
            st.session_state["user"] = db.get_user(user["id"])
            st.success("Profile saved !")
            st.rerun()

# ---------------- voice ----------------
with tab_voice:
    st.subheader("Your French partner's voice")
    voice = ui.voice_picker(user, key="set_voice")
    sample = "Bonjour ! C'est moi qui vais t'accompagner en français. On y va ?"
    if st.button("▶️ Preview voice"):
        audio = tts.speak(sample, voice)
        if audio:
            st.audio(audio, format="audio/mp3")
    if st.button("💾 Set as my voice", type="primary"):
        db.update_user(user["id"], voice_pref=voice)
        st.session_state["user"] = db.get_user(user["id"])
        st.success(f"{VOICES[voice]['emoji']} {voice} will be your voice partout dans l'app !")

    st.caption("Henri & Denise: classic France-French neural voices. "
               "Rémy & Vivienne: newer multilingual voices, slightly different timbre. All free.")

# ---------------- AI key ----------------
with tab_ai:
    st.subheader("Groq API key (free)")
    has_shared = bool(get_groq_key()) and not st.session_state.get("user_groq_key")
    if has_shared:
        st.success("✅ This app has a shared AI key configured — everything works out of the box.")
        st.caption("Heavy user? Add your own free key below so you never hit the shared daily limit.")
    st.markdown(
        "1. Go to **[console.groq.com/keys](https://console.groq.com/keys)** (free account)\n"
        "2. Create an API key and paste it here — it stays in your session only."
    )
    k = st.text_input("Your Groq API key", type="password",
                      value=st.session_state.get("user_groq_key", ""))
    c1, c2 = st.columns(2)
    if c1.button("Use this key", type="primary") and k:
        st.session_state["user_groq_key"] = k.strip()
        st.success("Key set for this session !")
    if c2.button("Clear my key"):
        st.session_state.pop("user_groq_key", None)
        st.info("Cleared — using the shared key if available.")

# ---------------- account ----------------
with tab_account:
    st.subheader("Account")
    st.markdown(f"Username: **{user['username']}** · Member since {user['created_at'][:10]}")

    with st.expander("📧 Email (for login & recovery)"):
        cur_email = user.get("email") or ""
        new_email = st.text_input("Email address", value=cur_email, key="acc_email")
        if st.button("Save email") and new_email != cur_email:
            ok, msg = db.update_email(user["id"], new_email)
            (st.success if ok else st.error)(msg)
            if ok:
                st.session_state["user"] = db.get_user(user["id"])

    with st.expander("🔒 Change password"):
        cp = st.text_input("Current password", type="password", key="acc_cur")
        npw = st.text_input("New password (6+ chars)", type="password", key="acc_new")
        if st.button("Change password", type="primary") and cp and npw:
            ok, out = db.change_password(user["id"], cp, npw)
            if ok:
                st.success("Password changed ! Here is your NEW recovery code — save it "
                           "(the old one is now invalid):")
                st.code(out)
            else:
                st.error(out)

    with st.expander("🔑 Recovery code"):
        st.caption("The recovery code is the only way to reset a forgotten password. "
                   "Generate a fresh one any time — the old one stops working.")
        if st.button("Generate new recovery code"):
            code = db.regenerate_recovery_code(user["id"])
            st.code(code)
            st.warning("Save it now — it won't be shown again.")

    with st.expander("🗑️ Delete account"):
        st.caption(f"Your account and all progress will be kept for {db.DELETE_RETENTION_DAYS} days — "
                   "log back in during that window to restore everything. After that, it's gone forever.")
        dp = st.text_input("Confirm with your password", type="password", key="del_pw")
        if st.button("Delete my account", type="secondary") and dp:
            ok, msg = db.soft_delete_user(user["id"], dp)
            if ok:
                st.query_params.clear()
                st.session_state.clear()
                st.toast(msg)
                st.rerun()
            else:
                st.error(msg)

    st.divider()
    if st.button("🚪 Log out", type="primary"):
        st.query_params.clear()
        st.session_state.clear()
        st.rerun()
    st.caption("Your data lives in the app's server-side database (never on GitHub): hashed password, "
               "profile, flashcards, streaks and pronunciation history. Export yours any time from the "
               "Progress page.")
