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
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta

from core import config
from core.config import DB_PATH

PBKDF2_ITERATIONS = 200_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL COLLATE NOCASE,
    email TEXT COLLATE NOCASE,
    display_name TEXT NOT NULL,
    pw_salt TEXT NOT NULL,
    pw_hash TEXT NOT NULL,
    recovery_hash TEXT,
    avatar BLOB,
    voice_pref TEXT DEFAULT 'Henri',
    speech_rate TEXT DEFAULT '+0%',
    level TEXT DEFAULT 'A0',
    curriculum_day INTEGER DEFAULT 1,
    premium INTEGER DEFAULT 0,
    premium_until TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS otp_codes (
    user_id INTEGER PRIMARY KEY,
    code_hash TEXT NOT NULL,
    expires_at REAL NOT NULL,
    attempts INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS kv (
    k TEXT PRIMARY KEY,
    v BLOB
);
CREATE TABLE IF NOT EXISTS unlock_codes (
    code_hash TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    used_by INTEGER,
    used_at TEXT,
    issued_to INTEGER,             -- bound to one account: sharing the code is useless
    access_days INTEGER DEFAULT 30
);
CREATE TABLE IF NOT EXISTS payment_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    txn_ref TEXT NOT NULL,           -- UPI transaction / UTR id typed by the learner
    amount INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | approved | rejected
    created_at TEXT NOT NULL,
    decided_at TEXT,
    note TEXT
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
CREATE TABLE IF NOT EXISTS foundation_progress (
    user_id INTEGER NOT NULL,
    track_id TEXT NOT NULL,
    completed_at TEXT NOT NULL,
    PRIMARY KEY (user_id, track_id)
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


# --------------------------------------------------------------------------
# Turso (libSQL) compatibility shim
#
# libsql 0.1.11 is NOT a drop-in for sqlite3, and the differences are silent:
#   * rows come back as plain tuples -> row["email"] raises TypeError
#   * cursors are not iterable      -> `for r in c.execute(...)` raises
#   * there is no row_factory
#   * failures raise ValueError, not sqlite3.IntegrityError, so the duplicate
#     -account guards in create_user() would let a second signup through
# This wrapper restores the sqlite3 behaviour the rest of this module assumes,
# so every query below works unchanged against either backend.
# --------------------------------------------------------------------------

class _Row:
    """Mimics sqlite3.Row: index or column-name access, and dict(row) works."""

    __slots__ = ("_keys", "_vals")

    def __init__(self, keys: tuple, vals: tuple):
        self._keys, self._vals = keys, tuple(vals)

    def keys(self):                      # dict(row) relies on keys() + __getitem__
        return list(self._keys)

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._vals[key]
        try:
            return self._vals[self._keys.index(key)]
        except ValueError:
            raise KeyError(key) from None

    def __iter__(self):                  # sqlite3.Row iterates over values
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)

    def __contains__(self, key):
        return key in self._keys

    def __repr__(self):
        return f"_Row({dict(zip(self._keys, self._vals))!r})"


def _translate(exc: Exception) -> Exception:
    """Map a libsql error onto the sqlite3 exception the callers catch."""
    msg = str(exc)
    low = msg.lower()
    if "unique constraint" in low or "constraint failed" in low:
        return sqlite3.IntegrityError(msg)
    return sqlite3.OperationalError(msg)


class _Cursor:
    def __init__(self, cur):
        self._cur = cur

    @property
    def _colnames(self) -> tuple:
        desc = self._cur.description
        return tuple(d[0] for d in desc) if desc else ()

    @property
    def description(self):
        return self._cur.description

    @property
    def lastrowid(self):
        return self._cur.lastrowid

    @property
    def rowcount(self):
        return self._cur.rowcount

    def fetchone(self):
        row = self._cur.fetchone()
        return None if row is None else _Row(self._colnames, row)

    def fetchall(self):
        keys = self._colnames
        return [_Row(keys, r) for r in self._cur.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class _TursoConn:
    """Just enough of the sqlite3 Connection surface for this module."""

    def __init__(self, raw):
        self._raw = raw

    def execute(self, sql, params=()):
        try:
            return _Cursor(self._raw.execute(sql, tuple(params)))
        except Exception as e:
            raise _translate(e) from e

    def executescript(self, script):
        try:
            return _Cursor(self._raw.executescript(script))
        except Exception as e:
            raise _translate(e) from e

    def commit(self):
        try:
            self._raw.commit()
        except Exception:
            pass          # remote connections auto-commit; nothing to flush

    def close(self):
        pass              # the pooled connection is reused, see _turso_conn()


def backend_label() -> str:
    """Which store is live — surfaced at startup and in the admin panel.

    Worth being loud about: if Turso credentials silently fail to resolve the
    app still works, but every account lives on a disk Streamlit Cloud deletes
    on the next restart.
    """
    url = config.turso_creds()[0]
    if url:
        return f"Turso (durable) — {url.split('//')[-1]}"
    return f"local SQLite (EPHEMERAL on Streamlit Cloud) — {DB_PATH}"


def uses_turso() -> bool:
    """Whether the durable production database is configured."""
    return bool(config.turso_creds()[0])


_turso_lock = threading.Lock()
_turso_singleton = None


def _turso_conn(url: str, token: str):
    """One shared remote connection — a fresh TLS handshake per query would
    make every page load crawl.

    Deliberately no fallback to local SQLite: on Streamlit Cloud that file is
    deleted on the next restart, so a silent fallback would look like it was
    working while quietly throwing away every account and payment.
    """
    global _turso_singleton
    if _turso_singleton is None:
        try:
            import libsql
        except ImportError as e:      # pragma: no cover - deploy misconfiguration
            raise RuntimeError(
                "TURSO_DATABASE_URL is set but the 'libsql' package is missing. "
                "Add `libsql>=0.1.11` to requirements.txt and redeploy."
            ) from e
        try:
            _turso_singleton = _TursoConn(libsql.connect(url, auth_token=token))
        except Exception as e:
            raise RuntimeError(
                f"Could not reach the Turso database at {url}: {e}. "
                "Check TURSO_DATABASE_URL / TURSO_AUTH_TOKEN in the app secrets."
            ) from e
    return _turso_singleton


@contextmanager
def conn():
    url, token = config.turso_creds()
    if url:
        # Serialised: one connection shared by every Streamlit session thread.
        with _turso_lock:
            c = _turso_conn(url, token)
            yield c
            c.commit()
        return
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _init_schema():
    with conn() as c:
        c.executescript(SCHEMA)
        # migrate pre-existing databases that lack the newer columns
        cols = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
        if "email" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN email TEXT COLLATE NOCASE")
        if "recovery_hash" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN recovery_hash TEXT")
        if "deleted_at" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN deleted_at TEXT")
        if "theme" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN theme TEXT DEFAULT 'light'")
        if "premium" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN premium INTEGER DEFAULT 0")
        if "premium_until" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN premium_until TEXT")
        ucols = {r["name"] for r in c.execute("PRAGMA table_info(unlock_codes)")}
        if ucols and "issued_to" not in ucols:
            c.execute("ALTER TABLE unlock_codes ADD COLUMN issued_to INTEGER")
        if ucols and "access_days" not in ucols:
            c.execute("ALTER TABLE unlock_codes ADD COLUMN access_days INTEGER DEFAULT 30")
        # index must come AFTER the migration so the column always exists
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email"
                  " ON users(email) WHERE email IS NOT NULL")


_schema_ready = False
_schema_lock = threading.Lock()


def init_db():
    """Create/migrate the schema once per process.

    Streamlit re-runs the entrypoint on every interaction, so this is called
    constantly. Against local SQLite replaying the schema was free; against
    Turso it is ~15 network round trips, which showed up as a 2.5s delay on
    every click. The schema cannot change under a running process, so doing it
    once is safe — and the double-check keeps two session threads racing at
    startup from both running the migration.
    """
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        try:
            _init_schema()
        except sqlite3.Error:
            # Remote databases have no local file to quarantine, and silently
            # recreating the schema there would hide a real outage.
            if config.turso_creds()[0]:
                raise
            # A locked/corrupt DB (e.g. left by a crashed deploy) — move it aside
            # together with its journal files and start fresh.
            import os as _os
            for suffix in ("", "-journal", "-wal", "-shm"):
                p = DB_PATH.parent / (DB_PATH.name + suffix)
                if p.exists():
                    try:
                        _os.replace(p, p.with_name(p.name + ".broken"))
                    except OSError:
                        p.unlink(missing_ok=True)
            _init_schema()
        _schema_ready = True
        print(f"[fof] storage backend: {backend_label()}", flush=True)


# ---------------- auth ----------------

def _hash_pw(password: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return dk.hex()


def _new_recovery_code() -> str:
    raw = secrets.token_hex(6).upper()
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:12]}"


