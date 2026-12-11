#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU E3 web atoms: pages the E3 web service API does not cover, read with a web session.

The portal relay for `e3alert` signs in to the E3 website itself, so these
commands need no E3 token. `warnings` reads the early warning system
(local/midtermwarning), where teachers flag students at risk mid-term.
`mail` and `read-mail` read E3's own mailbox (local/dcpcmail). Opening an
unread message marks it read, as the website does. `send-mail` writes a new
message: create.php makes a draft for a course, ajax.php sets its recipients,
compose.php sends it. Without --confirm it makes the draft only to look up the
recipients, then discards it, so nothing is sent. A real send has not been
tested, since it would mail other people.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import html as _html
import json
import re
from typing import Any, Optional
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import rows, text  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU E3 web atoms.")
console = Console()

WARNINGS = "https://e3p.nycu.edu.tw/local/midtermwarning/"


def main_region(page: str) -> str:
    m = re.search(r'(?is)<section[^>]*id="region-main"[^>]*>(.*?)</section>', page)
    return m.group(1) if m else page


def parse_warnings(page: str) -> dict[str, Any]:
    """Tabs and tables of the early warning page. A table's first row is its header."""
    region = main_region(page)
    tabs = [text(t) for t in re.findall(r'(?is)<a[^>]*class="[^"]*nav-link[^"]*"[^>]*>(.*?)</a>', region)]
    items = []
    for table in re.findall(r"(?is)<table\b.*?</table>", region):
        grid = rows(table)
        if len(grid) < 2:
            continue
        head = grid[0]
        for r in grid[1:]:
            if len(r) == len(head) and any(r):
                items.append({h or f"column{i + 1}": (v or None) for i, (h, v) in enumerate(zip(head, r))})
    notice = text(re.sub(r"(?is)<table\b.*?</table>|<ul[^>]*nav-tabs.*?</ul>", " ", region))
    return {"warnings": items, "tabs": tabs, "notice": notice or None}


MAIL = "https://e3p.nycu.edu.tw/local/dcpcmail/view.php"
FOLDERS = ("inbox", "sent", "drafts", "starred", "trash")


def _cls(fragment: str, name: str) -> Optional[str]:
    m = re.search(rf'(?is)<(\w+)[^>]*class="[^"]*\b{name}\b[^"]*"[^>]*>(.*?)</\1>', fragment)
    return text(m.group(2)) if m else None


def parse_mail_list(page: str, folder: str) -> list[dict[str, Any]]:
    """Rows of a dcpcmail folder page."""
    out = []
    for item in re.findall(r'(?is)<div class="mail_item([^"]*)">(.*?)</a></div>', page):
        classes, body = item
        mid = re.search(r"[?&](?:amp;)?m=(\d+)", body)
        summary = re.search(r'(?is)<span class="mail_summary">(.*)</span>\s*<span class="mail_date"', body)
        subject = re.sub(r'(?is)<span class="mail_(label|group_labels)[^"]*">.*?</span>', " ", summary.group(1)) if summary else ""
        date = re.search(r'class="mail_date" title="([^"]*)"', body)
        course = _cls(body, "mail_course")
        out.append({
            "id": mid.group(1) if mid else None,
            "from": _cls(body, "mail_users"),
            "subject": text(subject) or None,
            "course": course,
            "date": iso_date(_html.unescape(date.group(1))) if date else None,
            "unread": "mail_unread" in classes,
            "starred": "mail_starred" in body,
            "url": f"{MAIL}?t={folder}&m={mid.group(1)}" if mid else None,
        })
    return out


def iso_date(value: str) -> Optional[str]:
    """'2026年12月2日,23:01' -> '2026-12-02T23:01:00+08:00'."""
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日\D*(\d{1,2}):(\d{2})", value or "")
    if not m:
        return value or None
    y, mo, d, h, mi = (int(x) for x in m.groups())
    return f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:00+08:00"


