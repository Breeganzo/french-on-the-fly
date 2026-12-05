"""Learn — the daily curriculum lesson."""
import streamlit as st

from core import db, ui
from core.config import APP_URL
from core.content import curriculum_index, lesson_by_day, all_lessons, month as month_data

user = st.session_state["user"]

st.title("📖 Learn")

idx = curriculum_index()
if not idx:
    st.error("Curriculum content not built yet — run scripts/build_curriculum.py")
    st.stop()

last_day = max(m["last_day"] for m in idx)
done = db.completed_lessons(user["id"])
done_days = {db.lesson_day_of(lid) for lid in done}
lessons = sorted((l for l in all_lessons() if l.get("day")), key=lambda l: l["day"])
days = [l["day"] for l in lessons]
by_day = {l["day"]: l for l in lessons}


def day_status(d: int) -> str:
    """Dropdown icon for a day. Mirrors db.day_access so the list can never
    promise access the lesson page then refuses."""
    if d in done_days:
        return "✅"
    if d >= db.PREMIUM_FROM_DAY and not db.has_active_access(user):
        return "⭐"
    if d <= db.FREE_ROAM_DAYS or d <= int(user["curriculum_day"]) or (d - 1) in done_days:
        return "🔓"
    return "🔒"


# ---- day picker: defaults to your current day, a ?day= deep link always wins ----
if "day_pick" not in st.session_state:
    st.session_state.day_pick = int(user["curriculum_day"])
shared = st.query_params.get("day")
if shared and shared.isdigit() and st.session_state.get("day_link") != shared:
    st.session_state.day_link = shared
    if int(shared) in days:
        st.session_state.day_pick = int(shared)
if st.session_state.day_pick not in days:
    st.session_state.day_pick = days[0]

col1, col2 = st.columns([3, 1], vertical_alignment="bottom")
with col1:
    day = st.selectbox(
        f"Choose your day — {len(days)} in the whole course",
        days,
        key="day_pick",
        format_func=lambda d: f"{day_status(d)}  Day {d} · Week {by_day[d]['week']} — {by_day[d]['title']}",
        help="✅ completed · 🔓 open now · 🔒 finish the day before it first · ⭐ premium",
    )
with col2:
    st.metric("Lessons done", f"{len(done)} / {last_day}")
st.progress(len(done) / last_day if last_day else 0.0)

meta, lesson = lesson_by_day(int(day))
if not lesson:
    st.warning("No lesson for that day yet.")
    st.stop()

# ---- access control: free-roam days 1-5, then sequential; day 20+ is premium ----
access, reason = db.day_access(user, int(day), done)
if access == "locked":
    st.info(f"🔒 {reason}", icon="🔒")
    ui.card("How unlocking works",
            f"Days 1-{db.FREE_ROAM_DAYS} are open to explore. From day {db.FREE_ROAM_DAYS + 1}, "
            "finish a day (✅ Mark lesson complete) to unlock the next one. Your current day is "
            f"<b>day {user['curriculum_day']}</b> — pick it below.", accent="blue")
    if st.button(f"➡️ Go to my current day ({user['curriculum_day']})", type="primary"):
        st.session_state.day_pick = int(user["curriculum_day"])
        st.query_params.clear()
        st.rerun()
    st.stop()
elif access == "paywall":
    ui.paywall(user, last_day)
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

# ---- what's in this day + the completion control, before the lesson body ----
is_done = lesson["id"] in done


def complete_day_button(key: str):
    """Completing a day is what unlocks the next one, so the button has to be
    reachable without scrolling past the entire lesson first."""
    if st.button("✅ Mark day complete", type="primary",
                 use_container_width=True, key=key):
        db.complete_lesson(user["id"], lesson["id"])
        db.log_activity(user["id"], "learn", minutes=45, detail=lesson["id"])
        if int(day) >= int(user["curriculum_day"]):
            db.update_user(user["id"], curriculum_day=int(day) + 1,
                           level=lesson["cefr"].split("-")[-1])
        st.balloons()
        st.rerun()


bits = []
if lesson.get("grammar"):
    bits.append("🧠 1 grammar point")
if lesson.get("vocab"):
    bits.append(f"📚 {len(lesson['vocab'])} new words")
if lesson.get("phrases"):
    bits.append(f"💬 {len(lesson['phrases'])} phrases")
if lesson.get("dialogue"):
    bits.append(f"🎭 dialogue · {len(lesson['dialogue']['lines'])} lines")
if lesson.get("culture"):
    bits.append("🧀 culture corner")
if lesson.get("checkpoint"):
    bits.append("🏁 checkpoint")
n_due = len(db.due_cards(user["id"]))
bits.append(f"🃏 {n_due} cards due for review")

info_col, act_col = st.columns([3, 1], vertical_alignment="center")
with info_col:
    st.caption("In this day: " + " · ".join(bits))
with act_col:
    if is_done:
        st.success("✅ Done", icon="✅")
    else:
        complete_day_button(f"done_top_{lesson['id']}")

nxt = int(day) + 1
if not is_done and nxt in by_day:
    st.caption(f"🔒 Day {nxt} — *{by_day[nxt]['title']}* unlocks once you mark this day complete.")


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
    share_url = f"{APP_URL.rstrip('/')}/learn?day={int(day)}"
    st.code(share_url, language=None)
    st.caption("Anyone opening this link will be asked to log in (or sign up free), "
               "then lands directly on this lesson. Copy the box above — don't share "
               "your browser address bar, it can contain your personal login token.")

# ---- completion ----
st.divider()
if is_done:
    st.success("✅ Day completed. Onwards!")
    if nxt in by_day and st.button(f"➡️ Start day {nxt} — {by_day[nxt]['title']}",
                                   type="primary", use_container_width=True):
        st.session_state.day_pick = nxt
        st.query_params.clear()
        st.rerun()
else:
    complete_day_button(f"done_bottom_{lesson['id']}")
