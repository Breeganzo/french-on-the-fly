"""Shared UI helpers: CSS, header with circular avatar, cards, audio buttons."""
import base64
import io
from html import escape

import streamlit as st

from core.config import (ROOT, APP_NAME, VOICES, ACCESS_DAYS, PRICE_NOW,
                         PRICE_ORIGINAL, UPI_VPA, is_admin)
from core import db, emailer, tts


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


def _brand_html() -> str:
    return (f'<div class="fof-header"><div class="brand">'
            f'<span class="flag">🇫🇷</span> {APP_NAME}</div></div>')


@st.dialog("🆘 Need a hand?")
def help_dialog(user: dict):
    """Support form. Rendered as a dialog because Streamlit can't nest a form
    inside the profile popover."""
    st.caption("Tell us what's wrong and we'll reply to your account email. "
               "Payment stuck? Include your transaction / UTR ID.")
    with st.form("help_form"):
        subject = st.selectbox(
            "What's it about?",
            ["Payment or unlock code", "Login trouble", "A lesson looks wrong",
             "Audio / microphone", "Something else"],
        )
        message = st.text_area("Your message", height=140,
                               placeholder="What happened, and what did you expect?")
        if st.form_submit_button("Send", type="primary", use_container_width=True):
            if len(message.strip()) < 10:
                st.error("Please add a little more detail so we can actually help.")
            elif emailer.send_help_request(user, subject, message.strip()):
                st.success("Sent ! We'll get back to you by email. Merci !")
            else:
                st.error("Email isn't reachable right now — please try again in a moment.")
                if emailer.last_error():
                    st.caption(f"Reason: {emailer.last_error()}")


def profile_menu(user: dict, key: str = "profile_menu"):
    """The avatar menu. A real popover — the old version was static HTML, so it
    looked clickable but did nothing."""
    name = user.get("display_name") or user["username"]
    email = (user.get("email") or "").strip()
    with st.popover(f"👤 {name}", use_container_width=True):
        st.markdown(
            f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:6px">'
            f'{_avatar_html(user)}<div><b>{escape(name)}</b><br/>'
            f'<span class="fof-badge">{escape(user.get("level", "A0"))}</span> '
            f'<span style="font-size:0.8rem;color:#6b7280">🔥 {db.streak(user["id"])}-day streak</span>'
            f'</div></div>',
            unsafe_allow_html=True,
        )
        # Show which account is signed in. Without this the menu only showed a
        # display name, so it was impossible to tell one logged-in account from
        # another — including whether you were on the owner account.
        if email:
            st.caption(f"✉️ {email}")
        if is_admin(user):
            st.caption("👑 Owner account — admin tools visible")
        if db.has_active_access(user):
            expiry = db.access_expires_on(user)
            st.caption(f"⭐ Access active{f' through {expiry}' if expiry else ' · lifetime'}")
        st.divider()
        st.page_link("views/dashboard.py", label="Dashboard", icon="🏠")
        st.page_link("views/progress.py", label="My progress", icon="📊")
        st.page_link("views/settings.py", label="Settings", icon="⚙️")
        dark = st.toggle("🌙 Dark mode", value=user.get("theme") == "dark", key=f"{key}_dark")
        if dark != (user.get("theme") == "dark"):
            db.update_user(user["id"], theme="dark" if dark else "light")
            st.session_state["user"] = db.get_user(user["id"])
            st.rerun()
        st.divider()
        if st.button("Help & support", icon="🆘", use_container_width=True, key=f"{key}_help"):
            help_dialog(user)
        if st.button("Log out", icon="🚪", use_container_width=True, key=f"{key}_logout"):
            logout()


def header(user: dict | None = None):
    if not user:
        st.markdown(_brand_html(), unsafe_allow_html=True)
        return
    left, right = st.columns([4, 1.2], vertical_alignment="center")
    with left:
        st.markdown(_brand_html(), unsafe_allow_html=True)
    with right:
        profile_menu(user, key="hdr")


def store_token_js(token: str):
    """Persist the device token as a cookie — the server sees it on every request
    (st.context.cookies), so sessions survive refreshes, new tabs and navigation."""
    import streamlit.components.v1 as components
    components.html(
        f"<script>try{{window.parent.document.cookie = "
        f"'fof_token={token}; path=/; max-age=2592000; SameSite=Lax';}}catch(e){{}}</script>",
        height=0,
    )


def clear_token_js():
    import streamlit.components.v1 as components
    components.html(
        "<script>try{window.parent.document.cookie = "
        "'fof_token=; path=/; max-age=0; SameSite=Lax';}catch(e){}</script>",
        height=0,
    )


