"""SM-2 spaced repetition scheduling."""
from datetime import date, timedelta

from core import db

# quality: 0 = again, 1 = hard, 2 = good, 3 = easy
Q_MAP = {0: 1, 1: 3, 2: 4, 3: 5}  # map to SM-2's 0-5 scale


def review(card: dict, quality: int):
    q = Q_MAP.get(quality, 4)
    ease, interval, reps = card["ease"], card["interval"], card["reps"]

    if q < 3:  # failed — reset
        reps, interval = 0, 0
    else:
        if reps == 0:
            interval = 1
        elif reps == 1:
            interval = 3 if quality >= 2 else 2
        else:
            interval = round(interval * ease, 1)
        if quality == 3:
            interval = round(interval * 1.3, 1)
        reps += 1

    ease = max(1.3, ease + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)))
    due = (date.today() + timedelta(days=max(0, int(interval)))).isoformat()
    if interval == 0:  # failed cards come back today
        due = date.today().isoformat()
    db.update_card(card["id"], ease, interval, reps, due)
