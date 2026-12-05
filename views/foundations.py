"""Foundation Lab — absolute-beginner skills before curriculum day 1."""
import streamlit as st

from core import db, ui
from core.foundations import TRACKS

user = st.session_state["user"]
voice = user.get("voice_pref", "Henri")

st.title("🌱 Foundation Lab")
st.write(
    "Start here if French still feels like a wall of sounds. These six tracks teach the "
    "small system underneath the 216-day course. Revisit them whenever you need."
)

done = db.completed_foundations(user["id"])
st.progress(len(done) / len(TRACKS), text=f"{len(done)} of {len(TRACKS)} foundation tracks practised")

for track in TRACKS:
    with st.container(border=True):
        st.subheader(f"{track['icon']} {track['title']}")
        st.caption(track["goal"])
        st.write(track["explain"])
        for index, (french, meaning) in enumerate(track["items"]):
            left, right = st.columns([5, 1])
            left.markdown(f"**{french}**  \n_{meaning}_")
            with right:
                ui.play_audio(french, voice, key=f"foundation_{track['id']}_{index}", label="🔊")
        st.info(f"Practice: {track['practice']}")
        if track["id"] in done:
            st.success("Practised")
        elif st.button("Mark practised", key=f"done_{track['id']}", use_container_width=True):
            db.complete_foundation(user["id"], track["id"])
            st.rerun()

st.caption("Foundation Lab is always free and does not affect your curriculum-day progress.")