def logout():
    """Full logout: revoke the device token, clear the session, back to login.

    The server-side revoke is the important half. The browser keeps sending the
    old `fof_token` cookie until the clearing script actually runs, so without
    revoking it the very next rerun would silently sign the user back in."""
    try:
        tok = st.context.cookies.get("fof_token")
    except Exception:
        tok = None
    if tok:
        db.revoke_token(tok)
    st.query_params.clear()
    st.session_state.clear()
    st.session_state.do_logout = True
    st.rerun()


def paywall(user: dict, last_day: int, test_mode: bool = False):
    """The access-pass screen. Shared by the lesson gate and the owner's
    payment-test page so both always show the identical flow."""
    st.markdown("### 🌟 Continue your French journey")
    st.markdown(
        f'<div style="font-size:1.5rem;margin:-6px 0 10px 0">'
        f'<span style="text-decoration:line-through;color:#9ca3af">₹{PRICE_ORIGINAL}</span> '
        f'&nbsp;<b style="color:#15803d">₹{PRICE_NOW}</b> '
        f'<span style="font-size:0.95rem;color:#6b7280">· {ACCESS_DAYS}-day access pass</span></div>',
        unsafe_allow_html=True,
    )
    card(
        f"Days {db.PREMIUM_FROM_DAY} → {last_day} : the full path to fluency",
        "Months of structured lessons, workplace French, street French deep-dives, regional "
        "accents and the final 'project in France' simulation. Renew manually only when you "
        "want another 30 days — there is no automatic charge.",
        accent="gold",
    )

    existing = db.my_payment_request(user["id"])
    pending = bool(existing and existing["status"] == "pending")
    sfx = "_test" if test_mode else ""

    if pending:
        st.info(f"⏳ We're checking transaction `{existing['txn_ref']}` — you'll get an email "
                "with your unlock code shortly. Enter it below as soon as it arrives.")
        # A typo used to be a dead end: the pending row hid the form for good.
        if st.button("✏️ Wrong reference? Submit a different one",
                     key=f"redo{sfx}", use_container_width=True):
            db.cancel_payment_request(user["id"])
            st.rerun()
    elif existing and existing["status"] == "rejected":
        st.error(f"We couldn't verify that transaction. {existing['note'] or ''} "
                 "Please check the reference and submit again below.")

    colq, colc = st.columns([1, 1.3])
    with colq:
        qr = payment_qr(PRICE_NOW) if UPI_VPA else None
        if qr:
            st.image(qr, caption=f"Scan & pay ₹{PRICE_NOW} — any UPI app", width=240)
            st.caption(f"UPI ID: `{UPI_VPA}`")
        else:
            st.error("Payment is temporarily unavailable. Please contact support.")
    with colc:
        st.markdown(
            f"**How it works**\n"
            f"1. Scan the QR (the ₹{PRICE_NOW} amount is already filled in)\n"
            "2. Copy the **transaction / UTR ID** from your UPI app\n"
            "3. Paste it below — we verify and email your personal access code\n"
            f"4. Enter the code to activate {ACCESS_DAYS} days"
        )
        if not pending and UPI_VPA:
            with st.form(f"pay_claim{sfx}"):
                txn = st.text_input("UPI transaction / UTR ID",
                                    placeholder="e.g. 412345678901")
                if st.form_submit_button("✅ I've paid — verify me", type="primary",
                                         use_container_width=True):
                    ok, msg = db.create_payment_request(user["id"], txn, PRICE_NOW)
                    if ok:
                        emailer.send_owner_payment_alert(user, txn.strip(), PRICE_NOW)
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

        st.divider()
        code_in = st.text_input("Already have an unlock code?",
                                placeholder="FOF-XXXX-XXXX", key=f"unlock_in{sfx}")
        if st.button("🔓 Activate access", type="primary", key=f"unlock_btn{sfx}") and code_in:
            ok, msg = db.redeem_unlock_code(user["id"], code_in)
            if ok:
                st.session_state["user"] = db.get_user(user["id"])
                st.success(msg)
                st.balloons()
                st.rerun()
            else:
                st.error(msg)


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


@st.cache_data(show_spinner=False)
def upi_qr_png(amount: int) -> bytes | None:
    """Generate a UPI payment QR with the amount pre-filled, so nobody pays the
    wrong number. Falls back to None if the qrcode lib isn't available."""
    try:
        import qrcode
        from core.config import upi_uri
        img = qrcode.make(upi_uri(amount))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def payment_qr(amount: int) -> bytes | None:
    """Owner-uploaded QR wins; otherwise generate one from the configured UPI id."""
    return db.get_kv("payment_qr") or upi_qr_png(amount)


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
