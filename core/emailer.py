"""Outgoing transactional email used for login OTP codes and support.

Hosted deployments should use Brevo's HTTPS API because cloud providers often
block outbound SMTP ports. Gmail SMTP remains a local/fallback option.

Configure one provider with secrets/env:
    BREVO_API_KEY     = Brevo transactional-email API key
    EMAIL_FROM        = verified sender address (falls back to SMTP_EMAIL)

or:
  SMTP_EMAIL        = the Gmail address that sends the codes
  SMTP_APP_PASSWORD = a Google App Password (myaccount.google.com/apppasswords)
If not configured, is_configured() is False and the app skips OTP gracefully.
"""
import json
import os
import smtplib
from email.mime.text import MIMEText
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# Sending used to fail silently, which made "the code never arrived" impossible to
# diagnose. Keep the last failure so the UI can say what actually went wrong.
_LAST_ERROR = ""


def last_error() -> str:
    return _LAST_ERROR


def _secret(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        try:
            import streamlit as st
            value = st.secrets.get(name)
        except Exception:
            pass
    return (value or "").strip()


def _cfg():
    return _secret("SMTP_EMAIL"), _secret("SMTP_APP_PASSWORD")


def _api_cfg():
    return _secret("BREVO_API_KEY"), (_secret("EMAIL_FROM") or _secret("SMTP_EMAIL"))


def is_configured() -> bool:
    email, pw = _cfg()
    api_key, sender = _api_cfg()
    return bool((api_key and sender) or (email and pw))


def provider_status() -> dict:
    """Non-secret delivery configuration for the owner dashboard."""
    api_key, sender = _api_cfg()
    email, pw = _cfg()
    if api_key and sender:
        return {"ok": True, "provider": "Brevo HTTPS API", "detail": f"sender {sender}"}
    if email and pw:
        return {"ok": True, "provider": "Gmail SMTP fallback", "detail": f"sender {email}"}
    missing = []
    if not api_key:
        missing.append("BREVO_API_KEY")
    if not sender:
        missing.append("EMAIL_FROM")
    return {"ok": False, "provider": "none", "detail": f"missing {' and '.join(missing)}"}


def _send_brevo(to: str, subject: str, body: str, api_key: str, sender: str) -> None:
    payload = json.dumps({
        "sender": {"name": "French on the Fly", "email": sender},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": body,
    }).encode("utf-8")
    request = Request(
        "https://api.brevo.com/v3/smtp/email",
        data=payload,
        method="POST",
        headers={"accept": "application/json", "api-key": api_key,
                 "content-type": "application/json"},
    )
    with urlopen(request, timeout=8) as response:
        if response.status not in (200, 201, 202):
            raise RuntimeError(f"Brevo returned HTTP {response.status}")


def _send_smtp(to: str, message: MIMEText, email: str, pw: str) -> None:
    """Try Gmail SSL first, then STARTTLS for hosts that block port 465."""
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=6) as server:
            server.login(email, pw)
            server.sendmail(email, [to], message.as_string())
            return
    except (OSError, smtplib.SMTPConnectError):
        pass
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=6) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(email, pw)
        server.sendmail(email, [to], message.as_string())


def send(to: str, subject: str, body: str) -> bool:
    global _LAST_ERROR
    email, pw = _cfg()
    api_key, sender = _api_cfg()
    if not ((api_key and sender) or (email and pw)):
        _LAST_ERROR = ("Email delivery is not configured. Set BREVO_API_KEY + EMAIL_FROM "
                       "(recommended) or SMTP_EMAIL + SMTP_APP_PASSWORD.")
        return False
    if not to:
        _LAST_ERROR = "No recipient address."
        return False
    api_error = ""
    if api_key and sender:
        try:
            _send_brevo(to, subject, body, api_key, sender)
            _LAST_ERROR = ""
            return True
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            api_error = f"Brevo rejected the request (HTTP {exc.code}): {detail}"
        except URLError as exc:
            api_error = f"Could not reach Brevo's HTTPS API: {exc.reason}"
        except OSError as exc:
            api_error = f"Could not reach Brevo's HTTPS API: {exc}"
        except RuntimeError as exc:
            api_error = str(exc)
        if not (email and pw):
            _LAST_ERROR = api_error
            return False

    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = f"French on the Fly <{email}>"
        msg["To"] = to
        _send_smtp(to, msg, email, pw)
        _LAST_ERROR = ""
        return True
    except smtplib.SMTPAuthenticationError:
        smtp_error = ("Gmail rejected the login. The app password is wrong or was "
                      "revoked — generate a new one and update SMTP_APP_PASSWORD.")
    except smtplib.SMTPException as exc:
        smtp_error = f"SMTP error: {type(exc).__name__}: {exc}"
    except OSError as exc:
        smtp_error = f"Could not reach Gmail SMTP on ports 465 or 587: {exc}"
    _LAST_ERROR = f"{api_error}; SMTP fallback failed: {smtp_error}" if api_error else smtp_error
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
    from core.config import ACCESS_DAYS
    hello = f"Bonjour {name} !" if name else "Bonjour !"
    return send(
        to,
        f"Your French on the Fly {ACCESS_DAYS}-day access code 🎉",
        f"{hello}\n\nPayment confirmed — merci beaucoup !\n\n"
        f"Your personal unlock code is: {code}\n\n"
        "Open the app, go to Learn, and enter it on the access screen. That activates every "
        f"day of the curriculum for {ACCESS_DAYS} days.\n\n"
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
    to = _owner()
    if not to:
        return False
    body = (
        f"From : {user.get('display_name') or user.get('username')}\n"
        f"User : {user.get('username')}\n"
        f"Email: {user.get('email')}\n"
        f"Day  : {user.get('curriculum_day')}   Premium: {bool(user.get('premium'))}\n\n"
        f"{message}\n"
    )
    return send(to, f"Help request - {subject}", body)