EMAIL_RE = __import__("re").compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def create_user(username: str, password: str, display_name: str | None = None,
                email: str | None = None):
    """Returns (ok, message, recovery_code|None)."""
    username = username.strip()
    email = (email or "").strip().lower() or None
    if not (3 <= len(username) <= 24) or not username.replace("_", "").replace(".", "").isalnum():
        return False, "Username must be 3-24 letters/numbers (._ allowed).", None
    if email and not EMAIL_RE.match(email):
        return False, "That email address doesn't look valid.", None
    if len(password) < 6:
        return False, "Password must be at least 6 characters.", None
    salt = secrets.token_hex(16)
    recovery = _new_recovery_code()
    try:
        with conn() as c:
            c.execute(
                "INSERT INTO users (username, email, display_name, pw_salt, pw_hash, recovery_hash, created_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (username, email, (display_name or username).strip()[:40], salt,
                 _hash_pw(password, salt), _hash_pw(recovery, salt), datetime.utcnow().isoformat()),
            )
        return True, "Account created — bienvenue !", recovery
    except sqlite3.IntegrityError:
        return False, "That username or email is already registered.", None


def _username_from_email(email: str) -> str:
    """Derive a free, valid username from an email local part."""
    base = "".join(ch for ch in email.split("@")[0].lower()
                   if ch.isalnum() or ch in "._") or "learner"
    base = base[:20].strip("._") or "learner"
    if len(base) < 3:
        base = f"{base}fof"
    with conn() as c:
        candidate, n = base, 1
        while c.execute("SELECT 1 FROM users WHERE username=?", (candidate,)).fetchone():
            suffix = str(n)
            candidate = f"{base[:24 - len(suffix)]}{suffix}"
            n += 1
    return candidate