def parse_mail(page: str, mid: str) -> dict[str, Any]:
    """One message page: subject, sender, recipients by role, date, body text and attachments."""
    view = re.search(r'(?is)<div class="mail_view">(.*)', page)
    v = view.group(1) if view else page
    recipients: dict[str, list[str]] = {}
    for role, names in re.findall(r'(?is)<span class="mail_role">(.*?)</span>(.*?)</div>', v):
        recipients.setdefault(text(role), []).extend(text(a) for a in re.findall(r"(?is)<a[^>]*>(.*?)</a>", names))
    body = re.search(r'(?is)<div class="mail_content">(.*?)</div>\s*<div id="local_dcpcmail_form', v) or re.search(r'(?is)<div class="mail_content">(.*?)</div>', v)
    files = [{"name": text(n), "url": _html.unescape(u)} for u, n in re.findall(r'(?is)<a[^>]*href="([^"]*pluginfile\.php[^"]*)"[^>]*>(.*?)</a>', v) if text(n)]
    date = re.search(r'(?is)<span class="mail_date"[^>]*>(.*?)</span>', v)
    subject = re.search(r"(?is)<h3[^>]*>(.*?)</h3>", v)
    return {
        "id": mid,
        "subject": text(subject.group(1)) if subject else None,
        "from": _cls(v, "user_from"),
        "recipients": recipients,
        "date": iso_date(text(date.group(1))) if date else None,
        "body": text(re.sub(r"(?i)<br\s*/?>|</p>", "\n", body.group(1))) if body else None,
        "attachments": files,
    }


def _mail_session():
    try:
        opener, _page, _url = relay("e3alert")
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    return opener


