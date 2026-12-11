#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU classroom booking atoms (classroom.nycu.edu.tw, 教室借用): campuses, free rooms, my bookings.

The portal relay lands on /rest/auth/user/authentication/ssologin with an
ssoToken; POST /rest/auth/user/authentication/ssoToken turns it into an
authToken header for the REST API.

`book` and `cancel` preview unless --confirm. Their request bodies follow the
site's own front end (POST /rest/council/user/bookings, PUT
/rest/council/user/bookings/<id>/status/cancel); neither has been sent for real.
Most campuses send a booking to the room's office for review, and most reasons
carry a fee, so the preview shows both before anything is sent.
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

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU classroom booking atoms.")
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

    def call(self, path: str, query: Optional[dict] = None, form: Optional[dict] = None, body: Any = None, method: Optional[str] = None) -> Any:
        headers = {"Accept": "application/json", "User-Agent": "Mozilla/5.0", **self.headers}
        data = None
        if form is not None:
            data, headers["Content-Type"] = urlencode(form).encode(), "application/x-www-form-urlencoded"
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body, ensure_ascii=False).encode(), "application/json"
        url = BASE + path + ("?" + urlencode(query) if query else "")
        try:
            with self.opener.open(Request(url, data=data, headers=headers, method=method), timeout=60) as r:
                raw = r.read()
        except HTTPError as e:
            detail = ""
            try:
                err = json.loads(e.read() or b"{}")
                detail = f" {err.get('errorCode') or ''} {err.get('message') or ''}".rstrip()
            except (ValueError, OSError):
                pass
            fail("the classroom system refused the request", why=f"{path}: HTTP {e.code}{detail}", hint="check the date, room and reason")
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


# Periods as the site lists them: code, start, end. Fees count morning, afternoon and evening parts.
PERIODS = [("1", "08:00", "08:50"), ("2", "09:00", "09:50"), ("3", "10:10", "11:00"), ("4", "11:10", "12:00"), ("n", "12:20", "13:10"),
           ("5", "13:20", "14:10"), ("6", "14:20", "15:10"), ("7", "15:30", "16:20"), ("8", "16:30", "17:20"), ("9", "17:30", "18:20"),
           ("a", "18:30", "19:20"), ("b", "19:30", "20:20"), ("c", "20:30", "21:20"), ("d", "21:30", "22:20")]
_ORDER = [p[0] for p in PERIODS]


def period_span(codes: str) -> tuple[str, str]:
    """'34' -> ('10:10', '12:00'): from the first period's start to the last one's end, as the site books it."""
    picked = sorted({c for c in codes.lower() if c.strip()}, key=lambda c: _ORDER.index(c) if c in _ORDER else 99)
    if not picked or any(c not in _ORDER for c in picked):
        fail("invalid periods", why=f"got {codes!r}", hint="use period codes " + "".join(_ORDER) + ", e.g. 34 or 5678")
    idx = [_ORDER.index(c) for c in picked]
    if idx != list(range(idx[0], idx[-1] + 1)):
        fail("periods are not back to back", why=f"got {codes!r}", hint="book one block of consecutive periods")
    return PERIODS[idx[0]][1], PERIODS[idx[-1]][2]


def fee_parts(codes: str) -> int:
    """How many fee parts (morning, afternoon, evening) the periods touch, the site's own rule."""
    s = set(codes.lower())
    morning, afternoon, evening = bool(s & set("1234")), bool(s & set("5678")), bool(s & set("9abcd"))
    parts = (morning or ("n" in s and not afternoon)) + afternoon + evening
    return max(1, parts)


def fee_total(level_fee: float, parts: int, reason: dict) -> tuple[int, int]:
    """(discount percent, total) for one room and day."""
    if reason.get("feeRequired") != "Y":
        return 0, 0
    pct = reason.get("discountPercent") or 0
    return pct, round(level_fee * parts * ((100 - pct) / 100))