def find_or_create_by_email(email: str, display_name: str | None = None):
    """Passwordless entry point: returns (user, is_new, error). A random password is
    stored so the legacy password columns stay valid, but nobody ever uses it."""
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email):
        return None, False, "That email address doesn't look valid."
    existing = find_user(email)
    if existing:
        return existing, False, None
    username = _username_from_email(email)
    ok, msg, _ = create_user(username, secrets.token_urlsafe(24),
                             (display_name or "").strip() or username, email)
    if not ok:
        return None, False, msg
    return find_user(email), True, None


def find_user(identifier: str):
    """Look up by username OR email."""
    ident = identifier.strip()
    with conn() as c:
        row = c.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?", (ident, ident.lower())
        ).fetchone()
    return dict(row) if row else None


def verify_user(identifier: str, password: str):
    row = find_user(identifier)
    if row and hmac.compare_digest(row["pw_hash"], _hash_pw(password, row["pw_salt"])):
        return row
    return None


def reset_password(identifier: str, recovery_code: str, new_password: str):
    """Reset a forgotten password using the recovery code. Returns (ok, msg, new_code|None)."""
    if len(new_password) < 6:
        return False, "New password must be at least 6 characters.", None
    row = find_user(identifier)
    code = recovery_code.strip().upper().replace(" ", "")
    if not row or not row.get("recovery_hash") or not hmac.compare_digest(
            row["recovery_hash"], _hash_pw(code, row["pw_salt"])):
        return False, "Account or recovery code doesn't match.", None
    salt = secrets.token_hex(16)
    new_code = _new_recovery_code()
    with conn() as c:
        c.execute("UPDATE users SET pw_salt=?, pw_hash=?, recovery_hash=? WHERE id=?",
                  (salt, _hash_pw(new_password, salt), _hash_pw(new_code, salt), row["id"]))
        c.execute("DELETE FROM auth_tokens WHERE user_id=?", (row["id"],))  # log out old sessions
    return True, "Password reset ! Here is your NEW recovery code — save it.", new_code


