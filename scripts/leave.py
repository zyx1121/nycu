#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU student leave system atoms (stuoffcourse.nycu.edu.tw): list my leave forms.

Reached through the portal SSO relay. The site only answers campus
addresses, so off campus it needs the NYCU VPN.

Read-only: the script never opens the apply form.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import re
from typing import Any
from urllib.error import URLError
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import rows  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU student leave system atoms (read-only).")
console = Console()

SYS_DIRECT = "stuoffcourse"
BASE = "https://stuoffcourse.nycu.edu.tw/"
LISTS = {"pending": 3, "approved": 4, "rejected": 5}
_HEAD = {"請假單號": "form_id", "請假類別": "type", "事由": "reason", "請假日期": "dates", "假單狀態": "state"}


def parse_forms(page: str, status: str) -> list[dict[str, Any]]:
    """Rows of one form_list.php table. Student id and name columns are dropped."""
    table = rows(page)
    head = next((r for r in table if "請假單號" in r), None)
    if not head:
        return []
    keys = [_HEAD.get(h) for h in head]
    out = []
    for r in table:
        if r is head or len(r) != len(head) or not re.fullmatch(r"\d{6,}", r[0]):
            continue
        item: dict[str, Any] = {"status": status}
        for k, v in zip(keys, r):
            if k:
                item[k] = v or None
        m = re.findall(r"\d{4}/\d{2}/\d{2}", item.get("dates") or "")
        item["from"] = m[0].replace("/", "-") if m else None
        item["to"] = m[-1].replace("/", "-") if m else None
        item.pop("dates", None)
        item["url"] = f"{BASE}show_form.php?s={item['form_id']}"
        out.append(item)
    return out


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("list", help="List my leave forms: pending, approved, rejected, or all.")
def list_forms(status: str = typer.Option("all", "--status", help="pending, approved, rejected or all.")) -> None:
    if status != "all" and status not in LISTS:
        fail("invalid status", why=f"got {status!r}", hint="use pending, approved, rejected or all")
    try:
        opener, _page, _url = relay(SYS_DIRECT)
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    data: list[dict[str, Any]] = []
    for name, t in LISTS.items():
        if status not in ("all", name):
            continue
        try:
            with opener.open(Request(f"{BASE}form_list.php?t={t}", headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                data += parse_forms(r.read().decode("utf-8", errors="replace"), name)
        except URLError:
            fail("the leave system did not answer", why="it only answers campus addresses", hint="connect to the NYCU VPN, then try again")
    data.sort(key=lambda f: f.get("from") or "", reverse=True)
    emit(data, {"count": len(data)}, human=lambda d, _m: [console.print(f"{f['from']}  {f['type']}  {f['status']}  {f['reason']}") for f in d])


if __name__ == "__main__":
    app()
