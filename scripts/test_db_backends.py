"""Exercise the real db API through the Turso shim against a libSQL engine.

Runs the same code paths the app uses, so an incompatibility shows up here
instead of in production.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import libsql
from core import db

# Force every db.conn() through the shim, backed by a throwaway libSQL file.
_path = os.path.join(tempfile.mkdtemp(), "shim.db")
_shared = db._TursoConn(libsql.connect(_path))
db._turso_conn = lambda url, token: _shared
db.config.turso_creds = lambda: ("libsql://fake", "tok")

ok = True


def check(label, cond, extra=""):
    global ok
    print(("  PASS  " if cond else "  FAIL  ") + label + (f"   {extra}" if extra else ""))
    if not cond:
        ok = False


def raises_keyerror(row):
    try:
        row["no_such_column"]
        return False
    except KeyError:
        return True
    except Exception:
        return False


print("\n== schema ==")
db.init_db()
check("init_db + PRAGMA migration", True)

print("\n== users ==")
res = db.create_user("shimuser", "hunter22", "Shim User", "shim@test.local")
check("create_user", res[0] is True, str(res[1]))
dupe = db.create_user("shimuser", "hunter22", "Dupe", "other@test.local")
check("duplicate username rejected (IntegrityError caught)", dupe[0] is False, str(dupe[1]))
dupe_mail = db.create_user("shimuser2", "hunter22", "Dupe2", "shim@test.local")
check("duplicate email rejected", dupe_mail[0] is False, str(dupe_mail[1]))

u = db.get_user(1)
check("get_user returns dict", isinstance(u, dict), str(type(u)))
check("dict has named keys", u.get("email") == "shim@test.local", str(u.get("email")))
check("defaults applied", u.get("curriculum_day") == 1, str(u.get("curriculum_day")))

print("\n== auth tokens (the bug that started this) ==")
tok = db.issue_token(1)
r1 = db.redeem_token(tok)
r2 = db.redeem_token(tok)
check("redeem works", bool(r1) and r1["email"] == "shim@test.local")
check("token is reusable across reloads", bool(r2))
db.revoke_token(tok)
check("revoke_token kills it", db.redeem_token(tok) is None)
check("garbage token rejected", db.redeem_token("not-a-real-token") is None)

print("\n== raw shim semantics ==")
with db.conn() as c:
    row = c.execute("SELECT id, username, email FROM users WHERE id=?", (1,)).fetchone()
    check("row['col']", row["username"] == "shimuser")
    check("row[int]", row[1] == "shimuser")
    check("dict(row)", dict(row)["email"] == "shim@test.local")
    check("'col' in row", "email" in row)
    check("len(row)", len(row) == 3)
    cols = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
    check("cursor is iterable (PRAGMA)", "email" in cols and "premium" in cols)
    check("fetchall -> named", c.execute("SELECT username FROM users").fetchall()[0]["username"] == "shimuser")
    check("missing column raises KeyError", raises_keyerror(row))
    n = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
    check("aggregate alias", n == 1, f"n={n}")

print("\n== blob (avatars) ==")
with db.conn() as c:
    c.execute("INSERT INTO kv (k, v) VALUES (?,?)", ("probe", b"\x00\x01\x02binary"))
with db.conn() as c:
    got = c.execute("SELECT v FROM kv WHERE k=?", ("probe",)).fetchone()["v"]
    check("blob roundtrip", bytes(got) == b"\x00\x01\x02binary", repr(got)[:40])

print("\n== progress / srs ==")
try:
    db.log_activity(1, "learn", 12.5, "day 1")
    check("log_activity", True)
except Exception as e:
    check("log_activity", False, f"{type(e).__name__}: {e}")
try:
    db.add_card(1, "le chien", "the dog", source="test")
    due = db.due_cards(1)
    check("add_card + due_cards", isinstance(due, list), f"{len(due)} due")
except Exception as e:
    check("add_card + due_cards", False, f"{type(e).__name__}: {e}")

print("\n" + ("ALL SHIM CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
sys.exit(0 if ok else 1)
