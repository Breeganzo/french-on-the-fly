# Deployment — Streamlit Community Cloud

The production app runs on Streamlit Community Cloud from the GitHub `main` branch.

## One-time setup (both accounts are free)

### 1. Groq — the AI brain
1. Go to https://console.groq.com and sign up (Google login works).
2. Open **API Keys** → **Create API Key** → copy the `gsk_...` value.

### 2. Brevo — transactional email over HTTPS
1. Create a free Brevo account and verify the address used in `EMAIL_FROM`.
2. Create an API key under SMTP & API → API Keys.

## Deploy

Connect `Breeganzo/french-on-the-fly`, branch `main`, entry point `app.py` at
https://share.streamlit.io. In the app settings, set visibility to **Public**;
otherwise visitors are redirected to Streamlit's sign-in page before this app loads.

Add these under App settings → Secrets:

| Secret | Value | Required |
|---|---|---|
| `GROQ_API_KEY` | your `gsk_...` key | ✅ yes — powers conversation & transcription |
| `TURSO_DATABASE_URL` | `libsql://...` database URL | ✅ yes — durable user data |
| `TURSO_AUTH_TOKEN` | Turso database token | ✅ yes |
| `BREVO_API_KEY` | Brevo transactional API key | recommended — hosted email |
| `EMAIL_FROM` | sender verified in Brevo | pairs with BREVO_API_KEY |
| `SMTP_EMAIL` | Gmail sender | optional local/fallback delivery |
| `SMTP_APP_PASSWORD` | Gmail App Password | pairs with SMTP_EMAIL |
| `FOF_ADMIN` | owner email | owner dashboard access |

HTTPS delivery is recommended because hosted platforms can block SMTP ports. Without an email
provider, password login and password-based account creation remain available.

The app redeploys automatically after each push to `main` and lives at
`https://french-on-the-fly.streamlit.app/`.

**📱 Phone tip:** open that URL in your phone browser and "Add to Home Screen" — it behaves like an app, mic included.

## Updating the app

Push the verified change to `main`; Streamlit rebuilds automatically.

## Rate limits (free tiers, as of 2026)

- **Groq**: generous daily request limits per model — comfortably enough for 1–3 people doing 3–4 h/day. If you share the app widely, tell heavy users to paste their own free key in ⚙️ Settings (it overrides the shared key for their session).
- **edge-tts**: no key, no practical limit for personal use; audio is disk-cached anyway.
- **Streamlit Community Cloud**: free apps sleep when idle; the first visit wakes the app.

## Running locally instead

```bash
export GROQ_API_KEY=gsk_...
.venv/bin/streamlit run app.py
```

Local data lives in `data/frenchonthefly.db`.
