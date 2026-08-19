"""Drills — SRS flashcards, conjugation sprints, listening & number drills."""
import random

import streamlit as st

from core import db, srs, stt, tts, ui
from core.pronunciation import normalize, strip_accents

user = st.session_state["user"]
voice = user.get("voice_pref", "Henri")

st.title("🃏 Drills")

counts = db.card_counts(user["id"])
c1, c2, c3 = st.columns(3)
ui.stat(c1, counts["due"], "cards due")
ui.stat(c2, counts["total"], "cards total")
ui.stat(c3, counts["learned"], "learned (3+ reps)")

tab_srs, tab_conj, tab_listen, tab_num = st.tabs(
    ["🃏 Flashcards", "⚡ Conjugation sprint", "👂 Listening", "🔢 Numbers"]
)

# ================= SRS flashcards =================
with tab_srs:
    if "srs_queue" not in st.session_state or st.button("🔄 Reload queue"):
        st.session_state.srs_queue = db.due_cards(user["id"])
        st.session_state.srs_reviewed = 0
        st.session_state.srs_show = False

    queue = st.session_state.srs_queue
    if not queue:
        st.success("🎉 Queue clear ! No cards due right now.")
        st.caption("Add cards from Learn lessons (➕ buttons) or during Talk conversations.")
        with st.expander("➕ Add a card manually"):
            f = st.text_input("French", key="mc_fr")
            b = st.text_input("English", key="mc_en")
            if st.button("Add card") and f and b:
                db.add_card(user["id"], f, b)
                st.toast("Added !")
    else:
        card = queue[0]
        st.progress(st.session_state.srs_reviewed / (st.session_state.srs_reviewed + len(queue)),
                    text=f"{len(queue)} to go")
        with st.container(border=True):
            st.markdown(f"### {card['front']}")
            ui.play_audio(card["front"], voice, key=f"srs_{card['id']}", label="🔊")
            if not st.session_state.srs_show:
                if st.button("Show answer", type="primary", use_container_width=True):
                    st.session_state.srs_show = True
                    st.rerun()
            else:
                st.markdown(f"**→ {card['back']}**")
                if card.get("note"):
                    st.caption(card["note"])
                b1, b2, b3, b4 = st.columns(4)
                marks = [("❌ Again", 0), ("😅 Hard", 1), ("✅ Good", 2), ("😎 Easy", 3)]
                for (label, q), col in zip(marks, (b1, b2, b3, b4)):
                    if col.button(label, use_container_width=True, key=f"q{q}_{card['id']}"):
                        srs.review(card, q)
                        st.session_state.srs_queue.pop(0)
                        if q == 0:  # failed — requeue at the back
                            st.session_state.srs_queue.append(dict(card, reps=0, interval=0))
                        st.session_state.srs_reviewed += 1
                        st.session_state.srs_show = False
                        if not st.session_state.srs_queue:
                            db.log_activity(user["id"], "drill",
                                            minutes=max(2, st.session_state.srs_reviewed * 0.3),
                                            detail="srs")
                        st.rerun()

# ================= conjugation sprint =================
CONJ = {
    "être (present)":  {"je": "suis", "tu": "es", "il/elle": "est", "nous": "sommes", "vous": "êtes", "ils/elles": "sont"},
    "avoir (present)": {"je": "ai", "tu": "as", "il/elle": "a", "nous": "avons", "vous": "avez", "ils/elles": "ont"},
    "aller (present)": {"je": "vais", "tu": "vas", "il/elle": "va", "nous": "allons", "vous": "allez", "ils/elles": "vont"},
    "faire (present)": {"je": "fais", "tu": "fais", "il/elle": "fait", "nous": "faisons", "vous": "faites", "ils/elles": "font"},
    "parler (present)": {"je": "parle", "tu": "parles", "il/elle": "parle", "nous": "parlons", "vous": "parlez", "ils/elles": "parlent"},
    "vouloir (present)": {"je": "veux", "tu": "veux", "il/elle": "veut", "nous": "voulons", "vous": "voulez", "ils/elles": "veulent"},
    "pouvoir (present)": {"je": "peux", "tu": "peux", "il/elle": "peut", "nous": "pouvons", "vous": "pouvez", "ils/elles": "peuvent"},
    "prendre (present)": {"je": "prends", "tu": "prends", "il/elle": "prend", "nous": "prenons", "vous": "prenez", "ils/elles": "prennent"},
    "avoir (passé composé, parler)": {"j'ai": "parlé", "tu as": "parlé", "il a": "parlé", "nous avons": "parlé", "vous avez": "parlé", "ils ont": "parlé"},
    "aller (futur)": {"je": "irai", "tu": "iras", "il/elle": "ira", "nous": "irons", "vous": "irez", "ils/elles": "iront"},
}

