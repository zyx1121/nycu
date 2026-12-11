#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich"]
# ///
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import URLError
from urllib.parse import urlsplit, parse_qs

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("e3p", ROOT / "scripts/e3p.py")
e3p = importlib.util.module_from_spec(spec)
sys.modules["e3p"] = e3p
spec.loader.exec_module(e3p)
CREDS = {"base": "https://example.test", "token": "synthetic-token&value", "userid": 123}


class DownloadTest(unittest.TestCase):
    def failure(self, url, opener=None):
        captured = io.StringIO()
        with patch.object(e3p, "_load_creds", return_value=CREDS), patch.object(e3p, "build_opener", return_value=opener) as builder:
            with contextlib.redirect_stdout(captured), self.assertRaises(SystemExit):
                e3p.download(url, out=Path("unused"))
        return captured.getvalue(), builder

    def test_foreign_or_non_file_urls_never_receive_credentials(self):
        for url in ["https://foreign.test/pluginfile.php/file", "http://example.test/pluginfile.php/file", "https://example.test/not-a-file", "https://user@example.test/pluginfile.php/file"]:
            with self.subTest(url=url):
                output, builder = self.failure(url)
                builder.assert_not_called()
                self.assertNotIn(CREDS["token"], output)
                self.assertEqual(json.loads(output)["error"]["message"], "invalid download URL")

    def test_failed_download_never_reports_token_or_request_url(self):
        opener = MagicMock()
        opener.open.side_effect = URLError("failed https://example.test/pluginfile.php/file?token=" + CREDS["token"])
        output, _ = self.failure("https://example.test/pluginfile.php/file", opener)
        self.assertNotIn(CREDS["token"], output)
        self.assertNotIn("token=", output)
        self.assertEqual(json.loads(output)["error"]["message"], "download failed")

    def test_success_encodes_token_once_and_writes_requested_file(self):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value = b"example file"
        with tempfile.TemporaryDirectory() as tmp, patch.object(e3p, "_load_creds", return_value=CREDS), patch.object(e3p, "build_opener", return_value=opener):
            out = Path(tmp) / "file.pdf"
            with contextlib.redirect_stdout(io.StringIO()):
                e3p.download("https://example.test/webservice/pluginfile.php/file.pdf?token=old&forcedownload=1", out=out)
            request = opener.open.call_args.args[0]
            query = parse_qs(urlsplit(request.full_url).query)
            self.assertEqual(query["token"], [CREDS["token"]])
            self.assertEqual(query["forcedownload"], ["1"])
            self.assertEqual(out.read_bytes(), b"example file")

    def test_cross_origin_redirect_is_rejected(self):
        with self.assertRaises(ValueError):
            e3p._DownloadRedirect(CREDS["base"]).redirect_request(None, None, 302, "", {}, "https://foreign.test/pluginfile.php/file")


class AnnouncementsTest(unittest.TestCase):
    def test_html_to_text_keeps_paragraphs(self):
        self.assertEqual(e3p._html_to_text("<p>Hi&nbsp; all</p><p>Line<br>two</p>"), "Hi all\nLine\ntwo")

    def test_lists_recent_news_posts_only(self):
        now = int(e3p.datetime.now().timestamp())
        def ws(function, **params):
            if function == "mod_forum_get_forums_by_courses":
                return [{"id": 1, "course": 9, "type": "news"}, {"id": 2, "course": 9, "type": "general"}]
            self.assertEqual(params["forumid"], 1)
            return {"discussions": [
                {"discussion": 5, "subject": "old", "created": now - 40 * 86400, "pinned": True, "message": ""},
                {"discussion": 6, "subject": "new", "created": now - 86400, "message": "<p>hello</p>", "attachments": [{"filename": "a.pdf", "fileurl": "https://example.test/webservice/pluginfile.php/a.pdf"}]},
            ]}
        captured = io.StringIO()
        with patch.object(e3p, "_load_creds", return_value=CREDS), patch.object(e3p, "_ws", side_effect=ws), contextlib.redirect_stdout(captured):
            e3p.announcements(courseid=9, days=30, limit=20)
        out = captured.getvalue()
        self.assertNotIn(CREDS["token"], out)
        rows = json.loads(out)["data"]
        self.assertEqual([r["subject"] for r in rows], ["new"])
        self.assertEqual(rows[0]["message"], "hello")
        self.assertEqual(rows[0]["url"], "https://example.test/mod/forum/discuss.php?d=6")
        self.assertEqual(rows[0]["attachments"][0]["name"], "a.pdf")


