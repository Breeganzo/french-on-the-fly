# 🇫🇷 French on the Fly

**Your daily French partner — from zero to real conversations.**

A free, beautiful French-learning companion built for people who want to *speak* French like they speak English — not recite textbook lines. Voice in, voice out: talk to your AI partner, get your pronunciation coached word by word, and follow a 9-month curriculum that goes from "Bonjour" to running a work meeting in Paris.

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
| 🧭 **Placement test** | 16-question adaptive quiz that places experienced learners at the right curriculum day |
| 🌙 **Dark mode** | Deep-navy night theme, toggle in Settings |

## 🆓 100% free stack

- **UI**: Streamlit
- **AI brain**: Groq free tier (Llama 3.3 70B) — conversation, corrections, coaching
- **Ears**: Groq Whisper (free) — transcribes your French
- **Voices**: Microsoft Edge neural voices via edge-tts (free, no key) — 2 male + 2 female French voices
- **Database**: SQLite (accounts, progress, flashcards)
- **Hosting**: Hugging Face Spaces free tier — use it from your phone

## 🚀 Run locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export GROQ_API_KEY=gsk_...   # free key from console.groq.com
.venv/bin/streamlit run app.py
```

Voices and lessons work with **no key at all**; the Groq key (free) unlocks conversation, transcription and coaching.

## ☁️ Deploy to Hugging Face Spaces (no GitHub)

```bash
.venv/bin/python scripts/deploy_hf.py --token hf_xxx --space yourname/french-on-the-fly
```

Then add `GROQ_API_KEY` as a secret in the Space settings. Full guide: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## 📚 Docs

- [User guide](docs/USER_GUIDE.md) — how to use the app & the daily routine
- [Curriculum](docs/CURRICULUM.md) — the full 9-month plan
- [Architecture](docs/ARCHITECTURE.md) — how it's built
- [Deployment](docs/DEPLOYMENT.md) — hosting step by step

## ⚖️ Honest limits

- Pronunciation analysis is Whisper-based: superb directional coaching, not a phonetics lab.
- The free Space sleeps after ~48h idle (first visit wakes it in ~1 min).
- Groq's free tier has daily limits — plenty for a few daily learners; heavy users add their own free key in Settings.

Bon courage — et surtout, parle tous les jours ! 🥐
