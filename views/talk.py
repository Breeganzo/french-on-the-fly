"""Talk — your French partner. Voice or text in, French voice out."""
import time

import streamlit as st

from core import db, llm, stt, tts, ui
from core.config import VOICES

user = st.session_state["user"]

st.title("💬 Talk with your French partner")

# ---------------- setup bar ----------------
from core.content import scenarios

col1, col2, col3 = st.columns([1.1, 1.6, 1.3])
with col1:
    persona = ui.voice_picker(user, key="talk_voice")
with col2:
    scen_list = scenarios()
    scen_names = ["🗨️ Free chat"] + [f"{s['emoji']} {s['title']}" for s in scen_list]
    scen_pick = st.selectbox("Mode", scen_names, key="talk_scen")
with col3:
    intensity = st.slider("Correction intensity", 0, 10, 5, key="talk_intensity",
                          help="0 = pure immersion, 10 = strict tutor")

scenario_desc = None
if scen_pick != "🗨️ Free chat":
    s = scen_list[scen_names.index(scen_pick) - 1]
    scenario_desc = s["description"]
    st.info(f"**{s['emoji']} {s['title']}** — {s['setup_en']}", icon="🎭")

# reset conversation when persona/scenario changes
convo_key = f"{persona}|{scen_pick}"
if st.session_state.get("talk_key") != convo_key:
    st.session_state.talk_key = convo_key
    st.session_state.talk_history = []      # [{'role','content'}] fr text only
    st.session_state.talk_rich = []         # rendered turns with translations etc.
    st.session_state.talk_summary = ""
    st.session_state.talk_started = time.time()

if not ui.require_groq_banner():
    st.stop()

# ---------------- opening line ----------------
if not st.session_state.talk_rich:
    opening = {
        "fr": f"Salut {user['display_name']} ! Ça me fait plaisir de te voir. Quoi de neuf aujourd'hui ?",
        "en": f"Hi {user['display_name']}! Great to see you. What's new today?",
        "corrections": [], "new_words": [],
    }
    if scenario_desc:
        first = llm.partner_reply(user["display_name"], persona, user["level"],
                                  intensity, [{"role": "user", "content": "(Le/la client(e) arrive. Commence la scène.)"}],
                                  "", scenario_desc)
        if isinstance(first, dict) and first.get("fr"):
            opening = first
    st.session_state.talk_rich.append({"who": "ai", **opening})
    st.session_state.talk_history.append({"role": "assistant", "content": opening["fr"]})

# ---------------- render conversation ----------------
for i, turn in enumerate(st.session_state.talk_rich):
    if turn["who"] == "ai":
        st.markdown(
            f'<div class="fof-bubble-meta">{VOICES[persona]["emoji"]} {persona}</div>'
            f'<div class="fof-bubble-ai">{turn["fr"]}</div>',
            unsafe_allow_html=True,
        )
        cols = st.columns([1, 1, 4])
        if i == len(st.session_state.talk_rich) - 1:  # audio for latest AI turn
            audio = tts.speak(turn["fr"], persona)
            if audio:
                st.audio(audio, format="audio/mp3")
        with st.expander("🇬🇧 Translation"):
            st.write(turn["en"])
    else:
        st.markdown(
            f'<div class="fof-bubble-meta" style="text-align:right">{user["display_name"]}</div>'
            f'<div class="fof-bubble-user">{turn["fr"]}</div>',
            unsafe_allow_html=True,
        )
        if turn.get("corrections"):
            with st.expander(f"✏️ {len(turn['corrections'])} correction(s)", expanded=intensity >= 7):
                for c in turn["corrections"]:
                    st.markdown(f"- ~~{c['you_said']}~~ → **{c['better']}** — {c['why']}")
        if turn.get("new_words"):
            wcols = st.columns(len(turn["new_words"]) + 2)
            for j, w in enumerate(turn["new_words"]):
                with wcols[j]:
                    if st.button(f"➕ {w['fr']}", key=f"nw_{i}_{j}", help=f"{w['en']} — add to flashcards"):
                        db.add_card(user["id"], w["fr"], w["en"], source="talk")
                        st.toast(f"Added « {w['fr']} » to your deck ! 🃏")

st.divider()

# ---------------- input: voice or text ----------------
in_voice, in_text = st.tabs(["🎤 Speak", "⌨️ Type"])

user_msg = None
with in_voice:
    audio_in = st.audio_input("Say it in French — Whisper will transcribe you",
                              key=f"talk_mic_{len(st.session_state.talk_rich)}")
    if audio_in is not None:
        with st.spinner("Transcribing your French..."):
            res = stt.transcribe(audio_in.getvalue())
        if res.get("error"):
            st.error("Transcription failed — check your Groq key in Settings." if res["error"] == "no_key"
                     else f"Transcription error: {res['error']}")
        elif not res["text"]:
            st.warning("I couldn't hear any speech — try again a bit louder.")
        else:
            st.markdown(f"**You said:** _{res['text']}_")
            if st.button("Send ➤", type="primary", key="send_voice"):
                user_msg = res["text"]

with in_text:
    typed = st.chat_input("Écris en français... (or English if stuck)")
    if typed:
        user_msg = typed

# ---------------- handle a new message ----------------
if user_msg:
    st.session_state.talk_history.append({"role": "user", "content": user_msg})
    with st.spinner(f"{persona} réfléchit..."):
        reply = llm.partner_reply(
            user["display_name"], persona, user["level"], intensity,
            st.session_state.talk_history, st.session_state.talk_summary, scenario_desc,
        )
    if not isinstance(reply, dict) or reply.get("error") or not reply.get("fr"):
        st.error("The partner had a hiccup — try sending again.")
        st.session_state.talk_history.pop()
    else:
        st.session_state.talk_rich.append({
            "who": "user", "fr": user_msg,
            "corrections": reply.get("corrections", []),
            "new_words": reply.get("new_words", []),
        })
        st.session_state.talk_rich.append({"who": "ai", "fr": reply["fr"], "en": reply.get("en", "")})
        st.session_state.talk_history.append({"role": "assistant", "content": reply["fr"]})

        # roll old turns into a summary to keep tokens low
        if len(st.session_state.talk_history) > llm.MAX_VERBATIM_TURNS * 2 + 6:
            old = st.session_state.talk_history[: -llm.MAX_VERBATIM_TURNS * 2]
            st.session_state.talk_summary = llm.summarize_history(old, st.session_state.talk_summary)
            st.session_state.talk_history = st.session_state.talk_history[-llm.MAX_VERBATIM_TURNS * 2:]

        db.log_activity(user["id"], "talk", minutes=1.5, detail=scen_pick)
        st.rerun()

# ---------------- sidebar helpers ----------------
with st.sidebar:
    st.subheader("🆘 Quick help")
    q = st.text_input("Ask about a word or grammar", key="talk_help_q",
                      placeholder="how do I say 'I would like'?")
    if q:
        st.info(llm.quick_hint(q, user["level"]))
    st.caption(f"Conversation turns: {len(st.session_state.talk_rich)}")
    if st.button("🔄 New conversation"):
        st.session_state.talk_key = None
        st.rerun()