def change_password(user_id: int, current_pw: str, new_pw: str):
    """Returns (ok, error_msg_or_new_recovery_code)."""
    if len(new_pw) < 6:
        return False, "New password must be at least 6 characters."
    user = get_user(user_id)
    if not user or not hmac.compare_digest(user["pw_hash"], _hash_pw(current_pw, user["pw_salt"])):
        return False, "Current password is incorrect."
    salt = secrets.token_hex(16)
    new_code = _new_recovery_code()
    with conn() as c:
        c.execute("UPDATE users SET pw_salt=?, pw_hash=?, recovery_hash=? WHERE id=?",
                  (salt, _hash_pw(new_pw, salt), _hash_pw(new_code, salt), user_id))
    return True, new_code


def regenerate_recovery_code(user_id: int) -> str | None:
    user = get_user(user_id)
    if not user:
        return None
    code = _new_recovery_code()
    with conn() as c:
        c.execute("UPDATE users SET recovery_hash=? WHERE id=?",
                  (_hash_pw(code, user["pw_salt"]), user_id))
    return code


# ---------------- login OTP ----------------

OTP_TTL_S = 600      # codes live 10 minutes
OTP_MAX_ATTEMPTS = 5


def create_otp(user_id: int) -> str:
    code = f"{secrets.randbelow(1_000_000):06d}"
    with conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO otp_codes (user_id, code_hash, expires_at, attempts) VALUES (?,?,?,0)",
            (user_id, hashlib.sha256(code.encode()).hexdigest(), time.time() + OTP_TTL_S),
        )
    return code


def verify_otp(user_id: int, code: str):
    """Returns (ok, error_message)."""
    h = hashlib.sha256(code.strip().encode()).hexdigest()
    with conn() as c:
        row = c.execute("SELECT * FROM otp_codes WHERE user_id=?", (user_id,)).fetchone()
        if not row:
            return False, "No code pending — request a new one."
        if row["expires_at"] < time.time():
            c.execute("DELETE FROM otp_codes WHERE user_id=?", (user_id,))
            return False, "Code expired — request a new one."
        if row["attempts"] >= OTP_MAX_ATTEMPTS:
            c.execute("DELETE FROM otp_codes WHERE user_id=?", (user_id,))
            return False, "Too many attempts — request a new code."
        if not hmac.compare_digest(row["code_hash"], h):
            c.execute("UPDATE otp_codes SET attempts=attempts+1 WHERE user_id=?", (user_id,))
            return False, "Wrong code — check the email and try again."
        c.execute("DELETE FROM otp_codes WHERE user_id=?", (user_id,))
    return True, ""


DELETE_RETENTION_DAYS = 7
_USER_TABLES = ("activity", "lesson_progress", "srs_cards", "pron_attempts",
                "assessments", "auth_tokens")


def soft_delete_user(user_id: int, password: str):
    """Mark the account deleted (kept for DELETE_RETENTION_DAYS, restorable at login)."""
    user = get_user(user_id)
    if not user or not hmac.compare_digest(user["pw_hash"], _hash_pw(password, user["pw_salt"])):
        return False, "Password is incorrect."
    return _do_soft_delete(user_id)


def soft_delete_user_confirmed(user_id: int):
    """Passwordless deletion — the UI gates this behind typing DELETE."""
    if not get_user(user_id):
        return False, "Account not found."
    return _do_soft_delete(user_id)


def _do_soft_delete(user_id: int):
    with conn() as c:
        c.execute("UPDATE users SET deleted_at=? WHERE id=?",
                  (datetime.utcnow().isoformat(), user_id))
        c.execute("DELETE FROM auth_tokens WHERE user_id=?", (user_id,))
    return True, f"Account scheduled for deletion. Log in within {DELETE_RETENTION_DAYS} days to restore it."


def restore_user(user_id: int):
    with conn() as c:
        c.execute("UPDATE users SET deleted_at=NULL WHERE id=?", (user_id,))


