"""French on the Fly — entry point: auth gate + navigation."""
import streamlit as st

from core import db, emailer, pwa, ui
from core.config import APP_NAME, APP_TAGLINE, is_admin

st.set_page_config(
    page_title=APP_NAME,
    page_icon="🇫🇷",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Turso is the durable production store. Restoring a legacy SQLite backup when
# Turso is active only adds a blocking network call before the first render.
if not db.uses_turso():
    db.hf_restore()
db.init_db()
db.purge_expired_accounts()   # hard-delete accounts past the 7-day retention
ui.inject_css()
pwa.inject_head()   # manifest + icons, so phones can install this to the home screen


# ---------------- auth gate ----------------

def _login_from_token():
    if "user_id" in st.session_state:
        return
    # device cookie first; legacy ?t= links still honoured
    tok = None
    try:
        tok = st.context.cookies.get("fof_token")
    except Exception:
        pass
    tok = tok or st.query_params.get("t")
    if tok:
        user = db.redeem_token(tok)
        if user and not user.get("deleted_at"):
            st.session_state.user_id = user["id"]


def _finish_login(uid: int, remember: bool = True):
    st.session_state.user_id = uid
    if remember:
        st.session_state.pending_store_token = db.issue_token(uid)


def _otp_challenge():
    """Shared 6-digit code box for the passwordless flow."""
    st.info(f"📬 We emailed a 6-digit code to **{st.session_state.otp_email_hint}** "
            "— it expires in 10 minutes. Check spam if it's shy.")
    otp_in = st.text_input("Enter the 6-digit code", max_chars=6, key="otp_in")
    oc1, oc2 = st.columns(2)
    if oc1.button("Verify ✓", type="primary", use_container_width=True) and otp_in:
        ok, err = db.verify_otp(st.session_state.otp_user, otp_in)
        if ok:
            uid = st.session_state.otp_user
            remember = st.session_state.get("otp_remember", True)
            for k in ("otp_user", "otp_remember", "otp_email_hint", "otp_is_new"):
                st.session_state.pop(k, None)
            _finish_login(uid, remember)
            st.rerun()
        else:
            st.error(err)
    if oc2.button("Resend code", use_container_width=True):
        uid = st.session_state.otp_user
        emailer.send_otp(db.get_user(uid)["email"], db.create_otp(uid))
        st.toast("New code sent 📬")
    if st.button("← Use a different email"):
        for k in ("otp_user", "otp_remember", "otp_email_hint", "otp_is_new"):
            st.session_state.pop(k, None)
        st.rerun()


def login_screen():
    if st.session_state.pop("do_logout", False):
        ui.clear_token_js()          # forget this device
    # We st.stop() before st.navigation() runs, so the browser would otherwise keep
    # showing the page list from the previous (signed-in) render.
    st.markdown(
        "<style>section[data-testid='stSidebar']{display:none !important;}</style>",
        unsafe_allow_html=True,
    )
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
        # ---- passwordless: one box, no password to forget ----
        if st.session_state.get("otp_user"):
            _otp_challenge()
        elif not emailer.is_configured():
            st.error("✉️ Email sign-in is temporarily unavailable. Use the password "
                     "option below — you can log in or create an account there.")
        else:
            st.subheader("Log in or sign up")
            st.caption("No password needed — we email you a 6-digit code. "
                       "New here? This creates your account automatically.")
            em = st.text_input("Your email", key="pl_email",
                               placeholder="you@example.com")
            nm = st.text_input("Your name (new accounts only)", key="pl_name",
                               placeholder="Optional")
            remember = st.checkbox("Keep me logged in on this device", value=True,
                                   key="pl_remember")
            if st.button("✉️ Email me a code", type="primary", use_container_width=True) and em:
                u, is_new, err = db.find_or_create_by_email(em, nm)
                if err:
                    st.error(err)
                elif u.get("deleted_at"):
                    st.session_state.restore_candidate = u["id"]
                    st.rerun()
                else:
                    code = db.create_otp(u["id"])
                    if emailer.send_otp(u["email"], code):
                        st.session_state.otp_user = u["id"]
                        st.session_state.otp_remember = remember
                        st.session_state.otp_is_new = is_new
                        st.session_state.otp_email_hint = \
                            u["email"][:2] + "•••" + u["email"][u["email"].index("@"):]
                        st.rerun()
                    else:
                        st.error("We couldn't send the email just now. Use the password "
                                 "option below, or try again in a moment.")
                        why = emailer.last_error()
                        if why:
                            st.caption(f"Reason: {why}")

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
                    del st.session_state["restore_candidate"]
                    st.rerun()
                if cr2.button("Leave it deleted", use_container_width=True):
                    del st.session_state["restore_candidate"]
                    st.rerun()

        # ---- fallback: password login, kept so an SMTP outage can't lock everyone out.
        # Sign-up lives here too: without it an SMTP outage leaves new visitors with no
        # way at all to create an account, since the passwordless flow is the only other
        # entry point. Opened by default when email is down so the way in is obvious. ----
        mail_ok = emailer.is_configured()
        with st.expander("Trouble with email? Use a password instead",
                         expanded=not mail_ok):
            tab_in, tab_new, tab_rst = st.tabs(
                ["Log in", "🆕 Create account", "🔑 Reset password"])
            with tab_in:
                u_ = st.text_input("Username or email", key="li_user")
                p_ = st.text_input("Password", type="password", key="li_pass")
                if st.button("Log in", use_container_width=True, key="li_btn"):
                    usr = db.verify_user(u_, p_)
                    if not usr:
                        st.error("Wrong username/email or password.")
                    elif usr.get("deleted_at"):
                        st.session_state.restore_candidate = usr["id"]
                        st.rerun()
                    else:
                        _finish_login(usr["id"])
                        st.rerun()
            with tab_new:
                st.caption("No email needed — pick a username and password. "
                           "You'll get a recovery code to save.")
                su_user = st.text_input("Username (3-24 characters)", key="su_user")
                su_name = st.text_input("Your name", key="su_name",
                                        placeholder="Optional")
                su_mail = st.text_input("Email", key="su_mail",
                                        placeholder="Optional — lets you use email sign-in later")
                su_pw = st.text_input("Password (6+ chars)", type="password", key="su_pw")
                su_pw2 = st.text_input("Confirm password", type="password", key="su_pw2")
                if st.button("Create my account", type="primary",
                             use_container_width=True, key="su_btn"):
                    if su_pw != su_pw2:
                        st.error("The two passwords don't match.")
                    else:
                        ok, msg, code = db.create_user(
                            su_user, su_pw, su_name or None, su_mail or None)
                        if not ok:
                            st.error(msg)
                        else:
                            usr = db.verify_user(su_user, su_pw)
                            st.session_state.new_recovery_code = code
                            _finish_login(usr["id"])
                            st.rerun()
            with tab_rst:
                st.caption("Use the recovery code from Settings → Account.")
                ri = st.text_input("Username or email", key="rst_user")
                rc = st.text_input("Recovery code (XXXX-XXXX-XXXX)", key="rst_code")
                rp = st.text_input("New password (6+ chars)", type="password", key="rst_pass")
                if st.button("Reset my password", use_container_width=True, key="rst_btn"):
                    ok, msg, new_code = db.reset_password(ri, rc, rp)
                    if ok:
                        st.success(msg)
                        st.code(new_code)
                        st.warning("⚠️ Save this new recovery code — the old one no longer works.")
                    else:
                        st.error(msg)

        st.caption(
            "Free to start — days 1 to 19 are on the house. Your progress is saved to your "
            "account. À bientôt !"
        )
        pwa.install_expander()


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

pages = {
    "Daily practice": [
        st.Page("views/dashboard.py", title="Dashboard", icon="🏠", default=True),
        st.Page("views/foundations.py", title="Foundation Lab", icon="🌱"),
        st.Page("views/learn.py", title="Today's lesson", icon="📖"),
        st.Page("views/talk.py", title="Talk to your partner", icon="💬"),
        st.Page("views/pronounce.py", title="Pronunciation studio", icon="🎙️"),
        st.Page("views/drills.py", title="Drills & flashcards", icon="🃏"),
        st.Page("views/street.py", title="Street French", icon="🗣️"),
    ],
    "Your account": [
        st.Page("views/progress.py", title="Progress", icon="📊"),
        st.Page("views/settings.py", title="Settings", icon="⚙️"),
    ],
}

# the payment test bench is the owner's only — never registered for learners
if is_admin(user):
    pages["Owner"] = [st.Page("views/billing.py", title="Payment test", icon="🧪")]

# persist the device token in the browser (survives refreshes & new tabs)
if st.session_state.get("pending_store_token"):
    ui.store_token_js(st.session_state.pop("pending_store_token"))

# sidebar navigation: full page list in a drawer (hamburger ☰ on mobile)
nav = st.navigation(pages, position="sidebar")

with st.sidebar:
    st.divider()
    pwa.install_expander()
    ui.profile_menu(user, key="sb")

ui.apply_theme(user)
ui.header(user)
nav.run()

db.hf_backup_maybe()  # throttled cloud backup of the user database (if configured)
