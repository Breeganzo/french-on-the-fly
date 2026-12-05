# 🇫🇷 French on the Fly

**Your daily French partner — from zero to real conversations.**

A French-learning companion built for people who want to *speak* French like they speak English — not recite textbook lines. Voice in, voice out: talk to your AI partner, get your pronunciation coached word by word, and follow a 9-month curriculum that goes from "Bonjour" to running a work meeting in Paris. Foundations and days 1-19 are free; a ₹199 pass unlocks the complete curriculum for 30 days.

**Live app:** [french-on-the-fly.onrender.com](https://french-on-the-fly.onrender.com/)

## ✨ What's inside

| | |
|---|---|
| 💬 **Talk** | A French partner (Henri 👨🏻 or Denise 👩🏻 — real neural voices) who chats with you by voice or text, corrects your mistakes gently or strictly (your choice), and roleplays 15 real-life scenarios: boulangerie, métro, work meetings, apéro with locals… |
| 🎙️ **Pronounce** | Record yourself → see every word graded 🟢🟡🔴 → get physical coaching: *"bon = 'boh~' — air through the nose, never say the N"* |
| 📖 **Learn** | 216 daily lessons across 9 months (A0 → B2): grammar that talks like a human, vocab with audio, dialogues voiced by male & female speakers |
| 🃏 **Drills** | Spaced-repetition flashcards (SM-2), conjugation sprints, listening drills, the French number gauntlet |
| 🗣️ **Street French** | The French they *actually* speak: "chais pas", "du coup", verlan, slang, regional accents — so real France doesn't sound like static |
| 📊 **Progress** | Streaks, study-time charts, pronunciation trend, weekly report card with a personalized focus plan, export/import |
| 🏆 **Achievements** | 15 badges — streaks, vocabulary milestones, pronunciation mastery, curriculum progress |
| 🌱 **Foundation Lab** | Alphabet, sound map, sentence building, conjugation, connectors and natural reactions before day 1 |
| 🎟️ **30-day pass** | Days 1-19 and Foundation Lab are free; ₹199 activates the complete curriculum for 30 days with no automatic charge |
| 🌙 **Dark mode** | Deep-navy night theme, toggle in Settings |

## 🧱 Stack

- **UI**: Streamlit
- **AI brain**: Groq-hosted open models — conversation, corrections, coaching
- **Ears**: Groq Whisper (free) — transcribes your French
- **Voices**: Microsoft Edge neural voices via edge-tts (free, no key) — 2 male + 2 female French voices
- **Database**: Turso/libSQL in production; SQLite for local development
- **Email**: Brevo HTTPS API in production, with Gmail SMTP fallback
- **Hosting**: Render Docker web service

## 🚀 Run locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export GROQ_API_KEY=gsk_...   # free key from console.groq.com
.venv/bin/streamlit run app.py
```

Voices and lessons work with **no key at all**; the Groq key (free) unlocks conversation, transcription and coaching.

## ☁️ Deploy

Render deploys the `main` branch automatically from `render.yaml`. Production
secrets belong in Render environment variables, never in Git. Full guide:
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## 📚 Docs

- [User guide](docs/USER_GUIDE.md) — how to use the app & the daily routine
- [Curriculum](docs/CURRICULUM.md) — the full 9-month plan
- [Architecture](docs/ARCHITECTURE.md) — how it's built
- [Deployment](docs/DEPLOYMENT.md) — hosting step by step

## ⚖️ Honest limits

- Pronunciation analysis is Whisper-based: superb directional coaching, not a phonetics lab.
- The free Render service sleeps when idle; the first visit may need to wake it.
- Groq's free tier has daily limits — plenty for a few daily learners; heavy users add their own free key in Settings.
- The launch payment flow uses manual UPI verification. Automated recurring billing is a later product phase.

Bon courage — et surtout, parle tous les jours ! 🥐
