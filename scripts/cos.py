#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU course selection atoms (cos.nycu.edu.tw): status, my courses, wishes, withdrawals.

The portal relay page stores a JWT in sessionStorage; the scripts send it as a
Bearer token to the same JSON API the Vue app uses. POST bodies are
form-encoded, as in the app.

Read-only. The API also has add, drop, wish and withdrawal endpoints; this
script never calls them.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import json
import re
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU course selection atoms (read-only).")
console = Console()

SYS_DIRECT = "cosnew"
BASE = "https://cos.nycu.edu.tw"


def _int(value) -> Optional[int]:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _float(value) -> Optional[float]:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _semester(code: Optional[str]) -> tuple[str, str]:
    if not code or not re.fullmatch(r"\d{3}[12X]", code):
        fail("invalid semester", why=f"got {code!r}", hint="use a code like 1151 or 1152")
    return code[:3], code[3:]


def iso_time(value: Optional[str]) -> Optional[str]:
    """'2026/10/16 下午 03:09:15' -> '2026-10-16T15:09:15+08:00' (Taipei time)."""
    m = re.fullmatch(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})\s*(上午|下午)?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?", (value or "").strip())
    if not m:
        return value or None
    y, mo, d, half, h, mi, sec = m.groups()
    hour = int(h) % 12 + (12 if half == "下午" else 0) if half else int(h)
    return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}T{hour:02d}:{mi}:{sec or '00'}+08:00"


def parse_courses(rows: Any) -> list[dict[str, Any]]:
    """Rows of /registration/semester-list: my selected courses with seat counts."""
    if not isinstance(rows, list):
        return []
    out = []
    for r in rows:
        out.append({
            "semester": f"{r.get('acy', '')}{r.get('sem', '')}" or None,
            "course_id": r.get("cos_id") or None,
            "name": r.get("cos_cname") or None,
            "name_en": r.get("cos_ename") or None,
            "credits": _float(r.get("cos_credit")),
            "hours": _float(r.get("cos_hours")),
            "teachers": [t.strip() for t in re.split(r"[,、;；]", r.get("lecturers") or "") if t.strip()],
            "time": r.get("cos_time") or None,
            "limit": _int(r.get("num_limit")),
            "registered": _int(r.get("registered_num")),
            "reserved": _int(r.get("reserved_num")),
            "type": r.get("cos_type_code") or None,
            "locked": (r.get("Lock") or "").upper() in ("1", "Y", "TRUE"),
            "note": r.get("備註") or r.get("brief") or None,
            "url": r.get("URL") or None,
        })
    return out


def parse_wishes(data: Any) -> list[dict[str, Any]]:
    """Groups of /registration/category-wish: wish lists per category (PE, college common courses...)."""
    if not isinstance(data, dict):
        return []
    out = []
    for group in data.values():
        if not isinstance(group, dict):
            continue
        wish = group.get("wish") or {}
        out.append({
            "group_id": group.get("GroupUID"),
            "category": group.get("wType_cname"),
            "category_en": group.get("wType_ename"),
            "group": group.get("GroupName"),
            "group_en": group.get("GroupName_E"),
            "wish_limit": _int(group.get("wish_limit")),
            "course_limit": _int(group.get("cos_limit")),
            "wishes": {k: v for k, v in wish.items() if str(v) not in ("", "0")},
        })
    return out


def parse_withdrawals(data: Any) -> list[dict[str, Any]]:
    """Rows of /withdrawal/list: withdrawal applications and their sign-off state."""
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return []
    return [{
        "semester": f"{r.get('acy', '')}{r.get('sem', '')}" or None,
        "course_id": r.get("cos_id") or None,
        "name": r.get("cos_cname") or None,
        "credits": _float(r.get("cos_credit")),
        "teacher": r.get("lecturer") or None,
        "status": r.get("registration_status") or None,
        "flow": r.get("flowflag") or None,
        "applied": iso_time(r.get("application_date")),
        "reason": r.get("reason") or None,
    } for r in rows]


