# Deployment — Hugging Face Spaces (free, no GitHub)

The app runs on Hugging Face's free CPU tier and is uploaded directly with a script — no git, no GitHub.

## One-time setup (both accounts are free)

### 1. Groq — the AI brain
1. Go to https://console.groq.com and sign up (Google login works).
2. Open **API Keys** → **Create API Key** → copy the `gsk_...` value.

### 2. Hugging Face — the host
1. Go to https://huggingface.co/join and sign up.
2. Open https://huggingface.co/settings/tokens → **New token** → type **Write** → copy the `hf_...` value.

## Deploy

From the project folder:

```bash
.venv/bin/python scripts/deploy_hf.py --token hf_xxx --space YOURNAME/french-on-the-fly
```

(`YOURNAME` = your HF username. Add `--private` if you don't want it publicly listed.)

Then, on the Space page → **Settings** → **Variables and secrets**:

| Secret | Value | Required |
|---|---|---|
| `GROQ_API_KEY` | your `gsk_...` key | ✅ yes — powers conversation & transcription |
| `HF_TOKEN` | your `hf_...` write token | optional — enables DB backup |
| `FOF_BACKUP_REPO` | `YOURNAME/fof-backup` | optional — private dataset for the DB backup (create it once at huggingface.co/new-dataset, type **Dataset**, visibility **Private**) |
| `SMTP_EMAIL` | a Gmail address | optional — enables login OTP emails |
| `SMTP_APP_PASSWORD` | a Google App Password | optional — pairs with SMTP_EMAIL |

**Login OTP setup (recommended for a public app):** with the two SMTP secrets set, every
password login from a new device requires a 6-digit code emailed to the account's address
(10-minute expiry, 5 attempts, resend button). Trusted "remember me" devices skip it.
To get an app password: enable 2-Step Verification on the Google account, then create one at
https://myaccount.google.com/apppasswords (16 characters, paste without spaces). Gmail's free
limit (~500 emails/day) is far more than login codes will ever need. Without these secrets the
app simply logs in with password only.

The Space rebuilds automatically (~2 min). Your app lives at:
`https://huggingface.co/spaces/YOURNAME/french-on-the-fly`

**📱 Phone tip:** open that URL in your phone browser and "Add to Home Screen" — it behaves like an app, mic included.

## Updating the app

Re-run the same deploy command — it uploads changes and the Space restarts.

## Rate limits (free tiers, as of 2026)

- **Groq**: generous daily request limits per model — comfortably enough for 1–3 people doing 3–4 h/day. If you share the app widely, tell heavy users to paste their own free key in ⚙️ Settings (it overrides the shared key for their session).
- **edge-tts**: no key, no practical limit for personal use; audio is disk-cached anyway.
- **HF free Space**: 2 vCPU / 16 GB, sleeps after ~48 h idle, wakes on first visit (~1 min).

## Running locally instead

```bash
export GROQ_API_KEY=gsk_...
.venv/bin/streamlit run app.py
```

Local data lives in `data/frenchonthefly.db`.
