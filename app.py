"""French on the Fly — entry point: auth gate + navigation."""
import streamlit as st

from core import db, emailer, ui
from core.config import APP_NAME, APP_TAGLINE

st.set_page_config(
    page_title=APP_NAME,
    page_icon="🇫🇷",
    layout="wide",
    initial_sidebar_state="auto",
)

db.hf_restore()   # restore DB from HF dataset backup if fresh container
db.init_db()
db.purge_expired_accounts()   # hard-delete accounts past the 7-day retention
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
        tab_in, tab_up, tab_rst = st.tabs(
            ["Se connecter · Log in", "S'inscrire · Sign up", "🔑 Reset password"])

        with tab_in:
            u = st.text_input("Username or email", key="li_user")
            p = st.text_input("Password", type="password", key="li_pass")
            remember = st.checkbox("Remember me on this device", value=True)
            if st.button("Log in", type="primary", use_container_width=True):
                user = db.verify_user(u, p)
                if user:
                    if user.get("deleted_at"):
                        st.session_state.restore_candidate = user["id"]
                    elif emailer.is_configured() and user.get("email"):
                        # new-device login → email OTP challenge
                        code = db.create_otp(user["id"])
                        if emailer.send_otp(user["email"], code):
                            st.session_state.otp_user = user["id"]
                            st.session_state.otp_remember = remember
                            st.session_state.otp_email_hint = user["email"][:2] + "•••" + \
                                user["email"][user["email"].index("@"):]
                        else:  # mail service hiccup — don't lock the user out
                            st.session_state.user_id = user["id"]
                            if remember:
                                st.query_params["t"] = db.issue_token(user["id"])
                    else:
                        st.session_state.user_id = user["id"]
                        if remember:
                            st.query_params["t"] = db.issue_token(user["id"])
                    st.rerun()
                else:
                    st.error("Wrong username/email or password.")

            # OTP challenge for new-device logins
            if st.session_state.get("otp_user"):
                st.info(f"📬 We emailed a 6-digit code to **{st.session_state.otp_email_hint}** "
                        "— it expires in 10 minutes.")
                otp_in = st.text_input("Enter the 6-digit code", max_chars=6, key="otp_in")
                oc1, oc2 = st.columns(2)
                if oc1.button("Verify ✓", type="primary", use_container_width=True) and otp_in:
                    ok, err = db.verify_otp(st.session_state.otp_user, otp_in)
                    if ok:
                        uid = st.session_state.otp_user
                        if st.session_state.get("otp_remember"):
                            st.query_params["t"] = db.issue_token(uid)
                        for k in ("otp_user", "otp_remember", "otp_email_hint"):
                            st.session_state.pop(k, None)
                        st.session_state.user_id = uid
                        st.rerun()
                    else:
                        st.error(err)
                if oc2.button("Resend code", use_container_width=True):
                    uid = st.session_state.otp_user
                    code = db.create_otp(uid)
                    emailer.send_otp(db.get_user(uid)["email"], code)
                    st.toast("New code sent 📬")

            # deleted-account restore prompt (7-day retention window)
            if st.session_state.get("restore_candidate"):
                cand = db.get_user(st.session_state.restore_candidate)
                if cand and cand.get("deleted_at"):
                    days_left, deadline = db.deletion_deadline(cand)
                    st.warning(f"⏳ This account is scheduled for deletion "
                               f"(gone permanently on {deadline}). Restore it?")
                    cr1, cr2 = st.columns(2)
                    if cr1.button("♻️ Restore my account", type="primary", use_container_width=True):
                        db.restore_user(cand["id"])
                        st.session_state.user_id = cand["id"]
                        del st.session_state["restore_candidate"]
                        st.rerun()
                    if cr2.button("Leave it deleted", use_container_width=True):
                        del st.session_state["restore_candidate"]
                        st.rerun()

        with tab_up:
            nu = st.text_input("Choose a username", key="su_user")
            ne = st.text_input("Email (used to log in & reset password)", key="su_email")
            nd = st.text_input("Display name (shown in the app)", key="su_name")
            np_ = st.text_input("Choose a password (6+ chars)", type="password", key="su_pass")
            photo = st.file_uploader(
                "Profile photo (optional)", type=["png", "jpg", "jpeg", "webp"], key="su_photo"
            )
            if st.button("Create my account", type="primary", use_container_width=True):
                ok, msg, recovery = db.create_user(nu, np_, nd, ne)
                if ok:
                    user = db.verify_user(nu, np_)
                    if photo is not None:
                        avatar = ui.process_avatar(photo)
                        if avatar:
                            db.update_user(user["id"], avatar=avatar)
                    st.session_state.new_recovery_code = recovery
                    st.session_state.user_id = user["id"]
                    st.query_params["t"] = db.issue_token(user["id"])
                    st.rerun()
                else:
                    st.error(msg)

        with tab_rst:
            st.caption("Lost your password? Use the recovery code you were given at sign-up "
                       "(or the latest one from Settings → Account).")
            ri = st.text_input("Username or email", key="rst_user")
            rc = st.text_input("Recovery code (XXXX-XXXX-XXXX)", key="rst_code")
            rp = st.text_input("New password (6+ chars)", type="password", key="rst_pass")
            if st.button("Reset my password", type="primary", use_container_width=True):
                ok, msg, new_code = db.reset_password(ri, rc, rp)
                if ok:
                    st.success(msg)
                    st.code(new_code)
                    st.warning("⚠️ Save this new recovery code somewhere safe — the old one no longer works. "
                               "Then log in with your new password.")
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
if not user or user.get("deleted_at"):
    st.session_state.clear()
    st.rerun()

st.session_state["user"] = user

# one-time display of the recovery code right after signup
if st.session_state.get("new_recovery_code"):
    st.warning("🔑 **Your password recovery code — save it now** (screenshot or write it down). "
               "It's the ONLY way to reset a forgotten password, and it won't be shown again:")
    st.code(st.session_state.new_recovery_code)
    if st.button("✅ I saved it — continue"):
        del st.session_state["new_recovery_code"]
        st.rerun()
    st.stop()

# ---------------- navigation ----------------

pages = [
    st.Page("views/dashboard.py", title="Dashboard", icon="🏠", default=True),
    st.Page("views/learn.py", title="Learn", icon="📖"),
    st.Page("views/talk.py", title="Talk", icon="💬"),
    st.Page("views/pronounce.py", title="Pronounce", icon="🎙️"),
    st.Page("views/drills.py", title="Drills", icon="🃏"),
    st.Page("views/street.py", title="Street French", icon="🗣️"),
    st.Page("views/progress.py", title="Progress", icon="📊"),
    st.Page("views/placement.py", title="Placement test", icon="🧭"),
    st.Page("views/settings.py", title="Settings", icon="⚙️"),
]

# sidebar navigation: full page list in a drawer (hamburger ☰ on mobile)
nav = st.navigation(pages, position="sidebar")

with st.sidebar:
    st.markdown(
        f'<div style="display:flex;align-items:center;gap:10px;padding:4px 0 10px 0">'
        f'{ui._avatar_html(user)}'
        f'<div><b>{user.get("display_name") or user["username"]}</b><br/>'
        f'<span class="fof-badge">{user.get("level","A0")}</span> '
        f'<span style="font-size:0.8rem;color:#6b7280">🔥 {db.streak(user["id"])}-day streak</span>'
        f"</div></div>",
        unsafe_allow_html=True,
    )
    st.divider()

ui.apply_theme(user)
ui.header(user)
nav.run()

db.hf_backup_maybe()  # throttled cloud backup of the user database (if configured)