def flat_depts(depts: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for d in depts or []:
        out[d.get("deptId")] = d
        out.update(flat_depts(d.get("childDepts") or []))
    return out


def pick_reason(reasons: list[dict], wanted: str) -> dict:
    hits = [r for r in reasons if r.get("rid") == wanted] or [r for r in reasons if wanted.lower() in (r.get("name") or "").lower()]
    if len(hits) != 1:
        fail("no single matching reason" if hits else "no such reason", why=f"{wanted!r} matches {len(hits)}", hint="pass a reason id from classroom_list_reasons")
    return hits[0]


def reason_rows(reasons: list[dict]) -> list[dict[str, Any]]:
    return [{"id": r.get("rid"), "name": r.get("name"), "fee": r.get("feeRequired") == "Y", "discount_percent": r.get("discountPercent") or 0,
             "needs_course": r.get("chooseCourse") == "Y", "note": (r.get("note") or "").strip() or None} for r in reasons]


def booking_body(me: dict, room: dict, level: dict, dept: dict, reason: dict, day: str, start: str, end: str, notes: str, total: int, pct: int) -> dict:
    """The JSON the site's classroom flow posts for one room on one day."""
    d = day.replace("-", "/")
    return {"hostId": me.get("uuid"), "hostName": me.get("name"), "bookingMode": "single", "bookingNotes": notes, "bookingReason": reason.get("name"),
            "feeRequired": reason.get("feeRequired"), "discountPercent": pct, "bookingTotalFees": total,
            "resourceLevel": level.get("name") or "", "resourceLevelFees": level.get("fees") or 0,
            "deptId": room.get("deptId") or "", "deptName": dept.get("name") or "", "deptEngName": dept.get("engName") or "",
            "acYear": "", "semester": "", "cosId": "", "cosName": "", "lectureId": "", "lectureName": "",
            "mainResourceId": room.get("rid"), "bookingStartDate": f"{d} {start}:00", "bookingEndDate": f"{d} {end}:00"}


def all_reasons(s: Space) -> list[dict]:
    return (s.call("/rest/council/common/bookingReason/pager", {"pagerString": json.dumps({"pageSize": -1}), "queryString": json.dumps({"inUse": "Y"})}) or {}).get("resultList") or []


@app.command("reasons", help="List booking reasons (借用事由) with their fee and discount.")
def reasons() -> None:
    data = reason_rows(all_reasons(Space()))
    emit(data, {"count": len(data)}, human=lambda d, _m: [console.print(f"{x['id']}  {x['name']}") for x in d])


@app.command("book", help="Book one classroom for a block of periods on one day. Previews unless --confirm.")
def book(
    day: str = typer.Option(..., "--date", help="YYYY-MM-DD."),
    periods: str = typer.Option(..., "--periods", help="Consecutive period codes, e.g. 34 or 5678."),
    room: str = typer.Option(..., "--room", help="Room code or name from classroom_find_free, e.g. EC114."),
    reason: str = typer.Option(..., "--reason", help="Reason id (or a unique part of its name) from `reasons`."),
    notes: str = typer.Option("", "--notes", help="What the room is for (用途說明). Required to send."),
    campus: str = typer.Option("光復", "--campus", help="Part of a room group name."),
    phone: Optional[str] = typer.Option(None, "--phone", help="Contact mobile; saved to the booking profile if it has none."),
    confirm: bool = typer.Option(False, "--confirm", help="Send the booking."),
) -> None:
    start, end = period_span(periods)
    check_slot(day, start, end)
    s = Space()
    cates = [c for c in s.pager("/rest/council/common/resourceCates/pager", query={"status": "Y"}) if campus in (c.get("name") or "")]
    if not cates:
        fail("no such campus", why=f"no room group matches {campus!r}", hint="see classroom_list_campuses")
    cate = cates[0]
    d = day.replace("-", "/")
    free_rooms = s.call("/rest/council/user/resourceAndBookings/available", {"bookingStartDate": f"{d} {start}:00", "bookingEndDate": f"{d} {end}:00", "cateId": cate["cateId"]}) or []
    hits = [r for r in free_rooms if room.lower() in ((r.get("code") or "").lower(), (r.get("name") or "").lower())]
    if not hits:
        fail("the room is not free then", why=f"{room!r} is not among the free rooms of {cate.get('name')} for that slot", hint="pick a room from classroom_find_free")
    detail = s.call(f"/rest/council/common/conferenceRooms/{hits[0]['rid']}") or {}
    full = {**hits[0], **{k: v for k, v in detail.items() if v not in (None, "")}}
    levels = {x.get("lid"): x for x in (s.call("/rest/council/common/resourceLevel/pager", {"pagerString": json.dumps({"pageSize": -1})}) or {}).get("resultList") or []}
    level = levels.get(full.get("roomLevel")) or {}
    dept = flat_depts(s.call("/rest/member/user/depts") or []).get(full.get("deptId")) or {}
    r = pick_reason(all_reasons(s), reason)
    pct, total = fee_total(level.get("fees") or 0, fee_parts(periods), r)
    profile = s.call("/rest/member/user/accounts/myProfile") or {}
    me = profile.get("memberAccount") or {}
    has_phone = bool(me.get("contactMobileTel") or phone)
    blocked = [m for m, bad in (("notes are empty", not notes.strip()), ("the reason needs a course; book it on the website", r.get("chooseCourse") == "Y"),
                                ("the booking profile has no mobile phone; pass phone", not has_phone),
                                ("phone must be digits", bool(phone) and not re.fullmatch(r"\d{8,12}", phone or ""))) if bad]
    body = booking_body(me, full, level, dept, r, day, start, end, notes.strip(), total, pct)
    data: dict[str, Any] = {
        "sent": False, "room": full.get("name") or full.get("code"), "building": (hits[0].get("resourceLocation") or {}).get("name"), "campus": cate.get("name"),
        "date": day, "from": start, "to": end, "reason": r.get("name"), "level": level.get("name"), "fee": total, "discount_percent": pct,
        "review": ((cate.get("councilPolicy") or {}).get("resourceBookingPolicy") or {}).get("policyContents", {}).get("reviewBookingFlag") == "Y",
        "profile_phone_update": bool(phone and not me.get("contactMobileTel")), "blocked": blocked,
    }
    if not confirm or blocked:
        data["next"] = ("fix: " + "; ".join(blocked)) if blocked else (
            "call again with confirm=true to book it" + ("; the room's office reviews it before it is final" if data["review"] else "")
            + (f"; the fee is NT${total}" if total else "") + "; cancel with classroom_cancel_booking")
        emit(data, {"confirm": False})
        return
    if data["profile_phone_update"]:
        s.call("/rest/member/user/accounts/myProfile", body={**me, "contactMobileTel": phone}, method="PUT")
    created = s.call("/rest/council/user/bookings", body=body) or {}
    emit({**data, "sent": True, "blocked": [], "booking_id": created.get("bid"), "status": created.get("status")}, {"confirm": True})


@app.command("cancel", help="Cancel one of my classroom bookings. Previews unless --confirm.")
def cancel(
    booking_id: str = typer.Option(..., "--id", help="Booking id from `bookings`."),
    reason: str = typer.Option("", "--reason", help="Why it is cancelled. Required to send."),
    confirm: bool = typer.Option(False, "--confirm", help="Cancel it."),
) -> None:
    s = Space()
    b = s.call(f"/rest/council/user/bookings/{booking_id}") or {}
    if not b or (b.get("bid") or b.get("id")) != booking_id:
        fail("no such booking", why=f"id {booking_id!r} is not one of my bookings", hint="take the id from classroom_list_bookings")
    blocked = ["reason is empty"] if not reason.strip() else []
    data: dict[str, Any] = {"cancelled": False, "booking_id": booking_id, "room": b.get("mainResourceName"), "from": b.get("bookingStartDate"),
                            "to": b.get("bookingEndDate"), "status": b.get("status") or b.get("bookingStatus"), "blocked": blocked}
    if not confirm or blocked:
        data["next"] = ("fix: " + "; ".join(blocked)) if blocked else "call again with confirm=true to cancel the booking"
        emit(data, {"confirm": False})
        return
    s.call(f"/rest/council/user/bookings/{booking_id}/status/cancel", body={"cancelReason": reason.strip()}, method="PUT")
    emit({**data, "cancelled": True, "blocked": []}, {"confirm": True})


if __name__ == "__main__":
    app()
