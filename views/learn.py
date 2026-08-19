"""Learn — the daily curriculum lesson."""
import streamlit as st

from core import db, ui
from core.content import curriculum_index, lesson_by_day, month as month_data

user = st.session_state["user"]

ui.back_home()
st.title("📖 Learn")

idx = curriculum_index()
if not idx:
    st.error("Curriculum content not built yet — run scripts/build_curriculum.py")
    st.stop()

last_day = max(m["last_day"] for m in idx)
done = db.completed_lessons(user["id"])

# ---- day picker: default to user's current day, or a shared ?day= deep link ----
default_day = int(user["curriculum_day"])
shared = st.query_params.get("day")
if shared and shared.isdigit() and 1 <= int(shared) <= last_day:
    default_day = int(shared)

col1, col2 = st.columns([3, 1])
with col1:
    day = st.number_input("Curriculum day", 1, last_day, default_day,
                          help="6 lessons per week — your pace, your rhythm.")
with col2:
    st.metric("Lessons done", f"{len(done)} / {last_day}")

meta, lesson = lesson_by_day(int(day))
if not lesson:
    st.warning("No lesson for that day yet.")
    st.stop()

voice = user.get("voice_pref", "Henri")

# ---- lesson header ----
kind_icons = {"new": "🌱", "dialogue": "🎭", "drill": "🏋️", "scenario": "🎬", "review": "🔁"}
st.markdown(
    f'<span class="fof-badge">{lesson["cefr"]}</span> &nbsp; '
    f'**Week {lesson["week"]} · Day {lesson["day"]}** &nbsp;·&nbsp; {kind_icons.get(lesson["kind"], "📖")} '
    f'{lesson["kind"].capitalize()} day',
    unsafe_allow_html=True,
)
st.header(lesson["title"])
ui.card("🎯 Today's mission", lesson.get("mission", ""), accent="gold")

# ---- grammar ----
if lesson.get("grammar"):
    g = lesson["grammar"]
    with st.container(border=True):
        st.subheader(f"🧠 Grammar: {g['title']}")
        st.write(g["explain"])
        for i, ex in enumerate(g.get("examples", [])):
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{ex['fr']}**  \n_{ex['en']}_")
            with c2:
                ui.play_audio(ex["fr"], voice, key=f"gex_{lesson['id']}_{i}", label="🔊")

# ---- vocab ----
if lesson.get("vocab"):
    with st.container(border=True):
        st.subheader("📚 Vocabulary")
        add_all = st.button("➕ Add all to flashcards", key=f"addall_{lesson['id']}")
        for i, v in enumerate(lesson["vocab"]):
            c1, c2, c3 = st.columns([3, 2, 1])
            c1.markdown(f"**{v['fr']}**")
            c2.markdown(f"_{v['en']}_")
            with c3:
                ui.play_audio(v["fr"], voice, key=f"v_{lesson['id']}_{i}", label="🔊")
            if add_all:
                db.add_card(user["id"], v["fr"], v["en"], source=lesson["id"])
        if add_all:
            st.toast(f"Added {len(lesson['vocab'])} words to your deck 🃏")

# ---- phrases ----
if lesson.get("phrases"):
    with st.container(border=True):
        st.subheader("💬 Phrases to memorize whole")
        for i, p in enumerate(lesson["phrases"]):
            c1, c2 = st.columns([5, 1])
            c1.markdown(f"**{p['fr']}**  \n_{p['en']}_")
            with c2:
                ui.play_audio(p["fr"], voice, key=f"p_{lesson['id']}_{i}", label="🔊")

# ---- dialogue ----
if lesson.get("dialogue"):
    d = lesson["dialogue"]
    with st.container(border=True):
        st.subheader(f"🎭 Dialogue: {d['title']}")
        st.caption("Listen line by line, then shadow: speak along with the voice, copying the rhythm. "
                   "Male/female voices alternate by speaker.")
        speakers = list(dict.fromkeys(l["who"] for l in d["lines"]))
        voice_map = {}
        males = ["Henri", "Rémy"]
        females = ["Denise", "Vivienne"]
        for si, sp in enumerate(speakers):
            voice_map[sp] = (males + females)[si % 4] if si % 2 == 0 else (females + males)[si % 4]
        show_en = st.toggle("Show translations", value=True, key=f"den_{lesson['id']}")
        for i, line in enumerate(d["lines"]):
            c1, c2 = st.columns([5, 1])
            en = f"<div class='en'>{line['en']}</div>" if show_en else ""
            c1.markdown(
                f"<div class='fof-line'><span class='who'>{line['who']}</span>"
                f"<span><span class='fr'>{line['fr']}</span>{en}</span></div>",
                unsafe_allow_html=True,
            )
            with c2:
                ui.play_audio(line["fr"], voice_map[line["who"]], key=f"d_{lesson['id']}_{i}", label="🔊")

# ---- culture ----
if lesson.get("culture"):
    ui.card("🧀 Culture corner", lesson["culture"], accent="red")

# ---- checkpoint ----
if lesson.get("checkpoint"):
    ui.card("🏁 CHECKPOINT", lesson["checkpoint"], accent="green",
            sub="Do this in the Talk page — it's your level-up test.")

# ---- share this lesson (clean link — no personal token) ----
with st.expander("📤 Share this lesson"):
    share_url = f"https://french-on-the-fly.streamlit.app/learn?day={int(day)}"
    st.code(share_url, language=None)
    st.caption("Anyone opening this link will be asked to log in (or sign up free), "
               "then lands directly on this lesson. Copy the box above — don't share "
               "your browser address bar, it can contain your personal login token.")

# ---- completion ----
st.divider()
is_done = lesson["id"] in done
if is_done:
    st.success("✅ Lesson completed. Onwards!")
else:
    if st.button("✅ Mark lesson complete", type="primary", use_container_width=True):
        db.complete_lesson(user["id"], lesson["id"])
        db.log_activity(user["id"], "learn", minutes=45, detail=lesson["id"])
        if int(day) >= int(user["curriculum_day"]):
            db.update_user(user["id"], curriculum_day=int(day) + 1, level=lesson["cefr"].split("-")[-1])
        st.balloons()
        st.rerun()
