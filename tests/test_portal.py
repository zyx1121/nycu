#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import os

# Keep the tests away from the real credential store and config directory.
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()
os.environ["NYCU_CREDENTIAL_STORE"] = "file"
import _nycu_portal as portal
import _store
import importlib.util

_spec = importlib.util.spec_from_file_location("nycu_init", Path(__file__).resolve().parent.parent / "scripts" / "init.py")
nycu_init = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nycu_init)


class PortalRefreshTest(unittest.TestCase):
    def test_timeout_message_reauthenticates_once(self):
        timeout = b'{"status":"false","message":"token timeout."}'
        ok = b'{"status":"true"}'
        with patch.object(portal, "token", return_value=("old", "cache")), patch.object(portal, "_post_form", side_effect=[timeout, ok]), patch.object(portal, "login", return_value="new") as login, patch.object(portal, "_save_token") as save:
            self.assertEqual(portal.api("getUserStatus"), {"status": "true"})
            login.assert_called_once()
            save.assert_called_once_with("new")
            self.assertTrue(portal.last_call_relogged())

    def test_repeated_timeout_does_not_loop(self):
        timeout = b'{"status":"false","message":"token timeout."}'
        with patch.object(portal, "token", return_value=("old", "cache")), patch.object(portal, "_post_form", return_value=timeout) as post, patch.object(portal, "login", return_value="new") as login, patch.object(portal, "_save_token"):
            with self.assertRaises(portal.PortalError): portal.api("getUserStatus")
            login.assert_called_once()
            self.assertEqual(post.call_count, 2)

    def test_expired_jwt_is_not_reused(self):
        payload = base64.urlsafe_b64encode(json.dumps({"exp": 1}).encode()).decode().rstrip("=")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "portal.json"
            p.write_text(json.dumps({"token": "header." + payload + ".signature"}))
            with patch.object(portal, "_config_path", return_value=p), patch.object(portal, "login", return_value="fresh") as login, patch.object(portal, "_save_token"):
                self.assertEqual(portal.token(), ("fresh", "login"))
                login.assert_called_once()

    def test_relay_timeout_refreshes_once_before_returning_form(self):
        link = {"syslink": [{"sysURL": "https://timeclock.example.test"}]}
        form = '<form action="https://timeclock.example.test"><input name="jwt" value="synthetic"></form>'
        with patch.object(portal, "api", return_value=link), patch.object(portal, "token", return_value=("cached", "cache")) as token, patch.object(portal, "_post_form", side_effect=[b"token timeout.", form.encode()]), patch.object(portal, "_post_form_full", return_value=(b"landing", "https://timeclock.example.test")):
            _, html, _ = portal.relay("example")
            self.assertEqual(html, "landing")
            self.assertEqual(sum(call.kwargs.get("force") is True for call in token.call_args_list), 1)

    def test_relay_request_not_allowed_logs_in_again_once(self):
        link = {"syslink": [{"sysURL": "https://ympcs.example.test"}]}
        denied = b'{"status":"false","message":"request not allowed."}'
        form = '<form action="https://ympcs.example.test"><input name="jwt" value="synthetic"></form>'
        with patch.object(portal, "api", return_value=link), patch.object(portal, "token", return_value=("stale", "cache")) as token, patch.object(portal, "_post_form", side_effect=[denied, form.encode()]) as post, patch.object(portal, "_post_form_full", return_value=(b"landing", "https://ympcs.example.test")):
            _, html, _ = portal.relay("ympcs")
            self.assertEqual(html, "landing")
            self.assertEqual(sum(call.kwargs.get("force") is True for call in token.call_args_list), 1)
            self.assertEqual(post.call_count, 2)

    def test_relay_request_not_allowed_twice_does_not_loop(self):
        link = {"syslink": [{"sysURL": "https://ympcs.example.test"}]}
        denied = b'{"status":"false","message":"request not allowed."}'
        with patch.object(portal, "api", return_value=link), patch.object(portal, "token", return_value=("stale", "cache")) as token, patch.object(portal, "_post_form", return_value=denied) as post:
            with self.assertRaisesRegex(portal.PortalError, "returned no form"):
                portal.relay("ympcs")
            self.assertEqual(post.call_count, 2)
            self.assertEqual(sum(call.kwargs.get("force") is True for call in token.call_args_list), 1)

    def test_campus_restriction_does_not_reauthenticate(self):
        with patch.object(portal, "api", return_value={"syslink": [{"sysURL": "https://timeclock.example.test"}]}), patch.object(portal, "token", return_value=("cached", "cache")) as token, patch.object(portal, "_post_form", return_value=b"vpn-required"):
            with self.assertRaisesRegex(portal.PortalError, "requires a campus IP"):
                portal.relay("example")
            token.assert_called_once_with()