class ReadToolsTest(unittest.TestCase):
    def run_command(self, command, ws, **kwargs):
        captured = io.StringIO()
        with patch.object(e3p, "_load_creds", return_value=CREDS), patch.object(e3p, "_ws", side_effect=ws), contextlib.redirect_stdout(captured):
            command(**kwargs)
        out = captured.getvalue()
        self.assertNotIn(CREDS["token"], out)
        return json.loads(out)

    def assignments(self, **kwargs):
        now = int(e3p.datetime.now().timestamp())
        def mk(i, name, due, intro="x"):
            return {"id": i, "cmid": i, "name": name, "duedate": due, "intro": intro}
        def ws(function, **params):
            return {"courses": [{"id": 1, "shortname": "C", "assignments": [
                mk(1, "none", 0, "<p>A &amp; B</p><p>Line<br>two</p>"), mk(2, "later", now + 2000), mk(3, "soon", now + 1000), mk(4, "past", now - 1000)]}]}
        out = self.run_command(e3p.assignments, ws, courseid=1, status=False, **kwargs)
        return [r["name"] for r in out["data"]], out["data"]

    def test_assignments_sort_without_due_date_last(self):
        names, data = self.assignments(upcoming=False)
        self.assertEqual(names, ["past", "soon", "later", "none"])
        self.assertEqual(next(r for r in data if r["name"] == "none")["intro"], "A & B\nLine\ntwo")

    def test_assignments_upcoming_keeps_items_due_from_now(self):
        names, _ = self.assignments(upcoming=True)
        self.assertEqual(names, ["soon", "later"])

    def test_updates_names_changed_modules(self):
        def ws(function, **params):
            if function == "core_course_get_updates_since":
                return {"instances": [
                    {"contextlevel": "module", "id": 7, "updates": [{"name": "configuration", "timeupdated": 100}, {"name": "contentfiles"}]},
                    {"contextlevel": "module", "id": 8, "updates": []},
                ]}
            return [{"modules": [{"id": 7, "modname": "resource", "name": "Slides", "url": "https://example.test/mod/resource/view.php?id=7"}]}]
        rows = self.run_command(e3p.updates, ws, courseid=9, days=7)["data"]
        self.assertEqual(rows, [{"courseid": 9, "cmid": 7, "modname": "resource", "name": "Slides", "url": "https://example.test/mod/resource/view.php?id=7", "changes": ["configuration", "contentfiles"], "timeupdated": 100, "timeupdated_iso": "1970-01-01T08:01:40+08:00"}])

    def test_notifications_filter_unread_and_strip_boilerplate(self):
        def ws(function, **params):
            self.assertEqual(params["useridto"], CREDS["userid"])
            return {"unreadcount": 1, "notifications": [
                {"id": 1, "subject": "a", "smallmessage": "<p>Changed.調整您的通知偏好設定</p>", "read": False, "timecreated": 2},
                {"id": 2, "subject": "b", "smallmessage": "Old", "read": True, "timecreated": 1},
            ]}
        out = self.run_command(e3p.notifications, ws, limit=20, unread=True)
        self.assertEqual([r["id"] for r in out["data"]], [1])
        self.assertEqual(out["data"][0]["text"], "Changed.")
        self.assertEqual(out["metadata"]["unreadcount"], 1)

    def test_discussion_skips_deleted_posts(self):
        def ws(function, **params):
            return {"posts": [
                {"id": 1, "parentid": None, "subject": "Q", "author": {"fullname": "A"}, "timecreated": 1, "message": "<p>q</p>"},
                {"id": 2, "parentid": 1, "subject": "Re", "author": {"fullname": "B"}, "timecreated": 2, "message": "", "isdeleted": True},
            ]}
        rows = self.run_command(e3p.discussion, ws, discussionid=5)["data"]
        self.assertEqual([(r["postid"], r["author"], r["message"]) for r in rows], [(1, "A", "q")])

    def test_quizzes_with_attempts(self):
        def ws(function, **params):
            if function == "mod_quiz_get_quizzes_by_courses":
                return {"quizzes": [{"id": 3, "course": 9, "coursemodule": 4, "name": "Quiz", "timeclose": 50, "attempts": 2, "grade": 10}]}
            self.assertEqual(params["quizid"], 3)
            return {"attempts": [{"attempt": 1, "state": "finished", "timestart": 10, "timefinish": 20, "sumgrades": 8}]}
        rows = self.run_command(e3p.quizzes, ws, courseid=9, status=True)["data"]
        self.assertEqual(rows[0]["attempts_allowed"], 2)
        self.assertEqual(rows[0]["attempts"][0]["state"], "finished")

    def test_due_overdue_flag(self):
        now = 1_700_000_000
        seen = {}
        def ws(function, **params):
            seen.update(params)
            return {"events": [
                {"name": "Past Due", "timesort": now - 3600, "course": {"shortname": "CS", "id": 1}, "url": "https://example.test/1", "modulename": "assign", "instance": 10},
                {"name": "Upcoming", "timesort": now + 3600, "course": {"shortname": "CS", "id": 1}, "url": "https://example.test/2", "modulename": "assign", "instance": 11},
            ]}
        fake_dt = MagicMock()
        fake_dt.now.return_value.timestamp.return_value = now
        with patch.object(e3p, "datetime", fake_dt):
            rows_default = self.run_command(e3p.due, ws, days=7, limit=10, overdue=False)["data"]
            self.assertEqual(seen["timesortfrom"], now)
            self.assertEqual([r["overdue"] for r in rows_default], [True, False])

            rows_overdue = self.run_command(e3p.due, ws, days=7, limit=10, overdue=True)["data"]
            self.assertEqual(seen["timesortfrom"], now - 7 * 86400)
            self.assertEqual([(r["name"], r["overdue"]) for r in rows_overdue], [("Past Due", True), ("Upcoming", False)])


