"""Placement test — find your level, skip what you already know."""
import streamlit as st

from core import db, ui

user = st.session_state["user"]

ui.back_home()
st.title("🧭 Placement test")
st.markdown("Not a true beginner? **10 minutes, 16 questions** — we'll place you at the right "
            "point in the 9-month curriculum. Answer honestly: no dictionary, first instinct.")

# (question, options, correct_index) — 4 per level
QUESTIONS = {
    "A1": [
        ("« Bonjour, comment ______ ? »", ["ça va", "ça aller", "va ça", "allez ça"], 0),
        ("Je ______ indien, et toi ?", ["es", "suis", "est", "sont"], 1),
        ("« Un café, ______ »", ["merci beaucoup s'il", "s'il vous plaît", "au revoir", "de rien"], 1),
        ("Elle ______ 30 ans.", ["est", "as", "a", "ai"], 2),
    ],
    "A2": [
        ("Hier, j'______ au cinéma.", ["vais", "suis allé", "aller", "irai"], 1),
        ("« Tu veux du pain ? » — « Oui, j'______ veux bien. »", ["le", "en", "y", "la"], 1),
        ("Quand j'étais petit, je ______ au foot tous les jours.", ["joue", "ai joué", "jouais", "jouerai"], 2),
        ("Demain, on ______ nos amis à la gare.", ["retrouve", "va retrouver", "retrouvait", "retrouvé"], 1),
    ],
    "B1": [
        ("Il faut que tu ______ plus tôt demain.", ["viens", "viennes", "venir", "viendras"], 1),
        ("Si j'avais le temps, je ______ le tour de la France.", ["fais", "ferai", "ferais", "faisais"], 2),
        ("« T'as vu le match ? » — « ______, c'était un truc de ouf ! »", ["Tant pis", "N'importe quoi", "Carrément", "De rien"], 2),
        ("C'est le collègue ______ je t'ai parlé hier.", ["que", "qui", "dont", "où"], 2),
    ],
    "B2": [
        ("Il m'a dit qu'il ______ le rapport avant vendredi.", ["finira", "finirait", "finissait", "finisse"], 1),
        ("« Poser un lapin à quelqu'un », c'est...", ["offrir un cadeau", "ne pas venir à un rendez-vous", "raconter un mensonge", "faire la cuisine"], 1),
        ("______ les difficultés, le projet a été livré à temps.", ["Malgré", "Pourtant", "Cependant", "Tandis que"], 0),
        ("« Mouais, ça se défend... » exprime :", ["un accord enthousiaste", "un accord réticent", "un refus poli", "une question"], 1),
    ],
}

# placement by highest level passed (>= 3/4 correct)
PLACEMENT = {
    None: (1, "A0", "Perfect starting point — day 1, the very beginning. No shame, only croissants."),
    "A1": (49, "A1", "You have the survival basics — starting Month 3: past tense & real conversations."),
    "A2": (97, "A2", "Solid foundations — starting Month 5: future, workplace French, phone calls."),
    "B1": (145, "B1", "Strong intermediate — starting Month 7: nuance, negotiation, rich descriptions."),
    "B2": (193, "B2", "Impressive — starting Month 9: the fluency-polish phase. Allez !"),
}

with st.form("placement"):
    answers = {}
    qnum = 0
    for level, qs in QUESTIONS.items():
        st.subheader(f"Part {list(QUESTIONS).index(level) + 1}")
        for q, opts, correct in qs:
            qnum += 1
            answers[(level, q)] = (st.radio(f"**{qnum}. {q}**", opts, index=None,
                                            key=f"pl_{level}_{qnum}"), correct, opts)
    submitted = st.form_submit_button("📋 Get my placement", type="primary",
                                      use_container_width=True)

if submitted:
    scores = {}
    for (level, _q), (picked, correct, opts) in answers.items():
        scores.setdefault(level, [0, 0])
        scores[level][1] += 1
        if picked is not None and opts.index(picked) == correct:
            scores[level][0] += 1

    passed = None
    for level in ["A1", "A2", "B1", "B2"]:
        ok, total = scores[level]
        if ok >= 3:
            passed = level
        else:
            break  # levels build on each other — stop at the first failed level

    day, cefr, verdict = PLACEMENT[passed]
    st.divider()
    cols = st.columns(4)
    for i, level in enumerate(["A1", "A2", "B1", "B2"]):
        ok, total = scores[level]
        ui.stat(cols[i], f"{ok}/{total}", level)

    ui.card(f"🧭 Your placement: {cefr} — curriculum day {day}", verdict, accent="gold")

    if st.button(f"✅ Place me at day {day}", type="primary", use_container_width=True):
        db.update_user(user["id"], curriculum_day=day, level=cefr)
        st.session_state["user"] = db.get_user(user["id"])
        st.success(f"Done ! Your Learn page now starts at day {day}. Bonne route !")
        st.balloons()

st.caption("You can retake this anytime — it only moves your starting point, never deletes progress.")
