#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU classroom booking atoms (classroom.nycu.edu.tw, 教室借用): campuses, free rooms, my bookings.

The portal relay lands on /rest/auth/user/authentication/ssologin with an
ssoToken; POST /rest/auth/user/authentication/ssoToken turns it into an
authToken header for the REST API. Read-only: booking and cancelling are not
built yet, because their request bodies have not been captured.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import html
import json
import re
from datetime import date as _date
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU classroom booking atoms (read-only).")
console = Console()

BASE = "https://classroom.nycu.edu.tw"


class Space:
    def __init__(self) -> None:
        try:
            self.opener, page, url = relay("classroom")
        except PortalError as e:
            fail(e.message, why=e.why, hint=e.hint)
        m = re.search(r"ssoToken=([^&'\"\s]+)", html.unescape(page) + " " + url)
        if not m:
            fail("classroom sign-in failed", why="the relay gave no sign-in token", hint="try again later")
        self.headers: dict[str, str] = {}
        auth = self.call("/rest/auth/user/authentication/ssoToken", form={"ssoToken": m.group(1)})
        if not isinstance(auth, dict) or not auth.get("authToken"):
            fail("classroom sign-in failed", why="no authToken in the answer", hint="try again later")
        self.headers = {"authToken": auth["authToken"]}

    def call(self, path: str, query: Optional[dict] = None, form: Optional[dict] = None) -> Any:
        headers = {"Accept": "application/json", "User-Agent": "Mozilla/5.0", **self.headers}
        data = None
        if form is not None:
            data, headers["Content-Type"] = urlencode(form).encode(), "application/x-www-form-urlencoded"
        url = BASE + path + ("?" + urlencode(query) if query else "")
        try:
            with self.opener.open(Request(url, data=data, headers=headers), timeout=60) as r:
                raw = r.read()
        except HTTPError as e:
            fail("the classroom system refused the request", why=f"{path}: HTTP {e.code}", hint="check the date and campus")
        except URLError as e:
            fail("the classroom system did not answer", why=str(e), hint="try again later")
        return json.loads(raw) if raw.strip() else None

    def pager(self, path: str, size: int = 50, query: Optional[dict] = None) -> list[dict]:
        q = {"pagerString": json.dumps({"pageSize": size})}
        if query:
            q["queryString"] = json.dumps(query)
        return (self.call(path, q) or {}).get("resultList") or []


def campus_rows(cates: list[dict]) -> list[dict[str, Any]]:
    return [{"id": c.get("cateId"), "name": c.get("name"), "booking_type": c.get("bookingType"), "rules": (c.get("bookingDesc") or "").strip() or None} for c in cates]


def room_rows(rooms: list[dict]) -> list[dict[str, Any]]:
    """Rooms the site lists as free for the asked slot (it filters by the slot itself)."""
    out = []
    for r in rooms:
        loc = r.get("resourceLocation") or {}
        out.append({"id": r.get("rid"), "room": r.get("name") or r.get("code"), "building": loc.get("name"),
                    "price": r.get("rentalPrice") or 0})
    return sorted(out, key=lambda x: (x["building"] or "", x["room"] or ""))


def check_slot(day: str, start: str, end: str) -> None:
    try:
        _date.fromisoformat(day)
    except ValueError:
        fail("invalid date", why=f"got {day!r}", hint="use YYYY-MM-DD")
    for t in (start, end):
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
            fail("invalid time", why=f"got {t!r}", hint="use HH:MM, 24-hour")
    if start >= end:
        fail("the end is not after the start", why=f"{start} to {end}", hint="pass an end time later than the start")


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("campuses", help="List the room groups (one per campus) and their booking rules.")
def campuses() -> None:
    data = campus_rows(Space().pager("/rest/council/common/resourceCates/pager", query={"status": "Y"}))
    emit(data, {"count": len(data)}, human=lambda d, _m: [console.print(x["name"]) for x in d])


@app.command("free", help="List rooms free for a time slot on one campus.")
def free(
    day: str = typer.Option(..., "--date", help="YYYY-MM-DD."),
    start: str = typer.Option(..., "--from", help="HH:MM."),
    end: str = typer.Option(..., "--to", help="HH:MM."),
    campus: str = typer.Option("光復", "--campus", help="Part of a room group name, e.g. 光復, 陽明, 博愛."),
    building: Optional[str] = typer.Option(None, "--building", help="Part of a building name."),
) -> None:
    check_slot(day, start, end)
    s = Space()
    cates = [c for c in s.pager("/rest/council/common/resourceCates/pager", query={"status": "Y"}) if campus in (c.get("name") or "")]
    if not cates:
        fail("no such campus", why=f"no room group matches {campus!r}", hint="see classroom_list_campuses")
    d = day.replace("-", "/")
    rooms = s.call("/rest/council/user/resourceAndBookings/available",
                   {"bookingStartDate": f"{d} {start}:00", "bookingEndDate": f"{d} {end}:00", "cateId": cates[0]["cateId"]}) or []
    data = room_rows(rooms)
    if building:
        data = [r for r in data if building in (r["building"] or "")]
    emit(data, {"count": len(data), "campus": cates[0].get("name"), "date": day, "from": start, "to": end},
         human=lambda d_, _m: [console.print(f"{x['building']} {x['room']}") for x in d_])


@app.command("bookings", help="List my classroom bookings, my violation records and any suspension.")
def bookings() -> None:
    s = Space()
    mine = s.pager("/rest/council/user/bookings/pager")
    rows = [{"id": b.get("bid") or b.get("id"), "room": b.get("mainResourceName"), "from": b.get("bookingStartDate"), "to": b.get("bookingEndDate"),
             "status": b.get("status") or b.get("bookingStatus"), "purpose": b.get("subject") or b.get("purpose")} for b in mine]
    violations = s.pager("/rest/council/user/bookingViolationDetails/pager")
    suspension = s.call("/rest/council/user/suspensionRecords/current")
    emit({"bookings": rows, "violations": len(violations), "suspended": bool(suspension)}, {"count": len(rows)})


if __name__ == "__main__":
    app()
