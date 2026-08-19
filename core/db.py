"""SQLite persistence: users/auth, progress, SRS cards, sessions, pronunciation attempts.

Optionally backs up the DB to a private Hugging Face Dataset so progress
survives Space rebuilds (set HF_TOKEN + FOF_BACKUP_REPO).
"""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta

from core.config import DB_PATH

PBKDF2_ITERATIONS = 200_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL COLLATE NOCASE,
    display_name TEXT NOT NULL,
    pw_salt TEXT NOT NULL,
    pw_hash TEXT NOT NULL,
    avatar BLOB,
    voice_pref TEXT DEFAULT 'Henri',
    speech_rate TEXT DEFAULT '+0%',
    level TEXT DEFAULT 'A0',
    curriculum_day INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    day TEXT NOT NULL,               -- YYYY-MM-DD
    kind TEXT NOT NULL,              -- talk | learn | drill | pronounce | street
    minutes REAL DEFAULT 0,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS lesson_progress (
    user_id INTEGER NOT NULL,
    lesson_id TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    PRIMARY KEY (user_id, lesson_id)
);
CREATE TABLE IF NOT EXISTS srs_cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    front TEXT NOT NULL,             -- French
    back TEXT NOT NULL,              -- English
    note TEXT,
    ease REAL DEFAULT 2.5,
    interval REAL DEFAULT 0,
    reps INTEGER DEFAULT 0,
    due TEXT NOT NULL,               -- YYYY-MM-DD
    source TEXT,                     -- lesson id / 'talk' / 'manual'
    UNIQUE (user_id, front)
);
CREATE TABLE IF NOT EXISTS pron_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    target TEXT NOT NULL,
    heard TEXT,
    score REAL,
    feedback TEXT
);
CREATE TABLE IF NOT EXISTS assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    day TEXT NOT NULL,
    level TEXT NOT NULL,
    notes TEXT
);
"""


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    with conn() as c:
        c.executescript(SCHEMA)


# ---------------- auth ----------------

def _hash_pw(password: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return dk.hex()


def create_user(username: str, password: str, display_name: str | None = None) -> tuple[bool, str]:
    username = username.strip()
    if not (3 <= len(username) <= 24) or not username.replace("_", "").replace(".", "").isalnum():
        return False, "Username must be 3-24 letters/numbers (._ allowed)."
    if len(password) < 6:
        return False, "Password must be at least 6 characters."
    salt = secrets.token_hex(16)
    try:
        with conn() as c:
            c.execute(
                "INSERT INTO users (username, display_name, pw_salt, pw_hash, created_at) VALUES (?,?,?,?,?)",
                (username, (display_name or username).strip()[:40], salt,
                 _hash_pw(password, salt), datetime.utcnow().isoformat()),
            )
        return True, "Account created — bienvenue !"
    except sqlite3.IntegrityError:
        return False, "That username is taken."


def verify_user(username: str, password: str):
    with conn() as c:
        row = c.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()
    if row and hmac.compare_digest(row["pw_hash"], _hash_pw(password, row["pw_salt"])):
        return dict(row)
    return None


def get_user(user_id: int):
    with conn() as c:
        row = c.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def update_user(user_id: int, **fields):
    allowed = {"display_name", "avatar", "voice_pref", "speech_rate", "level", "curriculum_day"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return
    q = ", ".join(f"{k} = ?" for k in sets)
    with conn() as c:
        c.execute(f"UPDATE users SET {q} WHERE id = ?", (*sets.values(), user_id))


def issue_token(user_id: int, days: int = 30) -> str:
    token = secrets.token_urlsafe(32)
    with conn() as c:
        c.execute(
            "INSERT INTO auth_tokens (token_hash, user_id, expires_at) VALUES (?,?,?)",
            (hashlib.sha256(token.encode()).hexdigest(), user_id, time.time() + days * 86400),
        )
    return token


def redeem_token(token: str):
    h = hashlib.sha256(token.encode()).hexdigest()
    with conn() as c:
        row = c.execute("SELECT * FROM auth_tokens WHERE token_hash = ?", (h,)).fetchone()
        if not row or row["expires_at"] < time.time():
            return None
    return get_user(row["user_id"])


# ---------------- activity / streaks ----------------

def log_activity(user_id: int, kind: str, minutes: float = 0, detail: str = ""):
    with conn() as c:
        c.execute(
            "INSERT INTO activity (user_id, day, kind, minutes, detail) VALUES (?,?,?,?,?)",
            (user_id, date.today().isoformat(), kind, minutes, detail),
        )


def active_days(user_id: int) -> list[str]:
    with conn() as c:
        rows = c.execute(
            "SELECT DISTINCT day FROM activity WHERE user_id = ? ORDER BY day", (user_id,)
        ).fetchall()
    return [r["day"] for r in rows]


def streak(user_id: int) -> int:
    days = set(active_days(user_id))
    if not days:
        return 0
    n, d = 0, date.today()
    if d.isoformat() not in days:  # allow "today not started yet"
        d -= timedelta(days=1)
    while d.isoformat() in days:
        n += 1
        d -= timedelta(days=1)
    return n


def minutes_by_day(user_id: int, last_n: int = 30):
    since = (date.today() - timedelta(days=last_n)).isoformat()
    with conn() as c:
        rows = c.execute(
            "SELECT day, kind, SUM(minutes) m FROM activity WHERE user_id=? AND day>=? GROUP BY day, kind",
            (user_id, since),
        ).fetchall()
    return [dict(r) for r in rows]


# ---------------- lessons ----------------

def complete_lesson(user_id: int, lesson_id: str):
    with conn() as c:
        c.execute(
            "INSERT OR IGNORE INTO lesson_progress (user_id, lesson_id, completed_at) VALUES (?,?,?)",
            (user_id, lesson_id, datetime.utcnow().isoformat()),
        )


def completed_lessons(user_id: int) -> set[str]:
    with conn() as c:
        rows = c.execute("SELECT lesson_id FROM lesson_progress WHERE user_id = ?", (user_id,)).fetchall()
    return {r["lesson_id"] for r in rows}


# ---------------- SRS ----------------

def add_card(user_id: int, front: str, back: str, note: str = "", source: str = "manual"):
    with conn() as c:
        c.execute(
            "INSERT OR IGNORE INTO srs_cards (user_id, front, back, note, due, source) VALUES (?,?,?,?,?,?)",
            (user_id, front.strip(), back.strip(), note, date.today().isoformat(), source),
        )


def due_cards(user_id: int, limit: int = 40):
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM srs_cards WHERE user_id=? AND due<=? ORDER BY due LIMIT ?",
            (user_id, date.today().isoformat(), limit),
        ).fetchall()
    return [dict(r) for r in rows]


def card_counts(user_id: int) -> dict:
    with conn() as c:
        total = c.execute("SELECT COUNT(*) n FROM srs_cards WHERE user_id=?", (user_id,)).fetchone()["n"]
        due = c.execute(
            "SELECT COUNT(*) n FROM srs_cards WHERE user_id=? AND due<=?",
            (user_id, date.today().isoformat()),
        ).fetchone()["n"]
        learned = c.execute(
            "SELECT COUNT(*) n FROM srs_cards WHERE user_id=? AND reps>=3", (user_id,)
        ).fetchone()["n"]
    return {"total": total, "due": due, "learned": learned}


def update_card(card_id: int, ease: float, interval: float, reps: int, due: str):
    with conn() as c:
        c.execute(
            "UPDATE srs_cards SET ease=?, interval=?, reps=?, due=? WHERE id=?",
            (ease, interval, reps, due, card_id),
        )


# ---------------- pronunciation ----------------

def log_pron(user_id: int, target: str, heard: str, score: float, feedback: str):
    with conn() as c:
        c.execute(
            "INSERT INTO pron_attempts (user_id, day, target, heard, score, feedback) VALUES (?,?,?,?,?,?)",
            (user_id, date.today().isoformat(), target, heard, score, feedback),
        )


def pron_history(user_id: int, last_n: int = 200):
    with conn() as c:
        rows = c.execute(
            "SELECT * FROM pron_attempts WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, last_n),
        ).fetchall()
    return [dict(r) for r in rows]


# ---------------- export / import ----------------

def export_progress(user_id: int) -> str:
    out = {}
    with conn() as c:
        for table in ("activity", "lesson_progress", "srs_cards", "pron_attempts", "assessments"):
            rows = c.execute(f"SELECT * FROM {table} WHERE user_id=?", (user_id,)).fetchall()
            out[table] = [dict(r) for r in rows]
        u = c.execute(
            "SELECT username, display_name, level, curriculum_day, voice_pref FROM users WHERE id=?",
            (user_id,),
        ).fetchone()
        out["profile"] = dict(u) if u else {}
    return json.dumps(out, ensure_ascii=False, indent=1)


def import_progress(user_id: int, payload: str) -> tuple[bool, str]:
    try:
        data = json.loads(payload)
    except Exception:
        return False, "Not a valid progress file."
    n = 0
    with conn() as c:
        for card in data.get("srs_cards", []):
            c.execute(
                "INSERT OR IGNORE INTO srs_cards (user_id, front, back, note, ease, interval, reps, due, source)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (user_id, card["front"], card["back"], card.get("note", ""), card.get("ease", 2.5),
                 card.get("interval", 0), card.get("reps", 0), card.get("due", date.today().isoformat()),
                 card.get("source", "import")),
            )
            n += 1
        for lp in data.get("lesson_progress", []):
            c.execute(
                "INSERT OR IGNORE INTO lesson_progress (user_id, lesson_id, completed_at) VALUES (?,?,?)",
                (user_id, lp["lesson_id"], lp.get("completed_at", datetime.utcnow().isoformat())),
            )
        prof = data.get("profile") or {}
        if prof.get("curriculum_day"):
            c.execute("UPDATE users SET curriculum_day=?, level=? WHERE id=?",
                      (prof["curriculum_day"], prof.get("level", "A0"), user_id))
    return True, f"Imported {n} cards and lesson history."


# ---------------- Hugging Face backup (optional) ----------------

BACKUP_EVERY_S = 600  # at most one upload per 10 minutes
_MARKER = DB_PATH.with_suffix(".lastbackup")


def _hf_cfg():
    """Resolve HF token + backup repo from env or Streamlit secrets."""
    token, repo = os.environ.get("HF_TOKEN"), os.environ.get("FOF_BACKUP_REPO")
    if not (token and repo):
        try:
            import streamlit as st
            token = token or st.secrets.get("HF_TOKEN")
            repo = repo or st.secrets.get("FOF_BACKUP_REPO")
        except Exception:
            pass
    return token, repo


def hf_backup():
    """Push the SQLite file to a private HF dataset. No-op unless configured."""
    token, repo = _hf_cfg()
    if not (token and repo and DB_PATH.exists()):
        return False
    try:
        from huggingface_hub import HfApi
        HfApi(token=token).upload_file(
            path_or_fileobj=str(DB_PATH), path_in_repo="frenchonthefly.db",
            repo_id=repo, repo_type="dataset",
        )
        _MARKER.write_text(str(time.time()))
        return True
    except Exception:
        return False


def hf_backup_maybe():
    """Throttled backup — call freely on any app rerun."""
    token, repo = _hf_cfg()
    if not (token and repo and DB_PATH.exists()):
        return False
    try:
        last = float(_MARKER.read_text()) if _MARKER.exists() else 0.0
    except Exception:
        last = 0.0
    if time.time() - last < BACKUP_EVERY_S:
        return False
    _MARKER.write_text(str(time.time()))  # claim the slot before the slow upload
    return hf_backup()


def hf_restore():
    """Pull the SQLite file from the HF dataset if the local DB is missing."""
    token, repo = _hf_cfg()
    if not (token and repo) or DB_PATH.exists():
        return False
    try:
        from huggingface_hub import hf_hub_download
        import shutil
        p = hf_hub_download(repo_id=repo, filename="frenchonthefly.db", repo_type="dataset", token=token)
        shutil.copy(p, DB_PATH)
        return True
    except Exception:
        return False
