"""Achievements — computed live from the user's stats, no extra storage."""
from core import db


def _badges(stats: dict, streak: int, cards: dict, lessons_done: int) -> list[dict]:
    return [
        {"icon": "🥐", "name": "Première fois", "desc": "Complete your first lesson",
         "earned": lessons_done >= 1},
        {"icon": "🔥", "name": "Une semaine !", "desc": "7-day streak",
         "earned": streak >= 7},
        {"icon": "🌙", "name": "Un mois entier", "desc": "30-day streak",
         "earned": streak >= 30},
        {"icon": "👑", "name": "Cent jours", "desc": "100-day streak",
         "earned": streak >= 100},
        {"icon": "💬", "name": "Brise-glace", "desc": "First conversation in Talk",
         "earned": stats["talk_sessions"] >= 1},
        {"icon": "🗣️", "name": "Causeur", "desc": "Talk on 30 different days",
         "earned": stats["talk_sessions"] >= 30},
        {"icon": "🃏", "name": "Collectionneur", "desc": "Learn 25 words (3+ reviews)",
         "earned": cards["learned"] >= 25},
        {"icon": "📚", "name": "Lexicomane", "desc": "Learn 100 words",
         "earned": cards["learned"] >= 100},
        {"icon": "🏛️", "name": "Académicien", "desc": "Learn 500 words",
         "earned": cards["learned"] >= 500},
        {"icon": "🎙️", "name": "Belle bouche", "desc": "Score 90+ in the Pronunciation Studio",
         "earned": stats["pron_great"] >= 1},
        {"icon": "🎭", "name": "Presque natif", "desc": "Ten 90+ pronunciation scores",
         "earned": stats["pron_great"] >= 10},
        {"icon": "📖", "name": "Premier mois", "desc": "Finish month 1 (24 lessons)",
         "earned": lessons_done >= 24},
        {"icon": "🚀", "name": "Mi-parcours", "desc": "Finish 108 lessons — halfway!",
         "earned": lessons_done >= 108},
        {"icon": "🏆", "name": "Diplômé(e)", "desc": "Finish all 216 lessons",
         "earned": lessons_done >= 216},
        {"icon": "⏰", "name": "Marathonien", "desc": "100 hours of total study",
         "earned": stats["total_minutes"] >= 6000},
    ]


def for_user(user_id: int) -> list[dict]:
    stats = db.user_stats(user_id)
    return _badges(stats, db.streak(user_id), db.card_counts(user_id),
                   len(db.completed_lessons(user_id)))