class Client:
    def __init__(self) -> None:
        try:
            self.opener, page, _url = relay(SYS_DIRECT)
        except PortalError as e:
            fail(e.message, why=e.why, hint=e.hint)
        m = re.search(r'setItem\(\s*["\']token["\']\s*,\s*["\']([^"\']+)', page)
        if not m:
            fail("course selection login failed", why="the relay page carried no token", hint="try again; if it repeats, the site changed its login")
        self.token = m.group(1)

    def call(self, path: str, form: Optional[dict] = None) -> Any:
        headers = {"Authorization": "Bearer " + self.token, "Accept": "application/json", "User-Agent": "Mozilla/5.0"}
        data = None
        if form is not None:
            data = urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            with self.opener.open(Request(BASE + path, data=data, headers=headers), timeout=60) as r:
                body = r.read().decode("utf-8", errors="replace")
        except (HTTPError, URLError) as e:
            fail("course selection request failed", why=f"{path}: HTTP {e.code}" if isinstance(e, HTTPError) else f"{path}: network failure", hint="try again later")
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            fail("course selection returned no data", why=f"{path}: not JSON", hint="the site may be closed or changed")

    def default_semester(self) -> str:
        info = self.call("/parameter/user-info")
        sems = info.get("regist_acysem") if isinstance(info, dict) else None
        if sems:
            return str(sems[0].get("acysem"))
        return str(info.get("lastacysem")) if isinstance(info, dict) and info.get("lastacysem") else fail("no semester found", hint="pass --semester")


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command(help="Show whether course selection is open, the add/drop and withdrawal windows, and the semesters you can view.")
def status() -> None:
    c = Client()
    info = c.call("/parameter/user-info")
    sys_status = c.call("/parameter/system-status")
    check = c.call("/registration/check")
    sems = [str(s.get("acysem")) for s in (info.get("regist_acysem") or [])] if isinstance(info, dict) else []
    data: dict[str, Any] = {
        "system": (sys_status[0].get("cmsg") if isinstance(sys_status, list) and sys_status else None),
        "selection_open": isinstance(check, dict) and check.get("status") == "success",
        "selection_message": check.get("cmsg") if isinstance(check, dict) else None,
        "semesters": sems,
        "withdrawal": None,
    }
    if sems:
        acy, sem = sems[0][:3], sems[0][3:]
        w = c.call("/withdrawal/setting", {"acy": acy, "sem": sem})
        if isinstance(w, dict) and w.get("status") == "success":
            data["withdrawal"] = {"start": w.get("start"), "end": w.get("end"), "open": bool(w.get("isWithinPeriod")), "limit": _int((w.get("setting") or {}).get("withdrawalLimit"))}
    emit(data, human=lambda d, _m: console.print_json(data=d))


@app.command(help="List my selected courses for a semester, with seat limit and registered count.")
def courses(semester: Optional[str] = typer.Option(None, "--semester", help="Semester code like 1151. Default: the latest one the site offers.")) -> None:
    c = Client()
    acy, sem = _semester(semester or c.default_semester())
    data = parse_courses(c.call("/registration/semester-list", {"acy": acy, "sem": sem}))
    emit(data, {"count": len(data), "semester": acy + sem}, human=lambda d, _m: [console.print(f"{x['course_id']} {x['name']}  {x['registered']}/{x['limit']}  {x['time']}") for x in d])


@app.command(help="List my wish lists per course category (PE, college common courses) for the current selection round.")
def wishes(all_groups: bool = typer.Option(False, "--all", help="Include categories with no wishes.")) -> None:
    groups = parse_wishes(Client().call("/registration/category-wish"))
    data = groups if all_groups else [g for g in groups if g["wishes"]]
    emit(data, {"count": len(data), "total": len(groups)}, human=lambda d, _m: [console.print(f"{g['category']} / {g['group']}: {g['wishes'] or '-'}") for g in d])


@app.command(help="List my course withdrawal applications for a semester and their sign-off state.")
def withdrawals(semester: Optional[str] = typer.Option(None, "--semester", help="Semester code like 1151. Default: the latest one the site offers.")) -> None:
    c = Client()
    acy, sem = _semester(semester or c.default_semester())
    data = parse_withdrawals(c.call("/withdrawal/list", {"acy": acy, "sem": sem}))
    emit(data, {"count": len(data), "semester": acy + sem}, human=lambda d, _m: [console.print(f"{x['course_id']} {x['name']}  {x['status']}") for x in d])


if __name__ == "__main__":
    app()
