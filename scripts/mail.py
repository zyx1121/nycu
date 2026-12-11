#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU registered mail atoms (mailsys.nycu.edu.tw/mailnotify): letters and parcels waiting at the mail room.

The Documents Section lists registered letters by recipient name in a Big5
search page (mails_results.asp). Reached through the portal SSO relay. The
search matches names, so another student with the same name shows up too.

Read-only.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import re
from typing import Any, Optional
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import rows  # noqa: E402
from _nycu_portal import PortalError, api, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU registered mail atoms (read-only).")
console = Console()

SYS_DIRECT = "mailnotify"
BASE = "https://mailsys.nycu.edu.tw/mailnotify/"
_HEAD = {"編號": "serial", "日期": "date", "收件者": "recipient", "單位名稱": "sender_unit", "郵件號碼": "letter_no", "備註": "note", "領取地": "pickup"}


def parse_letters(page: str) -> list[dict[str, Any]]:
    """Rows of mails_results.asp. Header cells are bilingual, e.g. 編號(Serial Number)."""
    table = rows(page)
    head = next((r for r in table if r and r[0].startswith("編號")), None)
    if not head:
        return []
    keys = [next((v for k, v in _HEAD.items() if h.startswith(k)), None) for h in head]
    out = []
    for r in table:
        if r is head or len(r) != len(head):
            continue
        item: dict[str, Any] = {k: (v or None) for k, v in zip(keys, r) if k}
        m = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", item.get("date") or "")
        if m:
            item["date"] = f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}"
        out.append(item)
    out.sort(key=lambda x: x.get("date") or "", reverse=True)
    return out


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("list", help="List registered letters and parcels waiting for you (by your portal name), newest first.")
def list_letters(
    name: Optional[str] = typer.Option(None, "--name", help="Recipient name. Default: your portal name."),
    letter_no: Optional[str] = typer.Option(None, "--letter-no", help="Search one letter number instead."),
) -> None:
    try:
        opener, _page, _url = relay(SYS_DIRECT)
        if not name and not letter_no:
            name = (api("getUserStatus").get("name") or "").strip()
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    if not name and not letter_no:
        fail("no name to search", why="the portal returned no name", hint="pass name")
    body = urlencode({"textName": name or "", "textMailNo": letter_no or "", "button": "查詢(Go)"}, encoding="big5", errors="replace").encode()
    req = Request(BASE + "mails_results.asp", data=body, headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with opener.open(req, timeout=60) as r:
            page = r.read().decode("big5", errors="replace")
    except URLError as e:
        fail("the mail system did not answer", why=str(e), hint="try again later")
    data = parse_letters(page)
    emit(data, {"count": len(data), "searched": "letter number" if letter_no else "name", "note": "name search: a student with the same name also matches"},
         human=lambda d, _m: [console.print(f"{x.get('date')}  {x.get('sender_unit')}  {x.get('pickup')}") for x in d])


if __name__ == "__main__":
    app()