class IsoTimeTest(unittest.TestCase):
    def test_iso_is_taipei_offset(self):
        self.assertEqual(e3p._iso(1797782340), "2026-12-20T23:59:00+08:00")
        self.assertEqual(e3p._iso("1797782340"), "2026-12-20T23:59:00+08:00")

    def test_iso_null_zero_and_junk_are_none(self):
        for v in (None, 0, "", "abc", 10**30):
            self.assertIsNone(e3p._iso(v))

    def test_add_iso_keeps_integer_and_skips_absent_fields(self):
        row = e3p._add_iso({"duedate": 1797782340, "cutoffdate": None}, "duedate", "cutoffdate", "missing")
        self.assertEqual(row["duedate"], 1797782340)
        self.assertEqual(row["duedate_iso"], "2026-12-20T23:59:00+08:00")
        self.assertIsNone(row["cutoffdate_iso"])
        self.assertNotIn("missing_iso", row)

    def test_assignments_command_emits_iso(self):
        def ws(function, **params):
            return {"courses": [{"id": 1, "shortname": "C", "assignments": [
                {"id": 1, "cmid": 1, "name": "a", "duedate": 1797782340, "intro": ""},
                {"id": 2, "cmid": 2, "name": "b", "duedate": 0, "intro": ""}]}]}
        captured = io.StringIO()
        with patch.object(e3p, "_load_creds", return_value=CREDS), patch.object(e3p, "_ws", side_effect=ws), contextlib.redirect_stdout(captured):
            e3p.assignments(courseid=1, status=False, upcoming=False)
        data = {r["name"]: r for r in json.loads(captured.getvalue())["data"]}
        self.assertEqual(data["a"]["duedate_iso"], "2026-12-20T23:59:00+08:00")
        self.assertIsNone(data["b"]["duedate"])
        self.assertIsNone(data["b"]["duedate_iso"])


if __name__ == "__main__": unittest.main()
