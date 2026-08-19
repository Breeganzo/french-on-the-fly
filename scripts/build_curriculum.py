"""Build daily-lesson curriculum (month*.json + index.json) from weekly specs.

Each week spec (content/curriculum/weeks/weekNN.json) expands into 6 daily
lessons following a proven weekly rhythm:
  d1: New ground I  — grammar + first half of vocab
  d2: New ground II — second half of vocab + phrases
  d3: Dialogue day  — the week's dialogue, listen & shadow
  d4: Drill day     — review all vocab, conjugation focus
  d5: Scenario day  — phrases + Talk scenario
  d6: Weekly review — everything + culture + (checkpoint)

Run:  .venv/bin/python scripts/build_curriculum.py
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEEKS_DIR = ROOT / "content" / "curriculum" / "weeks"
OUT_DIR = ROOT / "content" / "curriculum"


def split(lst, parts=2):
    k = math.ceil(len(lst) / parts)
    return [lst[i:i + k] for i in range(0, len(lst), k)][:parts]


def expand_week(w: dict) -> list[dict]:
    week, base_day = w["week"], (w["week"] - 1) * 6
    v1, v2 = (split(w["vocab"]) + [[], []])[:2]
    common = {"week": week, "month": w["month"], "cefr": w["cefr"], "theme": w["theme"]}

    days = [
        {
            **common, "day": base_day + 1, "id": f"w{week:02d}d1",
            "title": f"{w['title']} — New ground I",
            "kind": "new",
            "grammar": w["grammar"],
            "vocab": v1,
            "mission": "Read the grammar point aloud, listen to every example, then add today's vocab to your flashcards. Say each word out loud 3 times.",
        },
        {
            **common, "day": base_day + 2, "id": f"w{week:02d}d2",
            "title": f"{w['title']} — New ground II",
            "kind": "new",
            "vocab": v2,
            "phrases": w["phrases"],
            "mission": "Learn today's vocab, then the phrases — these are chunks to memorize whole. Listen and repeat each phrase until it flows.",
        },
        {
            **common, "day": base_day + 3, "id": f"w{week:02d}d3",
            "title": f"{w['title']} — Dialogue day",
            "kind": "dialogue",
            "dialogue": w["dialogue"],
            "mission": "Listen to the full dialogue twice. Then SHADOW it: play each line and speak along, copying the rhythm. Finish by recording the longest line in the Pronunciation Studio.",
        },
        {
            **common, "day": base_day + 4, "id": f"w{week:02d}d4",
            "title": f"{w['title']} — Drill day",
            "kind": "drill",
            "grammar": w["grammar"],
            "vocab": w["vocab"],
            "mission": "Heavy drill day: clear your flashcard queue, run a conjugation sprint, and do a listening drill. Short lesson, long practice.",
        },
        {
            **common, "day": base_day + 5, "id": f"w{week:02d}d5",
            "title": f"{w['title']} — Scenario day",
            "kind": "scenario",
            "phrases": w["phrases"],
            "scenario_hint": w.get("scenario_hint", ""),
            "mission": w.get("scenario_hint", "Roleplay this week's scenario in Talk."),
        },
        {
            **common, "day": base_day + 6, "id": f"w{week:02d}d6",
            "title": f"{w['title']} — Weekly review",
            "kind": "review",
            "vocab": w["vocab"],
            "phrases": w["phrases"],
            "dialogue": w["dialogue"],
            "culture": w.get("culture", ""),
            "mission": "Review week: re-listen to the dialogue, clear your flashcards, then do a free Talk session using this week's theme. Read the culture note — it's your mingle fuel.",
        },
    ]
    if w.get("checkpoint"):
        days[-1]["checkpoint"] = w["checkpoint"]
    return days


def main():
    weeks = []
    for f in sorted(WEEKS_DIR.glob("week*.json")):
        weeks.append(json.loads(f.read_text(encoding="utf-8")))
    if not weeks:
        raise SystemExit("No week specs found.")

    months: dict[int, dict] = {}
    for w in weeks:
        m = months.setdefault(w["month"], {"month": w["month"], "cefr": w["cefr"], "lessons": [], "themes": []})
        m["lessons"].extend(expand_week(w))
        m["themes"].append(w["theme"])
        m["cefr"] = w["cefr"]  # last week's level labels the month

    index = []
    for n, m in sorted(months.items()):
        (OUT_DIR / f"month{n}.json").write_text(
            json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
        days = [l["day"] for l in m["lessons"]]
        index.append({
            "month": n, "cefr": m["cefr"], "themes": m["themes"],
            "first_day": min(days), "last_day": max(days), "n_lessons": len(m["lessons"]),
        })
    (OUT_DIR / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(i["n_lessons"] for i in index)
    print(f"Built {len(index)} months, {len(weeks)} weeks, {total} daily lessons.")


if __name__ == "__main__":
    main()
