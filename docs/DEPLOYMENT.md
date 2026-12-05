# Deployment — Render

The production app runs as a public Docker web service on Render from the GitHub
`main` branch. `render.yaml` is the deployment source of truth.

## One-time setup (both accounts are free)

### 1. Groq — the AI brain
1. Go to https://console.groq.com and sign up (Google login works).
2. Open **API Keys** → **Create API Key** → copy the `gsk_...` value.

### 2. Brevo — transactional email over HTTPS
1. Create a free Brevo account and verify the address used in `EMAIL_FROM`.
2. Create an API key under SMTP & API → API Keys.

## Deploy

Open https://dashboard.render.com/select-repo?type=blueprint and select
`Breeganzo/french-on-the-fly`. Render reads `render.yaml`, creates a free public
Docker service, and redeploys after each push to `main`.

Enter these values when Render requests the non-synced environment variables:

| Secret | Value | Required |
|---|---|---|
| `GROQ_API_KEY` | your `gsk_...` key | ✅ yes — powers conversation & transcription |
| `TURSO_DATABASE_URL` | `libsql://...` database URL | ✅ yes — durable user data |
| `TURSO_AUTH_TOKEN` | Turso database token | ✅ yes |
| `BREVO_API_KEY` | Brevo transactional API key | recommended — hosted email |
| `EMAIL_FROM` | sender verified in Brevo | pairs with BREVO_API_KEY |
| `SMTP_EMAIL` | Gmail sender | optional local/fallback delivery |
| `SMTP_APP_PASSWORD` | Gmail App Password | pairs with SMTP_EMAIL |
| `FOF_ADMIN` | private owner email | owner dashboard and support destination |
| `UPI_VPA` | payment VPA | shown only at checkout because learners must know where to pay |
| `UPI_PAYEE_NAME` | payment display name | use `French on the Fly` rather than a personal name |
| `FOF_APP_URL` | public Render URL | PWA/share links; supplied by render.yaml |

HTTPS delivery is recommended because hosted platforms can block SMTP ports. Without an email
provider, password login and password-based account creation remain available.

The app redeploys automatically after each push to `main` and lives at
`https://french-on-the-fly.onrender.com/` when the service name is available.

**📱 Phone tip:** open that URL in your phone browser and "Add to Home Screen" — it behaves like an app, mic included.

## Updating the app

Push the verified change to `main`; Streamlit rebuilds automatically.

## Rate limits (free tiers, as of 2026)

- **Groq**: generous daily request limits per model — comfortably enough for 1–3 people doing 3–4 h/day. If you share the app widely, tell heavy users to paste their own free key in ⚙️ Settings (it overrides the shared key for their session).
- **edge-tts**: no key, no practical limit for personal use; audio is disk-cached anyway.
- **Render free web service**: sleeps when idle; the first visit may need to wake it.

## Running locally instead

```bash
export GROQ_API_KEY=gsk_...
.venv/bin/streamlit run app.py
```

Local data lives in `data/frenchonthefly.db`.