def deletion_deadline(user: dict):
    """(days_left, deadline_iso) for a soft-deleted user, else None."""
    if not user.get("deleted_at"):
        return None
    dl = datetime.fromisoformat(user["deleted_at"]) + timedelta(days=DELETE_RETENTION_DAYS)
    return max(0, (dl - datetime.utcnow()).days), dl.date().isoformat()


def purge_expired_accounts():
    """Hard-delete accounts whose retention window has passed. Run at startup."""
    cutoff = (datetime.utcnow() - timedelta(days=DELETE_RETENTION_DAYS)).isoformat()
    with conn() as c:
        rows = c.execute("SELECT id FROM users WHERE deleted_at IS NOT NULL AND deleted_at < ?",
                         (cutoff,)).fetchall()
        for r in rows:
            uid = r["id"]
            for t in _USER_TABLES:
                c.execute(f"DELETE FROM {t} WHERE user_id=?", (uid,))
            c.execute("DELETE FROM users WHERE id=?", (uid,))
    return len(rows)


def update_email(user_id: int, email: str):
    email = email.strip().lower()
    if email and not EMAIL_RE.match(email):
        return False, "That email address doesn't look valid."
    try:
        with conn() as c:
            c.execute("UPDATE users SET email=? WHERE id=?", (email or None, user_id))
        return True, "Email updated."
    except sqlite3.IntegrityError:
        return False, "That email is already used by another account."


def get_user(user_id: int):
    with conn() as c:
        row = c.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def update_user(user_id: int, **fields):
    allowed = {"display_name", "avatar", "voice_pref", "speech_rate", "level",
               "curriculum_day", "theme"}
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


def revoke_token(token: str):
    """Kill one device token server-side. Logout MUST do this — clearing the
    cookie from JS is not enough, because the browser still sends the old cookie
    on the rerun that immediately follows, which would log the user straight
    back in."""
    if not token:
        return
    h = hashlib.sha256(token.encode()).hexdigest()
    with conn() as c:
        c.execute("DELETE FROM auth_tokens WHERE token_hash = ?", (h,))


def purge_expired_tokens():
    with conn() as c:
        c.execute("DELETE FROM auth_tokens WHERE expires_at < ?", (time.time(),))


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


def user_stats(user_id: int) -> dict:
    """Aggregate stats used by achievements & the weekly report."""
    today_minus = lambda n: (date.today() - timedelta(days=n)).isoformat()
    with conn() as c:
        talk_sessions = c.execute(
            "SELECT COUNT(DISTINCT day) n FROM activity WHERE user_id=? AND kind='talk'",
            (user_id,)).fetchone()["n"]
        total_minutes = c.execute(
            "SELECT COALESCE(SUM(minutes),0) m FROM activity WHERE user_id=?",
            (user_id,)).fetchone()["m"]
        pron_total = c.execute(
            "SELECT COUNT(*) n FROM pron_attempts WHERE user_id=?", (user_id,)).fetchone()["n"]
        pron_great = c.execute(
            "SELECT COUNT(*) n FROM pron_attempts WHERE user_id=? AND score>=90",
            (user_id,)).fetchone()["n"]
        week_minutes = c.execute(
            "SELECT kind, COALESCE(SUM(minutes),0) m FROM activity WHERE user_id=? AND day>=? GROUP BY kind",
            (user_id, today_minus(7))).fetchall()
        prev_week_pron = c.execute(
            "SELECT AVG(score) a FROM pron_attempts WHERE user_id=? AND day>=? AND day<?",
            (user_id, today_minus(14), today_minus(7))).fetchone()["a"]
        week_pron = c.execute(
            "SELECT AVG(score) a FROM pron_attempts WHERE user_id=? AND day>=?",
            (user_id, today_minus(7))).fetchone()["a"]
        week_cards = c.execute(
            "SELECT COUNT(*) n FROM srs_cards WHERE user_id=? AND due>=?",
            (user_id, today_minus(0))).fetchone()["n"]
        week_lessons = c.execute(
            "SELECT COUNT(*) n FROM lesson_progress WHERE user_id=? AND completed_at>=?",
            (user_id, today_minus(7))).fetchone()["n"]
        worst_words = c.execute(
            "SELECT target, MIN(score) s FROM pron_attempts WHERE user_id=? AND day>=? "
            "GROUP BY target ORDER BY s LIMIT 3", (user_id, today_minus(7))).fetchall()
    return {
        "talk_sessions": talk_sessions,
        "total_minutes": total_minutes,
        "pron_total": pron_total,
        "pron_great": pron_great,
        "week_minutes": {r["kind"]: r["m"] for r in week_minutes},
        "week_pron_avg": week_pron,
        "prev_week_pron_avg": prev_week_pron,
        "week_active_cards": week_cards,
        "week_lessons": week_lessons,
        "week_worst_words": [(r["target"], r["s"]) for r in worst_words],
    }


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


