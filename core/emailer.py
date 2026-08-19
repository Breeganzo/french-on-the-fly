"""Outgoing email via Gmail SMTP (free) — used for login OTP codes.

Configure with secrets/env:
  SMTP_EMAIL        = the Gmail address that sends the codes
  SMTP_APP_PASSWORD = a Google App Password (myaccount.google.com/apppasswords)
If not configured, is_configured() is False and the app skips OTP gracefully.
"""
import os
import smtplib
from email.mime.text import MIMEText

# Sending used to fail silently, which made "the code never arrived" impossible to
# diagnose. Keep the last failure so the UI can say what actually went wrong.
_LAST_ERROR = ""


def last_error() -> str:
    return _LAST_ERROR


def _cfg():
    email, pw = os.environ.get("SMTP_EMAIL"), os.environ.get("SMTP_APP_PASSWORD")
    if not (email and pw):
        try:
            import streamlit as st
            email = email or st.secrets.get("SMTP_EMAIL")
            pw = pw or st.secrets.get("SMTP_APP_PASSWORD")
        except Exception:
            pass
    return email, pw


def is_configured() -> bool:
    email, pw = _cfg()
    return bool(email and pw)


def send(to: str, subject: str, body: str) -> bool:
    global _LAST_ERROR
    email, pw = _cfg()
    if not (email and pw):
        _LAST_ERROR = "SMTP_EMAIL / SMTP_APP_PASSWORD are not set on this server."
        return False
    if not to:
        _LAST_ERROR = "No recipient address."
        return False
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = f"French on the Fly <{email}>"
        msg["To"] = to
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as s:
            s.login(email, pw)
            s.sendmail(email, [to], msg.as_string())
        _LAST_ERROR = ""
        return True
    except smtplib.SMTPAuthenticationError:
        _LAST_ERROR = ("Gmail rejected the login. The app password is wrong or was "
                       "revoked — generate a new one and update SMTP_APP_PASSWORD.")
    except smtplib.SMTPException as e:
        _LAST_ERROR = f"SMTP error: {type(e).__name__}: {e}"
    except OSError as e:
        _LAST_ERROR = f"Could not reach smtp.gmail.com: {e}"
    return False


def send_otp(to: str, code: str) -> bool:
    return send(
        to,
        f"{code} is your French on the Fly login code",
        f"Bonjour !\n\nYour login code is: {code}\n\n"
        "It expires in 10 minutes. If you didn't try to log in, you can ignore this email.\n\n"
        "À bientôt,\nFrench on the Fly",
    )


def send_unlock_code(to: str, code: str, name: str = "") -> bool:
    hello = f"Bonjour {name} !" if name else "Bonjour !"
    return send(
        to,
        "Your French on the Fly unlock code 🎉",
        f"{hello}\n\nPayment confirmed — merci beaucoup !\n\n"
        f"Your personal unlock code is: {code}\n\n"
        "Open the app, go to Learn, and enter it on the premium screen. That opens every "
        "day of the 9-month curriculum, for life.\n\n"
        "This code is tied to your account, so it only works when you're logged in with "
        "this email address.\n\n"
        "Bon courage — on se parle bientôt !\nFrench on the Fly",
    )


def _owner() -> str:
    from core.config import get_admin_email
    return get_admin_email()


def send_owner_payment_alert(user: dict, txn_ref: str, amount: int) -> bool:
    """Tell the owner a learner claims to have paid. UPI has no callback we can
    receive, so this email is what turns a silent DB row into something actionable."""
    return send(
        _owner(),
        f"💰 Payment claim ₹{amount} — {user.get('email') or user.get('username')}",
        "A learner submitted a payment reference.\n\n"
        f"  Name       : {user.get('display_name') or user.get('username')}\n"
        f"  Username   : {user.get('username')}\n"
        f"  Email      : {user.get('email')}\n"
        f"  Amount     : ₹{amount}\n"
        f"  Txn / UTR  : {txn_ref}\n\n"
        "Check the reference in your UPI app, then open the app → Settings → 👑 Admin → "
        "Payments to approve or reject it. Approving mints the unlock code and emails it "
        "to them automatically.\n\nFrench on the Fly",
    )


def send_help_request(user: dict, subject: str, message: str) -> bool:
    """Support form from the profile menu. Reply-To is the learner so the owner can
    just hit reply."""
    email, pw = _cfg()
    to = _owner()
    if not (email and pw and to):
        return False
    try:
        msg = MIMEText(
            f"From : {user.get('display_name') or user.get('username')}\n"
            f"User : {user.get('username')}\n"
            f"Email: {user.get('email')}\n"
            f"Day  : {user.get('curriculum_day')}   Premium: {bool(user.get('premium'))}\n\n"
            f"{message}\n"
        )
        msg["Subject"] = f"🆘 Help request — {subject}"
        msg["From"] = f"French on the Fly <{email}>"
        msg["To"] = to
        if user.get("email"):
            msg["Reply-To"] = user["email"]
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as s:
            s.login(email, pw)
            s.sendmail(email, [to], msg.as_string())
        return True
    except Exception:
        return False
