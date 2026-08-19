"""Pronounce — the Pronunciation Studio: listen → record → get coached."""
import random

import streamlit as st

from core import db, llm, pronunciation, stt, tts, ui
from core.content import pronounce_phrases, phoneme_guide, minimal_pairs

user = st.session_state["user"]

ui.back_home()
st.title("🎙️ Pronunciation Studio")

tab_practice, tab_pairs, tab_sounds = st.tabs(
    ["🎯 Phrase practice", "👂 Minimal pairs", "📚 Sound guide"]
)

# ================= phrase practice =================
with tab_practice:
    voice = ui.voice_picker(user, key="pron_voice")

    phrases = pronounce_phrases()
    levels = sorted({p["level"] for p in phrases})
    lvl = st.select_slider("Difficulty", levels,
                           value=user["level"] if user["level"] in levels else levels[0])
    pool = [p for p in phrases if p["level"] == lvl]

    if "pron_phrase" not in st.session_state or st.session_state.get("pron_lvl") != lvl:
        st.session_state.pron_phrase = random.choice(pool)
        st.session_state.pron_lvl = lvl
        st.session_state.pron_attempts = []

    p = st.session_state.pron_phrase
    colA, colB = st.columns([3, 1])
    with colA:
        ui.card(
            f"« {p['fr']} »",
            f"<div class='sub'>{p['en']}</div>"
            + (f"<div class='sub'>💡 {p['focus']}</div>" if p.get("focus") else ""),
            accent="gold",
        )
    with colB:
        if st.button("🎲 New phrase", use_container_width=True):
            st.session_state.pron_phrase = random.choice([x for x in pool if x != p] or pool)
            st.session_state.pron_attempts = []
            st.rerun()

    c1, c2, _ = st.columns([1, 1, 3])
    with c1:
        ui.play_audio(p["fr"], voice, key="pron_normal")
    with c2:
        ui.play_audio(p["fr"], voice, key="pron_slow", slow=True)

    st.markdown("#### Your turn — record yourself:")
    rec = st.audio_input("🎤 Speak the phrase", key=f"pron_rec_{p['fr']}_{len(st.session_state.pron_attempts)}")

    if rec is not None and ui.require_groq_banner():
        wav = rec.getvalue()
        with st.spinner("Analyzing your pronunciation..."):
            heard = stt.transcribe(wav, verbose=True)
            if heard.get("error"):
                st.error(f"Transcription failed: {heard['error']}")
                st.stop()
            result = pronunciation.analyze(p["fr"], heard["text"], wav)
            coach = llm.pronunciation_coach(p["fr"], heard["text"], result["metrics"])

        score = coach.get("score", result["score"]) if isinstance(coach, dict) else result["score"]

        # word chips
        chips = "".join(
            f'<span class="fof-word {w["grade"]}">{w["word"]}</span>' for w in result["words"]
        )
        st.markdown(chips, unsafe_allow_html=True)
        st.caption("🟢 clear · 🟡 close — sharpen it · 🔴 not recognized")

        sc1, sc2, sc3 = st.columns(3)
        ui.stat(sc1, f"{score:.0f}", "score / 100")
        m = result["metrics"]
        ui.stat(sc2, m.get("syllables_per_s", "—"), "syllables / sec")
        ui.stat(sc3, m.get("pitch_variation", "—"), "intonation liveliness")

        st.markdown(f"**Whisper heard:** _{heard['text'] or '(nothing)'}_")

        if isinstance(coach, dict) and not coach.get("error"):
            st.success(f"**{coach.get('verdict', '')}**")
            for issue in coach.get("issues", []):
                ui.card(
                    f"🔧 {issue.get('word', '')}",
                    f"You said: <i>{issue.get('you_said', '?')}</i><br/>👄 {issue.get('tip', '')}",
                    accent="red",
                )
            if coach.get("say_it"):
                ui.card("🗣️ Say it this way", f"<b>{coach['say_it']}</b>", accent="green",
                        sub="CAPS = stressed syllable · ~ = nasal vowel (air through the nose)")

        st.session_state.pron_attempts.append(score)
        db.log_pron(user["id"], p["fr"], heard["text"], score,
                    coach.get("verdict", "") if isinstance(coach, dict) else "")
        db.log_activity(user["id"], "pronounce", minutes=1)

        if len(st.session_state.pron_attempts) > 1:
            hist = " → ".join(f"{s:.0f}" for s in st.session_state.pron_attempts)
            st.caption(f"📈 Attempts this phrase: {hist}")
        if score >= 85:
            st.balloons()

# ================= minimal pairs =================
with tab_pairs:
    st.markdown("Train your ear: these pairs sound almost identical to English ears — "
                "but change the meaning completely.")
    voice2 = st.session_state.get("pron_voice", "Henri")
    for i, pair in enumerate(minimal_pairs()):
        with st.container(border=True):
            c1, c2, c3 = st.columns([2, 2, 3])
            with c1:
                st.markdown(f"**{pair['a']}** — _{pair['a_en']}_")
                ui.play_audio(pair["a"], voice2, key=f"mpa_{i}")
            with c2:
                st.markdown(f"**{pair['b']}** — _{pair['b_en']}_")
                ui.play_audio(pair["b"], voice2, key=f"mpb_{i}")
            with c3:
                st.caption(f"🎯 {pair['tip']}")

# ================= sound guide =================
with tab_sounds:
    st.markdown("The sounds that make or break a French accent — with physical instructions.")
    voice3 = st.session_state.get("pron_voice", "Henri")
    for i, s in enumerate(phoneme_guide()):
        with st.expander(f"{s['symbol']}  —  {s['name']}"):
            st.markdown(f"**How:** {s['how']}")
            st.markdown(f"**Examples:** {', '.join(s['examples'])}")
            ui.play_audio(", ".join(s["examples"]), voice3, key=f"pg_{i}")
            if s.get("trap"):
                st.warning(f"⚠️ English-speaker trap: {s['trap']}")