# ---------------- premium / content gating ----------------

FREE_ROAM_DAYS = 5        # days 1-5 are open to everyone, any order
PREMIUM_FROM_DAY = 20     # day 20 onwards requires premium


def lesson_day_of(lesson_id: str) -> int:
    """'w07d3' -> absolute curriculum day."""
    try:
        return (int(lesson_id[1:3]) - 1) * 6 + int(lesson_id[4])
    except Exception:
        return -1


def day_access(user: dict, day: int, completed: set[str]) -> tuple[str, str]:
    """Access status for a curriculum day: ('ok'|'locked'|'paywall', reason)."""
    if day >= PREMIUM_FROM_DAY and not has_active_access(user):
        return "paywall", f"Days {PREMIUM_FROM_DAY}+ require an active access pass."
    if day <= FREE_ROAM_DAYS or day <= int(user.get("curriculum_day", 1)):
        return "ok", ""
    done_days = {lesson_day_of(lid) for lid in completed}
    if day - 1 in done_days:
        return "ok", ""
    return "locked", f"Finish day {day - 1} first — one step at a time, c'est la méthode !"


def set_kv(key: str, value: bytes):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO kv (k, v) VALUES (?,?)", (key, value))


def get_kv(key: str) -> bytes | None:
    with conn() as c:
        row = c.execute("SELECT v FROM kv WHERE k=?", (key,)).fetchone()
    return row["v"] if row else None


def has_active_access(user: dict | None) -> bool:
    """Existing premium users without an expiry keep lifetime access."""
    if not user or not user.get("premium"):
        return False
    until = user.get("premium_until")
    if not until:
        return True
    try:
        return date.fromisoformat(str(until)[:10]) >= date.today()
    except ValueError:
        return False


def access_expires_on(user: dict | None) -> str | None:
    return user.get("premium_until") if user and has_active_access(user) else None


