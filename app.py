"""French on the Fly — entry point: auth gate + navigation."""
import streamlit as st

from core import db, ui
from core.config import APP_NAME, APP_TAGLINE

st.set_page_config(
    page_title=APP_NAME,
    page_icon="🇫🇷",
    layout="wide",
    initial_sidebar_state="collapsed",
)

db.hf_restore()   # restore DB from HF dataset backup if fresh container
db.init_db()
ui.inject_css()


# ---------------- auth gate ----------------

def _login_from_token():
    tok = st.query_params.get("t")
    if tok and "user_id" not in st.session_state:
        user = db.redeem_token(tok)
        if user:
            st.session_state.user_id = user["id"]


def login_screen():
    st.markdown(
        f"""<div class="fof-login-hero">
            <div style="font-size:3rem">🇫🇷</div>
            <div class="big">{APP_NAME}</div>
            <div class="tag">{APP_TAGLINE}</div>
            </div>""",
        unsafe_allow_html=True,
    )
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        tab_in, tab_up = st.tabs(["Se connecter · Log in", "S'inscrire · Sign up"])

        with tab_in:
            u = st.text_input("Username", key="li_user")
            p = st.text_input("Password", type="password", key="li_pass")
            remember = st.checkbox("Remember me on this device", value=True)
            if st.button("Log in", type="primary", use_container_width=True):
                user = db.verify_user(u, p)
                if user:
                    st.session_state.user_id = user["id"]
                    if remember:
                        st.query_params["t"] = db.issue_token(user["id"])
                    st.rerun()
                else:
                    st.error("Wrong username or password.")

        with tab_up:
            nu = st.text_input("Choose a username", key="su_user")
            nd = st.text_input("Display name (shown in the app)", key="su_name")
            np_ = st.text_input("Choose a password (6+ chars)", type="password", key="su_pass")
            photo = st.file_uploader(
                "Profile photo (optional)", type=["png", "jpg", "jpeg", "webp"], key="su_photo"
            )
            if st.button("Create my account", type="primary", use_container_width=True):
                ok, msg = db.create_user(nu, np_, nd)
                if ok:
                    user = db.verify_user(nu, np_)
                    if photo is not None:
                        avatar = ui.process_avatar(photo)
                        if avatar:
                            db.update_user(user["id"], avatar=avatar)
                    st.session_state.user_id = user["id"]
                    st.query_params["t"] = db.issue_token(user["id"])
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

        st.caption(
            "Free & open for anyone learning French. Your progress is saved to your account. "
            "À bientôt !"
        )


_login_from_token()

if "user_id" not in st.session_state:
    login_screen()
    st.stop()

user = db.get_user(st.session_state.user_id)
if not user:
    st.session_state.clear()
    st.rerun()

st.session_state["user"] = user

# ---------------- navigation ----------------

pages = [
    st.Page("views/dashboard.py", title="Dashboard", icon="🏠", default=True),
    st.Page("views/learn.py", title="Learn", icon="📖"),
    st.Page("views/talk.py", title="Talk", icon="💬"),
    st.Page("views/pronounce.py", title="Pronounce", icon="🎙️"),
    st.Page("views/drills.py", title="Drills", icon="🃏"),
    st.Page("views/street.py", title="Street French", icon="🗣️"),
    st.Page("views/progress.py", title="Progress", icon="📊"),
    st.Page("views/settings.py", title="Settings", icon="⚙️"),
]

nav = st.navigation(pages, position="top")
ui.header(user)
nav.run()

db.hf_backup_maybe()  # throttled cloud backup of the user database (if configured)
