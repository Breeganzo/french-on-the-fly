"""Loaders for the static curriculum & content JSONs (token-free)."""
import json
from functools import lru_cache

from core.config import CONTENT_DIR


@lru_cache(maxsize=None)
def _load(name: str):
    p = CONTENT_DIR / name
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def curriculum_index() -> list[dict]:
    """List of months with week/lesson metadata."""
    return _load("curriculum/index.json") or []


@lru_cache(maxsize=None)
def month(n: int) -> dict | None:
    return _load(f"curriculum/month{n}.json")


def lesson_by_day(day: int) -> tuple[dict | None, dict | None]:
    """Curriculum day (1-based, ~6 lessons/week) -> (month_meta, lesson)."""
    for m in curriculum_index():
        data = month(m["month"])
        if not data:
            continue
        for lesson in data.get("lessons", []):
            if lesson.get("day") == day:
                return m, lesson
    return None, None


def all_lessons() -> list[dict]:
    out = []
    for m in curriculum_index():
        data = month(m["month"])
        if data:
            out.extend(data.get("lessons", []))
    return out


def scenarios() -> list[dict]:
    return _load("scenarios.json") or []


def street_french() -> dict:
    return _load("street_french.json") or {}


def minimal_pairs() -> list[dict]:
    return _load("minimal_pairs.json") or []


def phoneme_guide() -> list[dict]:
    return _load("phoneme_guide.json") or []


def pronounce_phrases() -> list[dict]:
    return _load("pronounce_phrases.json") or []
