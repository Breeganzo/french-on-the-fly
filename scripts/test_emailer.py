"""Offline regression tests for transactional email provider selection."""
import os
import unittest
from unittest.mock import patch

from core import emailer


class EmailerTests(unittest.TestCase):
    def setUp(self):
        emailer._LAST_ERROR = ""

    def test_brevo_is_preferred_when_configured(self):
        with patch.dict(
            os.environ,
            {"BREVO_API_KEY": "key", "EMAIL_FROM": "sender@example.com"},
            clear=True,
        ), patch.object(emailer, "_send_brevo") as send_brevo, patch.object(
            emailer, "_send_smtp"
        ) as send_smtp:
            self.assertTrue(emailer.send("learner@example.com", "Code", "123456"))
            send_brevo.assert_called_once()
            send_smtp.assert_not_called()

    def test_smtp_is_used_as_fallback_provider(self):
        with patch.dict(
            os.environ,
            {"SMTP_EMAIL": "sender@gmail.com", "SMTP_APP_PASSWORD": "app-password"},
            clear=True,
        ), patch.object(emailer, "_send_smtp") as send_smtp:
            self.assertTrue(emailer.send("learner@example.com", "Code", "123456"))
            send_smtp.assert_called_once()

    def test_missing_configuration_has_actionable_error(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(
            emailer, "_secret", return_value=""
        ):
            self.assertFalse(emailer.send("learner@example.com", "Code", "123456"))
            self.assertIn("BREVO_API_KEY", emailer.last_error())
            self.assertIn("SMTP_EMAIL", emailer.last_error())

    def test_provider_failure_is_reported(self):
        with patch.dict(
            os.environ,
            {"BREVO_API_KEY": "key", "EMAIL_FROM": "sender@example.com"},
            clear=True,
        ), patch.object(emailer, "_send_brevo", side_effect=OSError("network down")):
            self.assertFalse(emailer.send("learner@example.com", "Code", "123456"))
            self.assertIn("network down", emailer.last_error())

    def test_brevo_failure_falls_back_to_smtp(self):
        with patch.dict(
            os.environ,
            {
                "BREVO_API_KEY": "key",
                "EMAIL_FROM": "sender@example.com",
                "SMTP_EMAIL": "sender@gmail.com",
                "SMTP_APP_PASSWORD": "app-password",
            },
            clear=True,
        ), patch.object(emailer, "_send_brevo", side_effect=OSError("api down")), patch.object(
            emailer, "_send_smtp"
        ) as send_smtp:
            self.assertTrue(emailer.send("learner@example.com", "Code", "123456"))
            send_smtp.assert_called_once()


if __name__ == "__main__":
    unittest.main()