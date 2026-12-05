"""Regression tests for fixed-duration access and Foundation Lab content."""
import os
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import libsql

from core import db
from core.config import ACCESS_DAYS
from core import config
from core.foundations import TRACKS
from core.content import all_lessons


class AccessModelTests(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		path = os.path.join(tempfile.mkdtemp(), "access.db")
		shared = db._TursoConn(libsql.connect(path))
		db._turso_conn = lambda url, token: shared
		db.config.turso_creds = lambda: ("libsql://fake", "token")
		db._schema_ready = False
		db.init_db()

	def setUp(self):
		with db.conn() as connection:
			for table in ("payment_requests", "unlock_codes", "foundation_progress", "users"):
				connection.execute(f"DELETE FROM {table}")
		ok, _, _ = db.create_user("learner", "hunter22", "Learner", "learner@test.local")
		self.assertTrue(ok)
		self.user_id = db.find_user("learner")["id"]

	def user(self):
		return db.get_user(self.user_id)

	def test_existing_lifetime_user_remains_active(self):
		with db.conn() as connection:
			connection.execute(
				"UPDATE users SET premium=1, premium_until=NULL WHERE id=?", (self.user_id,)
			)
		self.assertTrue(db.has_active_access(self.user()))

	def test_expired_pass_is_inactive(self):
		yesterday = (date.today() - timedelta(days=1)).isoformat()
		with db.conn() as connection:
			connection.execute(
				"UPDATE users SET premium=1, premium_until=? WHERE id=?",
				(yesterday, self.user_id),
			)
		self.assertFalse(db.has_active_access(self.user()))
		self.assertEqual(db.day_access(self.user(), db.PREMIUM_FROM_DAY, set())[0], "paywall")

	def test_code_activates_fixed_duration_pass(self):
		code = db.generate_unlock_code(self.user_id, ACCESS_DAYS)
		ok, message = db.redeem_unlock_code(self.user_id, code)
		self.assertTrue(ok, message)
		expiry = date.fromisoformat(db.get_user(self.user_id)["premium_until"])
		self.assertEqual(expiry, date.today() + timedelta(days=ACCESS_DAYS))

	def test_new_pass_extends_active_expiry(self):
		first = date.fromisoformat(db.grant_access(self.user_id, ACCESS_DAYS))
		second = date.fromisoformat(db.grant_access(self.user_id, ACCESS_DAYS))
		self.assertEqual(second, first + timedelta(days=ACCESS_DAYS))

	def test_payment_approval_creates_bound_code_without_double_grant(self):
		ok, _ = db.create_payment_request(self.user_id, "UTR123456", 199)
		self.assertTrue(ok)
		request = db.my_payment_request(self.user_id)
		ok, _, code = db.approve_payment(request["id"])
		self.assertTrue(ok)
		self.assertIsNotNone(code)
		self.assertFalse(db.has_active_access(self.user()))
		self.assertTrue(db.redeem_unlock_code(self.user_id, code)[0])
		self.assertTrue(db.has_active_access(self.user()))

	def test_foundation_progress_persists(self):
		db.complete_foundation(self.user_id, "alphabet")
		db.complete_foundation(self.user_id, "alphabet")
		self.assertEqual(db.completed_foundations(self.user_id), {"alphabet"})


class FoundationContentTests(unittest.TestCase):
	def test_foundation_tracks_cover_beginner_system(self):
		self.assertEqual(len(TRACKS), 6)
		self.assertEqual(
			{track["id"] for track in TRACKS},
			{"alphabet", "sounds", "sentence", "verbs", "connectors", "reactions"},
		)
		for track in TRACKS:
			self.assertGreaterEqual(len(track["items"]), 4)
			self.assertTrue(track["practice"])

	def test_missing_owner_email_never_grants_admin(self):
		original = config.get_admin_email
		try:
			config.get_admin_email = lambda: ""
			self.assertFalse(config.is_admin({"email": ""}))
			self.assertFalse(config.is_admin({"email": None}))
		finally:
			config.get_admin_email = original

	def test_curriculum_has_216_unique_sequenced_lessons(self):
		lessons = all_lessons()
		days = [lesson["day"] for lesson in lessons]
		ids = [lesson["id"] for lesson in lessons]
		self.assertEqual(len(lessons), 216)
		self.assertEqual(days, list(range(1, 217)))
		self.assertEqual(len(ids), len(set(ids)))

	def test_scenarios_span_absolute_beginner_to_b2(self):
		root = Path(__file__).resolve().parents[1]
		scenarios = json.loads((root / "content" / "scenarios.json").read_text())
		levels = {scenario["level"] for scenario in scenarios}
		self.assertGreaterEqual(len(scenarios), 15)
		self.assertTrue({"A0", "A1", "A2", "B1", "B2"}.issubset(levels))


if __name__ == "__main__":
	unittest.main()