def grant_access(user_id: int, days: int) -> str:
    """Grant or extend a fixed-duration pass and return its expiry date."""
    with conn() as c:
        row = c.execute("SELECT premium, premium_until FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise ValueError("User not found")
        today = date.today()
        current = None
        if row["premium_until"]:
            try:
                current = date.fromisoformat(str(row["premium_until"])[:10])
            except ValueError:
                pass
        start = current if current and current >= today else today
        expiry = start + timedelta(days=days)
        c.execute("UPDATE users SET premium=1, premium_until=? WHERE id=?",
                  (expiry.isoformat(), user_id))
    return expiry.isoformat()


def completed_foundations(user_id: int) -> set[str]:
    with conn() as c:
        rows = c.execute(
            "SELECT track_id FROM foundation_progress WHERE user_id=?", (user_id,)
        ).fetchall()
    return {row["track_id"] for row in rows}


def complete_foundation(user_id: int, track_id: str) -> None:
    with conn() as c:
        c.execute(
            "INSERT OR IGNORE INTO foundation_progress (user_id, track_id, completed_at)"
            " VALUES (?,?,?)",
            (user_id, track_id, datetime.utcnow().isoformat()),
        )


def generate_unlock_code(user_id: int | None = None, access_days: int | None = None) -> str:
    """Create a one-time unlock code. If user_id is given the code is *bound* to
    that account, so forwarding it to a friend does nothing."""
    raw = secrets.token_hex(6).upper()
    code = f"FOF-{raw[:4]}-{raw[4:8]}"
    with conn() as c:
        c.execute("INSERT INTO unlock_codes (code_hash, created_at, issued_to, access_days) VALUES (?,?,?,?)",
                  (hashlib.sha256(code.encode()).hexdigest(),
               datetime.utcnow().isoformat(), user_id,
               access_days or config.ACCESS_DAYS))
    return code


def redeem_unlock_code(user_id: int, code: str) -> tuple[bool, str]:
    h = hashlib.sha256(code.strip().upper().encode()).hexdigest()
    access_days = config.ACCESS_DAYS
    with conn() as c:
        row = c.execute("SELECT * FROM unlock_codes WHERE code_hash=?", (h,)).fetchone()
        if not row:
            return False, "That code isn't valid — check for typos (format: FOF-XXXX-XXXX)."
        if row["used_by"]:
            return False, "That code has already been used."
        if row["issued_to"] and row["issued_to"] != user_id:
            return False, ("This code belongs to a different account. Codes are tied to the "
                           "email that paid — log in with that account, or buy your own.")
        c.execute("UPDATE unlock_codes SET used_by=?, used_at=? WHERE code_hash=?",
                  (user_id, datetime.utcnow().isoformat(), h))
        access_days = int(row["access_days"] or config.ACCESS_DAYS)
    expiry = grant_access(user_id, access_days)
    return True, f"Access active through {expiry}. Keep the momentum going ! 🎉"


# ---------------- payment requests (learner claims → owner approves) ----------------

def create_payment_request(user_id: int, txn_ref: str, amount: int) -> tuple[bool, str]:
    txn_ref = txn_ref.strip()
    if len(txn_ref) < 6:
        return False, "That doesn't look like a transaction ID — copy it from your UPI app."
    with conn() as c:
        dup = c.execute("SELECT id FROM payment_requests WHERE txn_ref=? AND status!='rejected'",
                        (txn_ref,)).fetchone()
        if dup:
            return False, "That transaction ID has already been submitted."
        pending = c.execute(
            "SELECT id FROM payment_requests WHERE user_id=? AND status='pending'",
            (user_id,)).fetchone()
        if pending:
            return False, "You already have a request awaiting review — hang tight !"
        c.execute("INSERT INTO payment_requests (user_id, txn_ref, amount, created_at)"
                  " VALUES (?,?,?,?)",
                  (user_id, txn_ref, amount, datetime.utcnow().isoformat()))
    return True, "Received ! We'll verify and email your unlock code shortly."


def my_payment_request(user_id: int) -> dict | None:
    with conn() as c:
        row = c.execute("SELECT * FROM payment_requests WHERE user_id=?"
                        " ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
    return dict(row) if row else None


def cancel_payment_request(user_id: int) -> bool:
    """Let a learner withdraw their own pending claim.

    Without this, one typo in the UTR left them staring at 'awaiting review'
    forever with no way to correct it — the request blocks the form, and only the
    owner could clear it."""
    with conn() as c:
        cur = c.execute("DELETE FROM payment_requests WHERE user_id=? AND status='pending'",
                        (user_id,))
        return cur.rowcount > 0


def pending_payments() -> list[dict]:
    with conn() as c:
        rows = c.execute(
            "SELECT p.*, u.username, u.email, u.display_name FROM payment_requests p"
            " JOIN users u ON u.id = p.user_id"
            " WHERE p.status='pending' ORDER BY p.id ASC").fetchall()
    return [dict(r) for r in rows]


def approve_payment(request_id: int) -> tuple[bool, str, str | None]:
    """Grant premium + mint a code bound to the payer. Single entry point so a real
    payment gateway can call exactly this later. Returns (ok, message, code)."""
    with conn() as c:
        row = c.execute("SELECT * FROM payment_requests WHERE id=?", (request_id,)).fetchone()
        if not row:
            return False, "Request not found.", None
        if row["status"] != "pending":
            return False, f"Already {row['status']}.", None
        uid = row["user_id"]
    code = generate_unlock_code(uid, config.ACCESS_DAYS)
    with conn() as c:
        c.execute("UPDATE payment_requests SET status='approved', decided_at=? WHERE id=?",
                  (datetime.utcnow().isoformat(), request_id))
    return True, f"Approved — {config.ACCESS_DAYS}-day code created.", code


def reject_payment(request_id: int, note: str = "") -> bool:
    with conn() as c:
        cur = c.execute("UPDATE payment_requests SET status='rejected', decided_at=?, note=?"
                        " WHERE id=? AND status='pending'",
                        (datetime.utcnow().isoformat(), note, request_id))
        return cur.rowcount > 0


def set_premium(username: str, flag: bool) -> bool:
    with conn() as c:
        cur = c.execute("UPDATE users SET premium=?, premium_until=NULL WHERE username=?",
                        (1 if flag else 0, username.strip()))
        return cur.rowcount > 0


def set_premium_any(identifier: str, flag: bool) -> bool:
    """Grant/revoke premium by username OR email."""
    row = find_user(identifier)
    if not row:
        return False
    with conn() as c:
        c.execute("UPDATE users SET premium=?, premium_until=NULL WHERE id=?",
                  (1 if flag else 0, row["id"]))
    return True


def admin_stats() -> dict:
    with conn() as c:
        total = c.execute("SELECT COUNT(*) n FROM users WHERE deleted_at IS NULL").fetchone()["n"]
        prem = c.execute(
            "SELECT COUNT(*) n FROM users WHERE premium=1"
            " AND (premium_until IS NULL OR premium_until>=?)",
            (date.today().isoformat(),),
        ).fetchone()["n"]
        codes_unused = c.execute(
            "SELECT COUNT(*) n FROM unlock_codes WHERE used_by IS NULL").fetchone()["n"]
        codes_used = c.execute(
            "SELECT COUNT(*) n FROM unlock_codes WHERE used_by IS NOT NULL").fetchone()["n"]
        pending = c.execute(
            "SELECT COUNT(*) n FROM payment_requests WHERE status='pending'").fetchone()["n"]
        recent = c.execute(
            "SELECT username, display_name, email, level, curriculum_day, premium, created_at "
            "FROM users WHERE deleted_at IS NULL ORDER BY id DESC LIMIT 20").fetchall()
    return {"total": total, "premium": prem, "codes_unused": codes_unused,
            "codes_used": codes_used, "pending": pending,
            "recent": [dict(r) for r in recent]}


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


_LAST_BACKUP_ERROR = None  # surfaced on the admin tab so failures aren't silent


def hf_backup():
    """Push the SQLite file to a private HF dataset. No-op unless configured."""
    global _LAST_BACKUP_ERROR
    token, repo = _hf_cfg()
    if not (token and repo and DB_PATH.exists()):
        _LAST_BACKUP_ERROR = "not configured (HF_TOKEN / FOF_BACKUP_REPO missing)"
        return False
    try:
        from huggingface_hub import HfApi
        HfApi(token=token).upload_file(
            path_or_fileobj=str(DB_PATH), path_in_repo="frenchonthefly.db",
            repo_id=repo, repo_type="dataset",
        )
        _MARKER.write_text(str(time.time()))
        _LAST_BACKUP_ERROR = None
        return True
    except Exception as e:
        _LAST_BACKUP_ERROR = f"{type(e).__name__}: {e}"
        return False


def hf_status():
    """Health of the cloud backup, for the owner dashboard."""
    token, repo = _hf_cfg()
    if not (token and repo):
        missing = ", ".join(n for n, v in (("HF_TOKEN", token),
                                           ("FOF_BACKUP_REPO", repo)) if not v)
        return {"ok": False, "repo": repo, "last": None,
                "detail": f"Not configured — missing {missing}. "
                          "Users will be LOST on every restart."}
    try:
        last = float(_MARKER.read_text()) if _MARKER.exists() else 0.0
    except Exception:
        last = 0.0
    if not last:
        return {"ok": False, "repo": repo, "last": None,
                "detail": _LAST_BACKUP_ERROR or "Configured, but no backup has run yet."}
    mins = int((time.time() - last) / 60)
    return {"ok": _LAST_BACKUP_ERROR is None, "repo": repo, "last": mins,
            "detail": _LAST_BACKUP_ERROR or f"Last backup {mins} min ago."}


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