def _fetch(opener, url: str) -> str:
    try:
        with opener.open(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
            return r.read().decode("utf-8", errors="replace")
    except URLError as e:
        fail("E3 did not answer", why=str(e), hint="try again later")


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("warnings", help="List mid-term early warnings teachers raised for you. Empty when none.")
def warnings() -> None:
    try:
        _opener, page, url = relay("e3alert")
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    except URLError as e:
        fail("E3 did not answer", why=str(e), hint="try again later")
    if "midtermwarning" not in url:
        fail("the early warning page did not open", why=url, hint="sign in at e3p.nycu.edu.tw/local/midtermwarning to check")
    data = parse_warnings(page)
    emit(data, {"count": len(data["warnings"])}, human=lambda d, _m: console.print(d))


@app.command("mail", help="List E3 mail (站內信) in a folder, newest first.")
def mail(
    folder: str = typer.Option("inbox", "--folder", help="inbox, sent, drafts, starred or trash."),
    offset: int = typer.Option(0, "--offset", help="Skip this many messages."),
    unread: bool = typer.Option(False, "--unread", help="Only unread messages."),
) -> None:
    if folder not in FOLDERS:
        fail("invalid folder", why=f"got {folder!r}", hint="use " + ", ".join(FOLDERS))
    opener = _mail_session()
    page = _fetch(opener, f"{MAIL}?t={folder}&offset={max(0, offset)}")
    data = parse_mail_list(page, folder)
    if unread:
        data = [m for m in data if m["unread"]]
    total = re.search(r"(\d+)\s*-\s*(\d+)\s*(?:of|/|共)\s*(\d+)", text(page))
    emit(data, {"count": len(data), "folder": folder, "offset": offset, "total": int(total.group(3)) if total else None},
         human=lambda d, _m: [console.print(f"{'*' if x['unread'] else ' '} {x['date']}  {x['from']}  {x['subject']}") for x in d])


@app.command("read-mail", help="Read one E3 message. Opening an unread message marks it read.")
def read_mail(
    message_id: str = typer.Argument(..., help="Message id from `mail`."),
    folder: str = typer.Option("inbox", "--folder", help="The folder the id came from."),
) -> None:
    if not re.fullmatch(r"\d+", message_id):
        fail("invalid message id", why=f"got {message_id!r}", hint="take the id from e3p_list_mail")
    if folder not in FOLDERS:
        fail("invalid folder", why=f"got {folder!r}", hint="use " + ", ".join(FOLDERS))
    page = _fetch(_mail_session(), f"{MAIL}?t={folder}&m={message_id}&offset=0")
    if 'class="mail_view"' not in page:
        fail("no such message", why=f"message {message_id} did not open", hint="take the id and folder from e3p_list_mail")
    data = parse_mail(page, message_id)
    emit(data, human=lambda d, _m: console.print(f"{d['subject']}\n{d['from']} {d['date']}\n\n{d['body']}"))


MAILBASE = "https://e3p.nycu.edu.tw/local/dcpcmail/"
ROLES = {"to": 0, "cc": 1, "bcc": 2}


def form_value(page: str, name: str) -> Optional[str]:
    m = re.search(rf'<input[^>]*name="{re.escape(name)}"[^>]*value="([^"]*)"', page) or re.search(rf'<input[^>]*value="([^"]*)"[^>]*name="{re.escape(name)}"', page)
    return _html.unescape(m.group(1)) if m else None


def parse_courses(page: str) -> list[dict[str, str]]:
    """Courses offered in the new-message form, minus the site-wide entry (id 1)."""
    sel = re.search(r'(?is)<select[^>]*name="c"[^>]*>(.*?)</select>', page)
    opts = re.findall(r'(?is)<option value="(\d+)"[^>]*>(.*?)</option>', sel.group(1)) if sel else []
    return [{"id": v, "name": text(n)} for v, n in opts if v != "1"]


def parse_recipients(page: str) -> list[dict[str, str]]:
    """People in an ajax getrecipients answer: user id and display name."""
    return [{"id": uid, "name": text(name)} for uid, name in re.findall(
        r'(?is)data-role-recipient="(\d+)".*?<span class="mail_form_recipient_name">(.*?)</span>', page)]


def match_people(people: list[dict[str, str]], wanted: str) -> list[dict[str, str]]:
    exact = [p for p in people if p["id"] == wanted or p["name"] == wanted]
    return exact or [p for p in people if wanted.lower() in p["name"].lower()]


def _post(opener, url: str, fields: dict) -> tuple[str, str]:
    req = Request(url, data=urlencode(fields).encode(), headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with opener.open(req, timeout=60) as r:
            return r.geturl(), r.read().decode("utf-8", errors="replace")
    except URLError as e:
        fail("E3 did not answer", why=str(e), hint="try again later")


class Draft:
    """A new message draft in one course; discard() removes it unless it was sent."""

    def __init__(self, opener, course: str) -> None:
        self.opener, self.sent, self.unverified = opener, False, False
        page = _fetch(opener, MAILBASE + "create.php")
        url, self.page = _post(opener, MAILBASE + "create.php", {"sesskey": form_value(page, "sesskey") or "", "_qf__local_dcpcmail_create_form": 1,
                                                                 "mform_isexpanded_id_general": 1, "c": course, "continue": "continue"})
        m = re.search(r"compose\.php\?m=(\d+)", url)
        if not m:
            fail("E3 did not open a new message", why="no draft after create.php", hint="check the course id with e3p_send_mail's preview")
        self.id = m.group(1)
        self.sesskey = form_value(self.page, "sesskey") or ""

    def ajax(self, fields: dict) -> dict:
        _u, body = _post(self.opener, MAILBASE + "ajax.php", {"msgs": self.id, "sesskey": self.sesskey, "groupid": 0, "roleid": 0, **fields})
        try:
            return json.loads(body)
        except ValueError:
            fail("E3 gave an unexpected answer", why="ajax.php did not return JSON", hint="try again later")

    def people(self, search: str = "") -> list[dict[str, str]]:
        return parse_recipients(self.ajax({"search": search, "action": "getrecipients"}).get("html") or "")

    def set_recipients(self, picked: list[tuple[str, int]]) -> dict:
        return self.ajax({"search": "", "action": "updaterecipients", "recipients": ",".join(u for u, _ in picked), "roleids": ",".join(str(r) for _, r in picked)})

    def send(self, subject: str, body: str) -> str:
        page = _fetch(self.opener, MAILBASE + f"compose.php?m={self.id}")
        fields = {"m": self.id, "sesskey": form_value(page, "sesskey") or self.sesskey, "_qf__mail_compose_form": 1, "mform_isexpanded_id_general": 1,
                  "subject": subject, "content[text]": _html.escape(body).replace("\n", "<br>"), "content[format]": 1,
                  "content[itemid]": form_value(page, "content[itemid]") or "", "attachments": form_value(page, "attachments") or "", "send": "send"}
        url, _ = _post(self.opener, MAILBASE + "compose.php", fields)
        path = urlsplit(url).path
        # Only the redirect to the mailbox list (view.php) is a known success. Staying on
        # compose.php is a plain failure; any other page (login, error) leaves the outcome unknown.
        self.sent = url.startswith(MAILBASE) and path.endswith("/view.php")
        self.unverified = not self.sent and not path.endswith("/compose.php")
        return url

    def discard(self) -> None:
        if self.sent or self.unverified:
            return
        page = _fetch(self.opener, MAILBASE + f"compose.php?m={self.id}")
        _post(self.opener, MAILBASE + "compose.php", {"m": self.id, "sesskey": form_value(page, "sesskey") or self.sesskey, "_qf__mail_compose_form": 1,
                                                      "mform_isexpanded_id_general": 1, "discard": "discard"})


@app.command("send-mail", help="Write an E3 message to people in one course. Previews unless --confirm.")
def send_mail(
    course: Optional[str] = typer.Option(None, "--course", help="Course id; omit to list the courses you can write in."),
    to: list[str] = typer.Option([], "--to", help="A recipient's name (or part of it) or user id, repeatable."),
    cc: list[str] = typer.Option([], "--cc", help="Copy, repeatable."),
    bcc: list[str] = typer.Option([], "--bcc", help="Blind copy, repeatable."),
    subject: str = typer.Option("", "--subject", help="Subject. Required to send."),
    body: str = typer.Option("", "--body", help="Plain-text message. Required to send."),
    confirm: bool = typer.Option(False, "--confirm", help="Send it."),
) -> None:
    opener = _mail_session()
    courses = parse_courses(_fetch(opener, MAILBASE + "create.php"))
    if not course:
        emit({"sent": False, "courses": courses, "next": "pass course with an id from this list"}, {"count": len(courses), "confirm": False})
        return
    hit = [c for c in courses if c["id"] == course]
    if not hit:
        fail("no such course", why=f"course {course!r} is not one you can write in", hint="call without course to list them")
    draft = Draft(opener, course)
    try:
        picked: list[tuple[str, int]] = []
        resolved: dict[str, list[dict[str, str]]] = {"to": [], "cc": [], "bcc": []}
        problems: list[str] = []
        everyone = draft.people()
        for role, names in (("to", to), ("cc", cc), ("bcc", bcc)):
            for name in names:
                m = match_people(everyone, name.strip())
                if len(m) != 1:
                    problems.append(f"{role} {name!r} matches {len(m)} people" + (": " + ", ".join(p["name"] for p in m[:5]) if m else ""))
                    continue
                if any(u == m[0]["id"] for u, _ in picked):
                    problems.append(f"{m[0]['name']} is listed twice")
                    continue
                resolved[role].append(m[0])
                picked.append((m[0]["id"], ROLES[role]))
        blocked = problems + [msg for msg, bad in (("no recipient", not picked), ("subject is empty", not subject.strip()), ("body is empty", not body.strip())) if bad]
        data: dict[str, Any] = {"sent": False, "course": hit[0]["name"], "recipients": resolved, "subject": subject.strip(), "body": body.strip(), "blocked": blocked}
        if not confirm or blocked:
            data["next"] = ("fix: " + "; ".join(blocked)) if blocked else "call again with confirm=true to send it; E3 delivers it at once and it cannot be recalled"
            emit(data, {"confirm": False})
            return
        draft.set_recipients(picked)
        draft.send(subject.strip(), body.strip())
        if draft.unverified:
            fail("E3 may not have sent the message", why=f"after sending, E3 showed an unexpected page (not the mailbox); draft id {draft.id}",
                 hint="check e3p_list_mail folder=sent and folder=drafts before sending again")
        if not draft.sent:
            fail("E3 did not send the message", why="compose.php stayed on the form", hint="check e3p_list_mail folder=drafts and send it on the website")
        emit({**data, "sent": True, "blocked": []}, {"confirm": True})
    finally:
        draft.discard()


if __name__ == "__main__":
    app()
