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
unread message marks it read, as the website does. Sending is not built:
the site's new-message entry point has not been found yet.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import html as _html
import re
from typing import Any, Optional
from urllib.error import URLError
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import rows, text  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU E3 web atoms (read-only).")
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


if __name__ == "__main__":
    app()