with tab_conj:
    verb = st.selectbox("Verb", list(CONJ), key="conj_verb")
    table = CONJ[verb]
    if st.session_state.get("conj_verb_active") != verb:
        st.session_state.conj_verb_active = verb
        st.session_state.conj_q = random.choice(list(table))
        st.session_state.conj_score = [0, 0]
    pron = st.session_state.conj_q
    sample_p, sample_v = next(iter(table.items()))
    st.info(
        f"Type **only the missing verb form** — not the pronoun.  \n"
        f"Example: for *{sample_p} ______* you would type **{sample_v}**.  \n"
        "Accents are optional, so *etes* is accepted for *êtes*.",
        icon="⌨️",
    )
    st.markdown(f"### {pron} ______")
    ans = st.text_input("Type the form", key=f"conj_ans_{pron}_{verb}",
                        placeholder=f"the form that follows “{pron}”")
    with st.expander("💡 Need a hint?"):
        target = table[pron]
        st.write(f"It starts with **{target[0]}** and has **{len(target)}** letters.")
    if ans:
        good = strip_accents(normalize(ans)) == strip_accents(normalize(table[pron]))
        st.session_state.conj_score[0] += int(good)
        st.session_state.conj_score[1] += 1
        if good:
            st.success(f"✅ {pron} {table[pron]}")
        else:
            st.error(f"❌ It's: {pron} **{table[pron]}**")
        ui.auto_audio(f"{pron.replace('il/elle', 'il').replace('ils/elles', 'ils')} {table[pron]}", voice)
        if st.button("Next ➤", key="conj_next"):
            st.session_state.conj_q = random.choice([p for p in table if p != pron] or list(table))
            st.rerun()
    s, t = st.session_state.conj_score
    if t:
        st.caption(f"Score: {s}/{t}")

# ================= listening drill =================
LISTEN_POOL = [
    "Je voudrais un café, s'il vous plaît.",
    "On se retrouve à midi devant la gare.",
    "Il fait très beau aujourd'hui.",
    "T'as passé un bon week-end ?",
    "Je commence le travail à neuf heures.",
    "C'est combien, le menu du jour ?",
    "Y'a beaucoup de monde ce soir.",
    "Du coup, on fait quoi demain ?",
    "J'ai raté mon train ce matin.",
    "Elle habite près du marché.",
    "Franchement, c'était génial.",
    "Il faut qu'on parte avant huit heures.",
]

with tab_listen:
    st.markdown("Listen **without reading**, then type (or say) what you heard.")
    st.caption("Type the whole French sentence as best you can — partial answers still "
               "score, and each word is colour-graded so you can see what you missed.")
    if "listen_target" not in st.session_state:
        st.session_state.listen_target = random.choice(LISTEN_POOL)
    lt = st.session_state.listen_target
    cc1, cc2, cc3 = st.columns([1, 1, 2])
    with cc1:
        ui.play_audio(lt, voice, key=f"lis_{hash(lt)}")
    with cc2:
        ui.play_audio(lt, voice, key=f"lis_slow_{hash(lt)}", slow=True)
    with cc3:
        if st.button("🎲 New sentence"):
            st.session_state.listen_target = random.choice([x for x in LISTEN_POOL if x != lt])
            st.rerun()
    guess = st.text_input("What did you hear?", key=f"lis_guess_{hash(lt)}")
    if guess:
        from core.pronunciation import word_diff, score_from_diff
        graded = word_diff(lt, guess)
        score = score_from_diff(graded)
        chips = "".join(f'<span class="fof-word {w["grade"]}">{w["word"]}</span>' for w in graded)
        st.markdown(chips, unsafe_allow_html=True)
        (st.success if score >= 80 else st.warning)(f"{score:.0f}% — target: **{lt}**")
        if score >= 60:
            db.log_activity(user["id"], "drill", minutes=1, detail="listening")

# ================= numbers drill =================
with tab_num:
    st.markdown("The French number gauntlet — hear it, type the digits.")
    st.caption("Press ▶ to hear a number, then type it using digits only — e.g. type "
               "`42`, not *quarante-deux*.")
    hard_mode = st.toggle("Hard mode (70-99, prices, phone pairs)", value=False)
    if st.button("🎲 New number") or "num_target" not in st.session_state:
        if hard_mode:
            n = random.choice([random.randint(70, 99), random.randint(170, 999)])
        else:
            n = random.randint(0, 69)
        st.session_state.num_target = n
    n = st.session_state.num_target
    ui.play_audio(str(n), voice, key=f"num_{n}")
    typed = st.text_input("Type the number in digits", key=f"num_in_{n}")
    if typed:
        if typed.strip() == str(n):
            st.success(f"✅ {n} !")
            db.log_activity(user["id"], "drill", minutes=0.5, detail="numbers")
        else:
            st.error(f"❌ It was {n}")
