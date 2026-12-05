"""Settings — profile, avatar, voice, Groq key, account."""
import streamlit as st

from core import db, emailer, tts, ui
from core.config import (PRICE_NOW, UPI_VPA, VOICES, get_groq_key,
                         is_admin as _is_admin)

user = st.session_state["user"]

st.title("⚙️ Settings")

is_admin = _is_admin(user)
tab_names = ["👤 Profile", "🔊 Voice", "🤖 AI key", "🔐 Account"] + (["👑 Admin"] if is_admin else [])
tabs = st.tabs(tab_names)
tab_profile, tab_voice, tab_ai, tab_account = tabs[:4]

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
        confirm = st.text_input('Type DELETE to confirm', key="del_confirm")
        if st.button("Delete my account", type="secondary"):
            if confirm.strip().upper() != "DELETE":
                st.error("Type DELETE in the box to confirm.")
            else:
                ok, msg = db.soft_delete_user_confirmed(user["id"])
                if ok:
                    st.toast(msg)
                    ui.logout()
                else:
                    st.error(msg)

    st.divider()
    if st.button("🚪 Log out", type="primary"):
        ui.logout()
    st.caption("Your data lives in the app's server-side database (never on GitHub): hashed password, "
               "profile, flashcards, streaks and pronunciation history. Export yours any time from the "
               "Progress page.")

# ---------------- admin (owner only) ----------------
if is_admin:
    with tabs[4]:
        st.subheader("👑 Owner dashboard")
        stats = db.admin_stats()
        a1, a2, a3, a4 = st.columns(4)
        ui.stat(a1, stats["total"], "users")
        ui.stat(a2, stats["premium"], "premium")
        ui.stat(a3, stats["pending"], "awaiting review")
        ui.stat(a4, stats["codes_used"], "codes used")

        hs = db.hf_status()
        if hs["ok"]:
            st.success(f"☁️ Backup healthy — `{hs['repo']}` · {hs['detail']}")
        else:
            st.error(f"☁️ Backup NOT working — {hs['detail']}")
            if st.button("🔄 Run a backup now"):
                if db.hf_backup():
                    st.success("Backed up.")
                    st.rerun()
                else:
                    st.error(db.hf_status()["detail"])

        mail = emailer.provider_status()
        if mail["ok"]:
            st.success(f"✉️ Email healthy — {mail['provider']} · {mail['detail']}")
        else:
            st.error(f"✉️ Email NOT configured — {mail['detail']}")
        if emailer.last_error():
            st.caption(f"Last delivery error: {emailer.last_error()}")

        st.markdown("#### 💰 Payments awaiting review")
        pend = db.pending_payments()
        if not pend:
            st.caption("Nothing to review right now.")
        for p in pend:
            with st.container(border=True):
                st.markdown(f"**{p['display_name']}** · `{p['email']}`  \n"
                            f"₹{p['amount']} · txn `{p['txn_ref']}` · {p['created_at'][:16]}")
                st.caption("Check this reference against your UPI app before approving.")
                b1, b2 = st.columns(2)
                if b1.button("✅ Approve & email code", key=f"ap_{p['id']}",
                             type="primary", use_container_width=True):
                    ok, msg, code = db.approve_payment(p["id"])
                    if ok:
                        sent = emailer.send_unlock_code(p["email"], code, p["display_name"])
                        if sent:
                            st.success(f"Approved — code emailed to {p['email']}.")
                        else:
                            st.warning("Approved, but the email failed. Send this code "
                                       "manually:")
                            st.code(code)
                        st.rerun()
                    else:
                        st.error(msg)
                if b2.button("✖️ Reject", key=f"rj_{p['id']}", use_container_width=True):
                    db.reject_payment(p["id"], "Transaction could not be verified.")
                    st.rerun()

        st.markdown("#### 🎟️ Issue a code manually")
        st.caption("For payments made outside the app. Leave the email blank for an "
                   "unbound code that anyone can redeem once.")
        cu = st.text_input("Bind to this user's email (recommended)", key="adm_code_email")
        if st.button("➕ Generate unlock code"):
            target = db.find_user(cu.strip()) if cu.strip() else None
            if cu.strip() and not target:
                st.error("No account with that email.")
            else:
                code = db.generate_unlock_code(target["id"] if target else None)
                st.code(code)
                if target and emailer.send_unlock_code(target["email"], code,
                                                       target["display_name"]):
                    st.success(f"Emailed to {target['email']}.")
                else:
                    st.warning("Copy it now — codes are stored hashed and never shown again.")

        st.markdown("#### 💳 Payment QR")
        st.caption(f"A QR with ₹{PRICE_NOW} pre-filled is generated automatically from "
                   f"`{UPI_VPA}`. Upload one only if you want to override it.")
        cur_qr = db.get_kv("payment_qr")
        st.image(ui.payment_qr(PRICE_NOW), caption="Currently shown on the paywall", width=200)
        qr_up = st.file_uploader("Override with your own QR (PNG/JPG)",
                                 type=["png", "jpg", "jpeg"], key="qr_up")
        if qr_up is not None and st.button("Save QR"):
            db.set_kv("payment_qr", qr_up.getvalue())
            st.success("QR saved — it now appears on the paywall.")
            st.rerun()
        if cur_qr and st.button("↩️ Revert to the auto-generated QR"):
            db.set_kv("payment_qr", None)
            st.rerun()

        st.markdown("#### 🙋 Manage a user")
        mu = st.text_input("Username or email", key="adm_user")
        mc1, mc2 = st.columns(2)
        if mc1.button("⭐ Grant premium") and mu:
            st.success(f"{mu} is premium now.") if db.set_premium_any(mu, True) else st.error("User not found.")
        if mc2.button("Remove premium") and mu:
            st.success(f"{mu} premium removed.") if db.set_premium_any(mu, False) else st.error("User not found.")

        st.markdown("#### 🧑‍🤝‍🧑 Recent signups")
        for r in stats["recent"]:
            st.caption(f"{'⭐' if r['premium'] else '·'} **{r['username']}** ({r['display_name']}) — "
                       f"{r['level']}, day {r['curriculum_day']}, joined {r['created_at'][:10]}")
