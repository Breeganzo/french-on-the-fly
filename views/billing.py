"""Owner-only payment test page — exercise the access-pass flow."""
import streamlit as st

from core import db, ui
from core.config import is_admin
from core.content import curriculum_index

user = st.session_state["user"]

if not is_admin(user):
    st.error("This page is for the account owner only.")
    st.stop()

st.title("🧪 Payment test")
st.caption("The exact screen a learner sees at day "
           f"{db.PREMIUM_FROM_DAY}. Submitting here creates a real payment "
           "request you can approve from Settings → 👑 Admin.")

req = db.my_payment_request(user["id"])
c1, c2, c3 = st.columns(3)
active = db.has_active_access(user)
ui.stat(c1, "Yes" if active else "No", "active access")
ui.stat(c2, (req["status"] if req else "none"), "your request")
ui.stat(c3, len(db.pending_payments()), "awaiting review")

if active:
    expiry = db.access_expires_on(user)
    st.success(f"Access is active{f' through {expiry}' if expiry else ' for life (legacy)' }.")
    if st.button("↩️ Remove access from my account (test)"):
        db.set_premium_any(user["email"], False)
        st.session_state["user"] = db.get_user(user["id"])
        st.rerun()
else:
    if st.button("⭐ Give myself legacy access (test)"):
        db.set_premium_any(user["email"], True)
        st.session_state["user"] = db.get_user(user["id"])
        st.rerun()

if req and req["status"] != "approved":
    if st.button("🗑️ Clear my test payment request"):
        db.reject_payment(req["id"], "Cleared by owner during testing.")
        st.rerun()

st.divider()

last_day = max((m["last_day"] for m in curriculum_index()), default=0)
ui.paywall(user, last_day, test_mode=True)