class InitStoreTest(unittest.TestCase):
    def setUp(self):
        _store.delete_all()

    def tearDown(self):
        _store.delete_all()

    def test_store_round_trip_uses_a_private_file(self):
        where = _store.put("portal", "s1234", "fake-pass")
        self.assertEqual(where, str(_store.file_path()))
        self.assertEqual(_store.file_path().stat().st_mode & 0o777, 0o600)
        self.assertEqual(portal.secret("kilo/nycu-portal"), ("s1234", "fake-pass"))

    def test_store_wins_over_the_older_sources(self):
        _store.put("totp", "s1234", "otpauth://totp/x?secret=JBSWY3DPEHPK3PXP")
        with patch.object(portal, "_keychain") as keychain, patch.object(portal, "_kilo_secret") as kilo:
            self.assertEqual(portal.secret("kilo/nycu-totp")[0], "s1234")
            keychain.assert_not_called()
            kilo.assert_not_called()

    def test_environment_fills_in_when_nothing_is_stored(self):
        env = {"NYCU_STUDENT_ID": "s1234", "NYCU_PASSWORD": "fake-pass", "NYCU_TOTP": "jbsw y3dp ehpk 3pxp"}
        with patch.dict(_store.os.environ, env):
            self.assertEqual(portal.secret("kilo/nycu-portal"), ("s1234", "fake-pass"))
            account, uri = portal.secret("kilo/nycu-totp")
            self.assertEqual(account, "s1234")
            self.assertIn("secret=JBSWY3DPEHPK3PXP", uri)
            _store.put("portal", "s9999", "stored-pass")
            self.assertEqual(portal.secret("kilo/nycu-portal"), ("s9999", "stored-pass"))

    def test_environment_salary_and_partial_values(self):
        self.assertEqual(_store.from_env("salaryweb", {"NYCU_NATIONAL_ID": "a123456789", "NYCU_SALARY_PASSWORD": "x"}), ("A123456789", "x"))
        self.assertEqual(_store.from_env("national-id", {"NYCU_NATIONAL_ID": "a123456789"}), ("A123456789", "A123456789"))
        self.assertIsNone(_store.from_env("portal", {"NYCU_PASSWORD": "x"}))
        self.assertEqual(_store.from_env("totp", {"NYCU_STUDENT_ID": "s1", "NYCU_TOTP": "otpauth://totp/a?secret=AB"}), ("s1", "otpauth://totp/a?secret=AB"))

    def test_nothing_stored_points_at_init(self):
        with patch.object(portal.sys, "platform", "linux"), patch.object(portal.shutil, "which", return_value=None), patch.object(portal.Path, "home", return_value=Path(tempfile.mkdtemp())):
            with self.assertRaisesRegex(portal.PortalError, "credentials missing") as ctx:
                portal.secret("kilo/nycu-portal")
            self.assertIn("npx -y @zyx1121/nycu init", ctx.exception.hint)

    def test_delete_all_removes_the_file(self):
        _store.put("portal", "s1234", "fake-pass")
        self.assertEqual(_store.delete_all(), [str(_store.file_path())])
        self.assertIsNone(_store.get("portal"))

    def test_totp_accepts_a_uri_or_a_bare_secret(self):
        uri = "otpauth://totp/NYCU:s1234?secret=JBSWY3DPEHPK3PXP&issuer=NYCU"
        self.assertEqual(nycu_init.normalize_totp(uri, "s1234"), uri)
        built = nycu_init.normalize_totp("jbsw y3dp ehpk 3pxp", "s1234")
        self.assertIn("secret=JBSWY3DPEHPK3PXP", built)
        self.assertEqual(len(portal.totp(built)), 6)
        for bad in ("", "not base32!", "otpauth://totp/x?issuer=NYCU", "otpauth-migration://offline?data=abc"):
            with self.assertRaises(ValueError):
                nycu_init.normalize_totp(bad, "s1234")


class SecretStoreTest(unittest.TestCase):
    def _fake_cli(self, folder: str, body: str) -> str:
        cli = Path(folder) / "kilo-secrets"
        cli.write_text("#!/bin/sh\n" + body)
        cli.chmod(0o755)
        return str(cli)

    def test_linux_reads_account_and_value_from_kilo_secrets(self):
        with tempfile.TemporaryDirectory() as d:
            cli = self._fake_cli(d, 'case "$3" in account) printf "s1234\\n";; value) printf "fake-pass\\n";; esac\n')
            with patch.object(portal.sys, "platform", "linux"), patch.object(portal.shutil, "which", return_value=cli):
                self.assertEqual(portal.secret("kilo/nycu-portal"), ("s1234", "fake-pass"))

    def test_missing_secret_names_the_field_not_a_value(self):
        with tempfile.TemporaryDirectory() as d:
            cli = self._fake_cli(d, 'echo "no $3 for $2" >&2; exit 1\n')
            with patch.object(portal.sys, "platform", "linux"), patch.object(portal.shutil, "which", return_value=cli):
                with self.assertRaisesRegex(portal.PortalError, "credentials missing") as ctx:
                    portal.secret("kilo/nycu-totp")
                self.assertIn("has no account", ctx.exception.why)


if __name__ == "__main__": unittest.main()
