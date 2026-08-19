"""Progress — charts, pronunciation trend, export/import."""
import pandas as pd
import plotly.express as px
import streamlit as st

from core import db, ui

user = st.session_state["user"]

ui.back_home()
st.title("📊 Progress")

# ---- headline stats ----
s = db.streak(user["id"])
counts = db.card_counts(user["id"])
done = db.completed_lessons(user["id"])
c1, c2, c3, c4 = st.columns(4)
ui.stat(c1, f"🔥 {s}", "day streak")
ui.stat(c2, len(db.active_days(user["id"])), "active days")
ui.stat(c3, counts["learned"], "words learned")
ui.stat(c4, len(done), "lessons done")

# ---- minutes per day ----
st.subheader("⏱️ Study minutes (last 30 days)")
rows = db.minutes_by_day(user["id"], last_n=30)
if rows:
    df = pd.DataFrame(rows)
    kind_names = {"learn": "📖 Learn", "drill": "🃏 Drills", "talk": "💬 Talk",
                  "pronounce": "🎙️ Pronounce", "street": "🗣️ Street"}
    df["kind"] = df["kind"].map(lambda k: kind_names.get(k, k))
    fig = px.bar(df, x="day", y="m", color="kind",
                 labels={"m": "minutes", "day": "", "kind": ""},
                 color_discrete_sequence=["#1d4ed8", "#dc2626", "#d97706", "#16a34a", "#7c3aed"])
    fig.update_layout(height=320, margin=dict(t=10, b=10, l=10, r=10),
                      plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
                      legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(fig, use_container_width=True)
else:
    st.caption("No activity yet — your chart starts today !")

# ---- pronunciation trend ----
st.subheader("🎙️ Pronunciation scores")
ph = db.pron_history(user["id"])
if ph:
    dfp = pd.DataFrame(ph)[::-1].reset_index()
    fig2 = px.scatter(dfp, x="index", y="score", trendline=None, hover_data=["target"],
                      labels={"index": "attempt", "score": "score /100"})
    fig2.update_traces(marker=dict(size=8, color="#1d4ed8", opacity=0.6))
    dfp["rolling"] = dfp["score"].rolling(10, min_periods=1).mean()
    fig2.add_scatter(x=dfp["index"], y=dfp["rolling"], mode="lines",
                     name="trend (10-attempt avg)", line=dict(color="#dc2626", width=3))
    fig2.update_layout(height=300, margin=dict(t=10, b=10, l=10, r=10),
                       plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig2, use_container_width=True)

    worst = sorted(ph, key=lambda a: a["score"] or 0)[:5]
    with st.expander("🎯 Your 5 hardest phrases — retry them !"):
        for a in worst:
            st.markdown(f"- **{a['target']}** — scored {a['score']:.0f} ({a['day']})")
else:
    st.caption("Record yourself in the Pronunciation Studio to see your accent improve over time.")

# ---- weekly report card ----
st.subheader("📋 This week's report card")
stats = db.user_stats(user["id"])
wm = stats["week_minutes"]
week_total = sum(wm.values())
target_week = 7 * 210  # the 3.5h/day plan

rc1, rc2, rc3, rc4 = st.columns(4)
ui.stat(rc1, f"{week_total/60:.1f}h", "studied this week")
ui.stat(rc2, stats["week_lessons"], "lessons done")
pron_avg = stats["week_pron_avg"]
ui.stat(rc3, f"{pron_avg:.0f}" if pron_avg else "—", "avg pron score")
delta = None
if pron_avg and stats["prev_week_pron_avg"]:
    delta = pron_avg - stats["prev_week_pron_avg"]
ui.stat(rc4, f"{delta:+.0f}" if delta is not None else "—", "vs last week")

# rule-based focus plan (token-free)
focus = []
kind_names = {"learn": "📖 Learn", "drill": "🃏 Drills", "talk": "💬 Talk",
              "pronounce": "🎙️ Pronounce", "street": "🗣️ Street French"}
if week_total < target_week * 0.5:
    focus.append("**Consistency first** — you're under half the weekly target. One full daily "
                 "mission beats three marathon Sundays.")
if wm.get("talk", 0) < week_total * 0.3 and week_total > 0:
    focus.append("**Talk more** — conversation is under 30% of your time, and it's the part "
                 "that makes you fluent. Aim for 60+ min/day in Talk.")
if pron_avg and pron_avg < 70:
    focus.append("**Accent bootcamp** — your pronunciation average is below 70. Do the Sound "
                 "guide's nasals + French R, then re-attack your worst phrases below.")
if delta is not None and delta > 3:
    focus.append(f"**Your accent improved {delta:+.0f} points** this week — whatever you're "
                 "doing in the Studio, keep doing it. 📈")
if stats["week_lessons"] < 4 and week_total > 0:
    focus.append("**Curriculum pace** — fewer than 4 lessons this week. The rhythm that works: "
                 "one lesson-day per day, six days a week.")
missing = [n for k, n in kind_names.items() if wm.get(k, 0) == 0]
if missing and week_total > 0:
    focus.append(f"**Untouched this week:** {', '.join(missing)} — every block trains a "
                 "different muscle.")
if not focus:
    focus.append("**Nickel !** Balanced week, solid pace — keep the streak alive and raise the "
                 "correction intensity a notch in Talk.")
for f in focus:
    st.markdown(f"- {f}")

if stats["week_worst_words"]:
    st.caption("🎯 Hardest phrases this week — retry them in the Studio: " +
               " · ".join(f"« {t} » ({s:.0f})" for t, s in stats["week_worst_words"]))

st.divider()

# ---- level self-assessment log ----
st.subheader("🏁 Checkpoints & level")
st.markdown(
    f"Current level: <span class='fof-badge gold'>{user['level']}</span> &nbsp; "
    f"Curriculum day: **{user['curriculum_day']}**",
    unsafe_allow_html=True,
)
st.caption("Levels advance automatically as you complete lessons. Checkpoint challenges appear "
           "at the end of months 1, 2, 3, 5, 6 and 9 — do them in Talk.")

# ---- export / import ----
st.divider()
st.subheader("💾 Backup your progress")
col1, col2 = st.columns(2)
with col1:
    st.download_button(
        "⬇️ Export progress (JSON)",
        db.export_progress(user["id"]),
        file_name="french-on-the-fly-progress.json",
        mime="application/json",
        use_container_width=True,
    )
with col2:
    up = st.file_uploader("⬆️ Import a progress file", type=["json"])
    if up is not None and st.button("Import", use_container_width=True):
        ok, msg = db.import_progress(user["id"], up.getvalue().decode("utf-8"))
        (st.success if ok else st.error)(msg)
        if ok:
            st.rerun()
