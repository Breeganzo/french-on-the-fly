# Architecture

```
Browser (desktop / phone)
   │ HTTPS
   ▼
Streamlit app (app.py: auth gate → st.navigation)
   │
   ├── views/          one file per page (dashboard, learn, talk, pronounce,
   │                   drills, street, progress, settings)
   ├── core/
   │   ├── config.py   models, voices, paths, key resolution
   │   ├── db.py       SQLite: users (PBKDF2 passwords, avatar BLOB), tokens,
   │   │               activity, lesson_progress, srs_cards, pron_attempts
   │   │               + optional backup/restore to a private HF Dataset
   │   ├── llm.py      Groq chat — 70B for conversation/coaching (JSON mode),
   │   │               8B for summaries/hints; rolling-summary history
   │   ├── stt.py      Groq Whisper transcription (verbose mode for metrics)
   │   ├── tts.py      edge-tts synthesis → MP3, disk-cached by (text, voice, rate)
   │   ├── pronunciation.py  word-level alignment vs target (difflib, accent-
   │   │               forgiving) + WAV metrics (pace, pitch variation) in numpy
   │   ├── srs.py      SM-2 scheduling
   │   └── content.py  cached loaders for static JSON content
   └── content/        the token-free curriculum
       ├── curriculum/weeks/week01..36.json   (authored specs)
       ├── curriculum/month1..9.json + index.json  (generated: 216 lessons)
       ├── scenarios.json, street_french.json, minimal_pairs.json,
       └── phoneme_guide.json, pronounce_phrases.json
```

## Key design decisions

**Token efficiency.** All lesson/drill/reference content is static JSON — zero LLM cost to serve. The LLM runs only for: partner replies (70B, JSON mode, ≤500 tokens), pronunciation coaching (≤400), rolling summaries & hints (8B). Conversation history keeps the last 8 exchanges verbatim; older turns collapse into a 3-sentence summary produced by the 8B model.

**Pronunciation without a phonetics engine.** Whisper is the referee: badly pronounced words transcribe wrong. We align the transcription against the target with an accent-forgiving similarity, grade each word, extract pace (syllables/sec vs the 4–7 natural range) and pitch variation from the WAV (pure numpy — no heavy DSP deps), then let the 70B model translate that evidence into physical mouth instructions.

**Voices.** edge-tts calls Microsoft's free neural TTS endpoint. Synthesis is cached on disk by content hash, so repeated listening (the normal learning pattern) is instant and free. Slow mode is the same voice at −35% rate.

**Auth.** PBKDF2-HMAC-SHA256 (200k iterations, per-user salt). "Remember me" issues a random token (stored hashed, 30-day expiry) carried in the URL query param — good enough for a learning app, no external auth service. Avatars are center-cropped to 128px PNG blobs in SQLite.

**Persistence on free hosting.** HF free Spaces have ephemeral disk on rebuild. Two safety nets: (1) optional auto-backup of the SQLite file to a private HF Dataset (set `HF_TOKEN` + `FOF_BACKUP_REPO`), (2) user-facing JSON export/import on the Progress page.

**Curriculum pipeline.** Humans author 36 weekly specs; `scripts/build_curriculum.py` expands each into 6 daily lessons with a fixed pedagogy rhythm (new → new → dialogue → drill → scenario → review). Edit a week, re-run the script, done.
