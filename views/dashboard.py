"""Dashboard — streak, level, today's mission, quick stats."""
from datetime import date

import streamlit as st

from core import db, pwa, ui
from core.config import DAILY_BLOCKS
from core.content import curriculum_index, lesson_by_day

user = st.session_state["user"]


def _lesson_day(lesson_id: str) -> int:
    """Lesson id 'w07d3' -> absolute curriculum day."""
    try:
        return (int(lesson_id[1:3]) - 1) * 6 + int(lesson_id[4])
    except Exception:
        return -1


st.title(f"Bonjour, {user['display_name']} ! 👋")

# ---- stats row ----
s = db.streak(user["id"])
counts = db.card_counts(user["id"])
done = db.completed_lessons(user["id"])
idx = curriculum_index()
total_lessons = max((m["last_day"] for m in idx), default=0)

c1, c2, c3, c4 = st.columns(4)
ui.stat(c1, f"🔥 {s}", "day streak")
ui.stat(c2, user["level"], "level (CEFR)")
ui.stat(c3, f"{len(done)}/{total_lessons}", "lessons done")
ui.stat(c4, counts["due"], "cards due")

# Daily habit lives or dies on how fast the app opens, so the install prompt sits
# here rather than only in the sidebar. It hides itself once installed.
pwa.install_banner()

st.markdown("")

# ---- today's mission ----
meta, lesson = lesson_by_day(int(user["curriculum_day"]))
left, right = st.columns([1.4, 1])

with left:
    st.subheader("🎯 Today's mission")
    if lesson:
        ui.card(
            f"Day {lesson['day']} · Week {lesson['week']} — {lesson['title']}",
            lesson.get("mission", ""),
            accent="blue",
            sub=f"Level {lesson['cefr']} · theme: {lesson['theme']}",
        )
    else:
        ui.card("Curriculum complete !", "You've finished the 9-month plan. Keep the streak alive in Talk — fluency is a muscle.", accent="green")

    st.subheader("⏱️ Your 3-4 hour day")
    today_min = {r["kind"]: 0.0 for r in []}
    for r in db.minutes_by_day(user["id"], last_n=0):
        today_min[r["kind"]] = today_min.get(r["kind"], 0) + r["m"]
    kind_map = {"📖 Learn": "learn", "🃏 Drills": "drill", "💬 Talk": "talk",
                "🎙️ Pronounce": "pronounce", "🗣️ Street French": "street"}
    for name, desc, mins in DAILY_BLOCKS:
        done_min = today_min.get(kind_map.get(name, ""), 0)
        pct = min(1.0, done_min / mins) if mins else 0
        st.progress(pct, text=f"{name} — {desc} · {done_min:.0f}/{mins} min")

with right:
    st.subheader("🚀 Jump in")
    if int(user["curriculum_day"]) <= 2:
        if st.button("🌱 Start with the foundations", use_container_width=True):
            st.switch_page("views/foundations.py")
    if st.button("📖 Today's lesson", use_container_width=True, type="primary"):
        st.switch_page("views/learn.py")
    if st.button(f"🃏 Review {counts['due']} cards", use_container_width=True):
        st.switch_page("views/drills.py")
    if st.button("💬 Talk to your partner", use_container_width=True):
        st.switch_page("views/talk.py")
    if st.button("🎙️ Pronunciation studio", use_container_width=True):
        st.switch_page("views/pronounce.py")
    if st.button("🗣️ Street French", use_container_width=True):
        st.switch_page("views/street.py")

    st.markdown("")
    st.subheader("🗺️ The road to fluency")
    if int(user["curriculum_day"]) <= 2 and not done:
        st.info("🌱 Everyone starts at day 1 — even if you already know some French. "
                "The first days move fast, and you'll be caught up in no time.")
    for m in idx:
        month_done = sum(1 for lid in done if m["first_day"] <= _lesson_day(lid) <= m["last_day"])
        pct = month_done / max(1, m["n_lessons"])
        icon = "✅" if pct >= 1 else "🔵" if pct > 0 else "⚪"
        st.caption(f"{icon} **Month {m['month']}** ({m['cefr']}) — {', '.join(m['themes'][:2])}…")

# ---- trophy shelf ----
from core import achievements

st.divider()
badges = achievements.for_user(user["id"])
earned = sum(1 for b in badges if b["earned"])
st.subheader(f"🏆 Achievements — {earned}/{len(badges)}")
ui.badge_shelf(badges)
