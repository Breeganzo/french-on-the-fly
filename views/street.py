"""Street French — everyday spoken French: contractions, fillers, slang, verlan, regional."""
import random

import streamlit as st

from core import db, ui
from core.content import street_french

user = st.session_state["user"]
voice = user.get("voice_pref", "Henri")

st.title("🗣️ Street French")

data = street_french()
st.markdown(f"_{data.get('intro', '')}_")

modules = data.get("modules", [])
tabs = st.tabs([f"{m['emoji']} {m['title'].split(' — ')[0]}" for m in modules] + ["🎓 Quiz"])

for tab, mod in zip(tabs[:-1], modules):
    with tab:
        st.subheader(mod["title"])
        st.write(mod["explain"])
        for i, item in enumerate(mod["items"]):
            with st.container(border=True):
                c1, c2, c3 = st.columns([2, 3, 1])
                with c1:
                    st.markdown(f"### {item['fr']}")
                    if item.get("full"):
                        st.caption(f"= {item['full']}")
                with c2:
                    st.markdown(f"**{item['en']}**")
                    if item.get("ex"):
                        st.markdown(f"_{item['ex']}_")
                with c3:
                    ui.play_audio(item["fr"], voice,
                                  key=f"sf_{mod['id']}_{i}", label="🔊 Word")
                    if item.get("ex"):
                        ui.play_audio(item["ex"], voice,
                                      key=f"sfex_{mod['id']}_{i}", label="🔊 Sentence")
                    if st.button("➕", key=f"sfadd_{mod['id']}_{i}", help="Add to flashcards"):
                        db.add_card(user["id"], item["fr"], item["en"], note=item.get("ex", ""),
                                    source="street")
                        st.toast("Added to your deck 🃏")

# ---- quiz tab ----
with tabs[-1]:
    st.subheader("Do you speak Street?")
    all_items = [(m["id"], it) for m in modules for it in m["items"] if it.get("full") or it.get("en")]
    if st.button("🎲 New question") or "sf_quiz" not in st.session_state:
        st.session_state.sf_quiz = random.choice(all_items)
        st.session_state.sf_opts = None
    mod_id, item = st.session_state.sf_quiz
    if st.session_state.get("sf_opts") is None:
        wrong = random.sample([it["en"] for _, it in all_items if it["en"] != item["en"]], 3)
        opts = wrong + [item["en"]]
        random.shuffle(opts)
        st.session_state.sf_opts = opts
    st.markdown(f"## « {item['fr']} »")
    qa, qb = st.columns([1, 1])
    with qa:
        ui.play_audio(item["fr"], voice, key=f"sfq_a_{mod_id}_{item['fr']}",
                      label="🔊 Hear the expression")
    if item.get("ex"):
        st.caption(f"Heard in: _{item['ex']}_")
        with qb:
            ui.play_audio(item["ex"], voice, key=f"sfq_b_{mod_id}_{item['fr']}",
                          label="🔊 Hear it in a sentence")
    pick = st.radio("What does it mean?", st.session_state.sf_opts, index=None, key=f"sfq_{item['fr']}")
    if pick:
        if pick == item["en"]:
            st.success("✅ Nickel ! You speak street.")
            db.log_activity(user["id"], "street", minutes=1, detail="quiz")
        else:
            st.error(f"❌ It means: **{item['en']}**")
        if item.get("full"):
            st.caption(f"Full form: **{item['full']}**")
