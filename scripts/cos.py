#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU course selection atoms (cos.nycu.edu.tw): status, courses, wishes, withdrawals and their writes.

The portal relay page stores a JWT in sessionStorage; the scripts send it as a
Bearer token to the same JSON API the Vue app uses. POST bodies are
form-encoded, as in the app.

Every write (plan, unplan, add, drop, withdraw, cancel-withdrawal) previews
by default and only calls the write endpoint with --confirm. The previews
use read endpoints only: /preregistration/list, /preregistration/course-list,
/registration/check, /registration/semester-list and /withdrawal/*.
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

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU course selection atoms.")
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


MENU_KEYS = ("type", "dep_category", "college_no", "dep_uid", "group", "grade", "class")


def course_brief(r: dict) -> dict[str, Any]:
    """The fields a student checks before adding a course, from a course-list row."""
    return {
        "semester": f"{r.get('acy', '')}{r.get('sem', '')}" or None,
        "course_id": r.get("cos_id") or None,
        "name": r.get("cos_cname") or None,
        "name_en": r.get("cos_ename") or None,
        "credits": _float(r.get("cos_credit")),
        "teachers": r.get("lecturers") or None,
        "time": r.get("cos_time") or None,
        "department": r.get("master_dep_cname") or None,
        "limit": _int(r.get("num_limit")),
        "registered": _int(r.get("registered_num")),
        "wish_type": r.get("wType_cname") or None,
        "category": r.get("category_cname") or None,
        "group": r.get("GroupName") or None,
        "time_conflicts": _int(r.get("conflict_num")),
        "note": r.get("memo") or r.get("brief") or None,
    }


def menu_paths(tree: Any) -> list[tuple[list[str], list[str]]]:
    """Every leaf of /parameter/department as (values, labels), top first."""
    out: list[tuple[list[str], list[str]]] = []

    def walk(node: dict, values: list[str], labels: list[str]) -> None:
        values, labels = values + [str(node.get("value"))], labels + [str(node.get("label") or "")]
        kids = node.get("children") or []
        if not kids:
            out.append((values, labels))
        for k in kids:
            walk(k, values, labels)

    for top in tree if isinstance(tree, list) else []:
        walk(top, [], [])
    return out


def menu_for(values: list[str]) -> dict[str, str]:
    """Cascader values in the order the site keeps them, padded with blanks."""
    return {k: (values[i] if i < len(values) else "") for i, k in enumerate(MENU_KEYS)}


def preview_or_send(confirm: bool, data: dict, what: str) -> bool:
    """Emit the preview and return False, or return True to go on and send."""
    if confirm and not data.get("blocked"):
        return True
    data.setdefault("next", f"call again with confirm=true to {what}" if not data.get("blocked") else "fix: " + "; ".join(data["blocked"]))
    emit(data, {"confirm": False})
    return False


def site_result(answer: Any) -> tuple[bool, Optional[str]]:
    """(ok, message) from a write answer: a dict or a one-item list with status and cmsg."""
    item = answer[0] if isinstance(answer, list) and answer else answer
    if not isinstance(item, dict):
        return False, str(answer)[:200]
    return item.get("status") == "success", item.get("cmsg") or item.get("msg") or item.get("emsg")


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


def _find(c: "Client", course_id: str, department: Optional[str]) -> tuple[Optional[dict], Optional[dict], str]:
    """(course row, menu, where) for a course: the plan list first, then the student's own menu, then a department name."""
    planned = c.call("/preregistration/list")
    for r in planned if isinstance(planned, list) else []:
        if str(r.get("cos_id")) == course_id:
            raw = r.get("menu_data") or "{}"
            menu = json.loads(raw.replace("&quot;", '"')) if isinstance(raw, str) else raw
            return r, menu, "planned"
    menus: list[dict] = []
    if department:
        for values, labels in menu_paths(c.call("/parameter/department", {"lang": "tw"})):
            if any(department in label for label in labels[1:]):
                menus.append(menu_for(values))
    else:
        info = c.call("/parameter/user-info")
        menus.append({k: str(info.get(k) or "") for k in MENU_KEYS})
    for menu in menus[:40]:
        rows = c.call("/preregistration/course-list", {**menu, "codition": ""})
        for r in rows if isinstance(rows, list) else []:
            if str(r.get("cos_id")) == course_id:
                return r, menu, "search"
    return None, None, "missing"


def _course_id(course_id: str) -> str:
    if not re.fullmatch(r"\d{3,6}", course_id or ""):
        fail("invalid course id", why=f"got {course_id!r}", hint="use the 6-digit 當期課號 shown in cos_list_courses or the timetable")
    return course_id


@app.command("planned", help="List the courses in my plan (預排課程), the list the site adds courses from.")
def planned() -> None:
    rows = Client().call("/preregistration/list")
    data = [course_brief(r) for r in rows] if isinstance(rows, list) else []
    emit(data, {"count": len(data)}, human=lambda d, _m: [console.print(f"{x['course_id']} {x['name']}  {x['time']}") for x in d])


@app.command("plan", help="Put a course into my plan (預排). A draft: nobody is notified. Without --confirm it only previews.")
def plan(
    course_id: str = typer.Argument(..., help="Course id (當期課號)."),
    department: Optional[str] = typer.Option(None, "--department", help="Department or menu name to search when the course is not offered to your own class, e.g. 資訊工程學系."),
    confirm: bool = typer.Option(False, "--confirm", help="Add it to the plan."),
) -> None:
    c = Client()
    row, menu, where = _find(c, _course_id(course_id), department)
    if where == "planned":
        emit({"planned": True, "course": course_brief(row), "next": "already in the plan"}, {"confirm": confirm})
        return
    data: dict[str, Any] = {"planned": False, "course": course_brief(row) if row else None, "blocked": []}
    if not row:
        data["blocked"].append("course not found in your class menu; pass department")
    if not preview_or_send(confirm, data, "add it to the plan"):
        return
    answer = c.call("/preregistration/add", {
        "cos_id": course_id, "menu_data": json.dumps(menu, ensure_ascii=False), "wType": row.get("wType") or "",
        "GroupName": row.get("GroupName") or "", "GroupName_E": row.get("GroupName_E") or "", "category_type": row.get("category_type") or "",
        "category_cname": row.get("category_cname") or "", "category_ename": row.get("category_ename") or "",
    })
    ok, message = site_result(answer)
    if not ok:
        fail("the site refused to plan the course", why=message, hint="read the message; the course may be closed to your class")
    emit({"planned": True, "course": data["course"], "site_message": message}, {"confirm": True})


@app.command("unplan", help="Remove a course from my plan (預排). Without --confirm it only previews.")
def unplan(course_id: str = typer.Argument(..., help="Course id."), confirm: bool = typer.Option(False, "--confirm", help="Remove it.")) -> None:
    c = Client()
    rows = c.call("/preregistration/list")
    row = next((r for r in rows if str(r.get("cos_id")) == _course_id(course_id)), None) if isinstance(rows, list) else None
    data: dict[str, Any] = {"unplanned": False, "course": course_brief(row) if row else None, "blocked": [] if row else ["course is not in the plan"]}
    if not preview_or_send(confirm, data, "remove it from the plan"):
        return
    ok, message = site_result(c.call("/preregistration/delete", {"cos_id": course_id}))
    if not ok:
        fail("the site refused to remove the course from the plan", why=message)
    emit({"unplanned": True, "course": data["course"], "site_message": message}, {"confirm": True})


def _open(c: "Client") -> tuple[bool, Optional[str]]:
    check = c.call("/registration/check")
    return isinstance(check, dict) and check.get("status") == "success", check.get("cmsg") if isinstance(check, dict) else None


@app.command("add", help="Register a course (加選 or 登記). Plans it first when needed. Without --confirm it only previews.")
def add(
    course_id: str = typer.Argument(..., help="Course id (當期課號)."),
    wish: Optional[int] = typer.Option(None, "--wish", help="Wish rank, for courses assigned by wishes (PE, general education)."),
    department: Optional[str] = typer.Option(None, "--department", help="Department or menu name to search when the course is not offered to your own class."),
    confirm: bool = typer.Option(False, "--confirm", help="Register it."),
) -> None:
    c = Client()
    is_open, message = _open(c)
    row, menu, where = _find(c, _course_id(course_id), department)
    data: dict[str, Any] = {"registered": False, "selection_open": is_open, "selection_message": message, "course": course_brief(row) if row else None,
                            "in_plan": where == "planned", "blocked": []}
    if not is_open:
        data["blocked"].append(f"course selection is closed ({message})")
    if not row:
        data["blocked"].append("course not found in the plan or your class menu; pass department")
    elif row.get("wType") not in (None, "", "X") and wish is None:
        data["blocked"].append("this course is assigned by wishes: pass wish (1 is first)")
    if where == "search":
        data["steps"] = ["add to plan", "register"]
    if not preview_or_send(confirm, data, "register it (and plan it first)"):
        return
    if where == "search":
        ok, msg = site_result(c.call("/preregistration/add", {
            "cos_id": course_id, "menu_data": json.dumps(menu, ensure_ascii=False), "wType": row.get("wType") or "",
            "GroupName": row.get("GroupName") or "", "GroupName_E": row.get("GroupName_E") or "", "category_type": row.get("category_type") or "",
            "category_cname": row.get("category_cname") or "", "category_ename": row.get("category_ename") or "",
        }))
        if not ok:
            fail("the site refused to plan the course", why=msg)
    dialog = c.call("/registration/course-list", {"cos_id": course_id, **{k: (menu or {}).get(k, "") for k in MENU_KEYS}, "category_type": row.get("category_type") or ""})
    detail = dialog.get(course_id) if isinstance(dialog, dict) else None
    if not isinstance(detail, dict) or detail.get("status") != "success":
        fail("the site refused the course", why=(detail or {}).get("cmsg") if isinstance(detail, dict) else str(dialog)[:200], hint="the message says why, e.g. a time conflict or a full course")
    ok, msg = site_result(c.call("/registration/add", {
        "cos_id": course_id, "cos_type_code": detail.get("cos_type_code") or "", "wType": detail.get("wType") or "",
        "wish": "" if wish is None else str(wish), "category_type": detail.get("category_type") or "",
    }))
    if not ok:
        fail("the site refused to register the course", why=msg, hint="read the message; the course may be full or conflict with another")
    emit({"registered": True, "course": data["course"], "site_message": msg}, {"confirm": True})


@app.command("drop", help="Drop a registered course (退選). Without --confirm it only previews.")
def drop(course_id: str = typer.Argument(..., help="Course id."), confirm: bool = typer.Option(False, "--confirm", help="Drop it.")) -> None:
    c = Client()
    is_open, message = _open(c)
    acy, sem = _semester(c.default_semester())
    mine = parse_courses(c.call("/registration/semester-list", {"acy": acy, "sem": sem}))
    course = next((x for x in mine if x["course_id"] == _course_id(course_id)), None)
    data: dict[str, Any] = {"dropped": False, "selection_open": is_open, "selection_message": message, "course": course, "blocked": []}
    if not is_open:
        data["blocked"].append(f"course selection is closed ({message}); after the add/drop period use withdraw")
    if not course:
        data["blocked"].append(f"course {course_id} is not registered in {acy}{sem}")
    if not preview_or_send(confirm, data, "drop it"):
        return
    ok, msg = site_result(c.call("/registration/delete", {"cos_id": course_id}))
    if not ok:
        fail("the site refused to drop the course", why=msg)
    emit({"dropped": True, "course": course, "site_message": msg}, {"confirm": True})


def _withdraw_state(c: "Client", semester: Optional[str]) -> tuple[str, str, Any, list, list]:
    acy, sem = _semester(semester or c.default_semester())
    setting = c.call("/withdrawal/setting", {"acy": acy, "sem": sem})
    courses = c.call("/withdrawal/courses", {"acy": acy, "sem": sem})
    applied = parse_withdrawals(c.call("/withdrawal/list", {"acy": acy, "sem": sem}))
    return acy, sem, setting, (courses.get("data") if isinstance(courses, dict) else None) or [], applied


@app.command("withdraw", help="Apply to withdraw from a course (停修). Without --confirm it only previews.")
def withdraw(
    course_id: str = typer.Argument(..., help="Course id."),
    reason: str = typer.Option("", "--reason", help="Why; the teacher and department read it. Required to send."),
    semester: Optional[str] = typer.Option(None, "--semester", help="Semester code. Default: the latest one."),
    confirm: bool = typer.Option(False, "--confirm", help="Apply."),
) -> None:
    c = Client()
    acy, sem, setting, courses, applied = _withdraw_state(c, semester)
    row = next((r for r in courses if str(r.get("cos_id")) == _course_id(course_id)), None)
    window = setting if isinstance(setting, dict) else {}
    limit = _int((window.get("setting") or {}).get("withdrawalLimit"))
    data: dict[str, Any] = {
        "applied": False, "semester": acy + sem,
        "window": {"start": window.get("start"), "end": window.get("end"), "open": bool(window.get("isWithinPeriod")), "limit": limit, "used": len(applied)},
        "course": {"course_id": row.get("cos_id"), "name": row.get("cos_cname"), "credits": _float(row.get("cos_credit")), "teacher": row.get("lecturer")} if row else None,
        "blocked": [],
    }
    if not window.get("isWithinPeriod"):
        data["blocked"].append("the withdrawal period is not open")
    if not row:
        data["blocked"].append(f"course {course_id} cannot be withdrawn in {acy}{sem}")
    if any(a["course_id"] == course_id for a in applied):
        data["blocked"].append("already applied; see cos_list_withdrawals")
    if limit is not None and len(applied) >= limit:
        data["blocked"].append(f"the limit of {limit} withdrawals is used")
    if not reason.strip():
        data["blocked"].append("reason is required")
    if not preview_or_send(confirm, data, "apply for the withdrawal"):
        return
    ok, msg = site_result(c.call("/withdrawal/apply", {"cos_id": course_id, "reason": reason.strip(), "acy": acy, "sem": sem}))
    if not ok:
        fail("the site refused the withdrawal", why=msg)
    emit({"applied": True, "course": data["course"], "site_message": msg}, {"confirm": True})


@app.command("cancel-withdrawal", help="Cancel my withdrawal application for a course. Without --confirm it only previews.")
def cancel_withdrawal(
    course_id: str = typer.Argument(..., help="Course id."),
    semester: Optional[str] = typer.Option(None, "--semester", help="Semester code. Default: the latest one."),
    confirm: bool = typer.Option(False, "--confirm", help="Cancel it."),
) -> None:
    c = Client()
    acy, sem, setting, _courses, applied = _withdraw_state(c, semester)
    item = next((a for a in applied if a["course_id"] == _course_id(course_id)), None)
    data: dict[str, Any] = {"cancelled": False, "semester": acy + sem, "application": item, "blocked": [] if item else [f"no withdrawal application for {course_id} in {acy}{sem}"]}
    if not preview_or_send(confirm, data, "cancel the withdrawal"):
        return
    ok, msg = site_result(c.call("/withdrawal/cancel", {"cos_id": course_id, "reason": "", "acy": acy, "sem": sem}))
    if not ok:
        fail("the site refused to cancel the withdrawal", why=msg)
    emit({"cancelled": True, "application": item, "site_message": msg}, {"confirm": True})


def survey_questions(data: Any) -> list[dict[str, Any]]:
    """/questionnaire/data flattened: one item per question with its answer key, type and options."""
    kinds = {"1": "rating", "2": "choice", "3": "text", "4": "multiple"}
    out = []
    for cat_key, cat in (data or {}).items() if isinstance(data, dict) else []:
        if cat_key == "templateName" or not isinstance(cat, dict):
            continue
        for group_key, group in (cat.get("cdata") or {}).items():
            for q_key, q in (group.get("gdata") or {}).items():
                options = q.get("questOption") or []
                if isinstance(options, str):
                    try:
                        options = json.loads(options.replace("'", '"')) if options.strip() else []
                    except json.JSONDecodeError:
                        options = []
                qtype = str(q.get("questType") or "")
                out.append({
                    "key": f"{cat_key}_{group_key}_{q_key}",
                    "section": (cat.get("categoryName") or {}).get("tw"),
                    "question": q.get("questName"),
                    "question_en": q.get("questEnglish"),
                    "type": kinds.get(qtype, qtype),
                    "qtype": qtype,
                    "required": qtype != "3",
                    "options": [{"value": o.get("sn"), "label": o.get("qeustName") or o.get("questName"), "label_en": o.get("questEName")} for o in options]
                    if options else ([{"value": v, "label": l} for v, l in (("5", "非常滿意"), ("4", "滿意"), ("3", "普通"), ("2", "不滿意"), ("1", "非常不滿意"))] if qtype == "1" else []),
                })
    return out


def survey_answers(questions: list[dict], answers: dict[str, Any]) -> tuple[dict[str, dict], list[str]]:
    """The answers payload the site builds, and what is missing or invalid."""
    problems, payload = [], {}
    by_key = {q["key"]: q for q in questions}
    for key in answers:
        if key not in by_key:
            problems.append(f"unknown question {key}")
    for q in questions:
        value = answers.get(q["key"])
        if value in (None, ""):
            if q["required"]:
                problems.append(f"{q['key']} ({q['question']}) needs an answer")
            continue
        if q["qtype"] == "3":
            text_value = str(value).replace("&", "＆")
            if len(text_value) > 300:
                problems.append(f"{q['key']} is over 300 characters")
            payload[q["key"]] = {"value": text_value, "qtype": "3"}
            continue
        allowed = {str(o["value"]) for o in q["options"]}
        values = [str(v) for v in value] if isinstance(value, list) else [str(value)]
        if any(v not in allowed for v in values):
            problems.append(f"{q['key']} takes one of {sorted(allowed)}")
            continue
        payload[q["key"]] = {"value": ",".join(values) if q["qtype"] == "4" else (int(values[0]) if q["qtype"] == "2" else values[0]), "qtype": q["qtype"]}
    return payload, problems


@app.command("surveys", help="List the course feedback surveys (期末教學意見調查) I can fill, per course and teacher, and the survey window.")
def surveys() -> None:
    c = Client()
    window = c.call("/questionnaire/time")
    rows = c.call("/questionnaire/list")
    data = []
    for r in rows if isinstance(rows, list) else []:
        for t in r.get("teachers") or []:
            data.append({
                "semester": f"{r.get('acy', '')}{r.get('sem', '')}",
                "course_id": r.get("cos_id"),
                "course": r.get("cos_name"),
                "teacher": t.get("teacher_name"),
                "teacher_id": t.get("teacher_id"),
                "template": t.get("quest_template") or r.get("quest_template"),
                "open": r.get("isQuest") == "Y" and t.get("isQuest") == "Y" and r.get("isCourseWithdrawals") != "Y",
                "filled": t.get("isFilling") == "Y",
                "note": r.get("isQuestMsg") or None,
            })
    w = window[0] if isinstance(window, list) and window else {}
    emit(data, {"count": len(data), "to_fill": sum(1 for x in data if x["open"] and not x["filled"]), "window": {"start": w.get("sTime"), "end": w.get("eTime")}},
         human=lambda d, _m: [console.print(f"{x['course_id']} {x['course']} / {x['teacher']}  {'filled' if x['filled'] else 'to fill' if x['open'] else '-'}") for x in d])


@app.command("survey-form", help="Show the questions of a survey template (from `surveys`), with the answer key and options of each.")
def survey_form(template: str = typer.Argument(..., help="Template code from `surveys`, e.g. K.")) -> None:
    if not re.fullmatch(r"[A-Z]{1,2}", template):
        fail("invalid template", why=f"got {template!r}", hint="take the template from cos_list_surveys")
    data = survey_questions(Client().call("/questionnaire/data", {"questtemplate": template}))
    emit(data, {"count": len(data), "template": template}, human=lambda d, _m: [console.print(f"{q['key']}  {q['question']}  {q['type']}") for q in d])


@app.command("answer-survey", help="Fill one course feedback survey. Without --confirm it only previews the answers; the site has no draft, so a send is final.")
def answer_survey(
    course_id: str = typer.Argument(..., help="Course id from `surveys`."),
    teacher_id: str = typer.Option(..., "--teacher", help="teacher_id from `surveys`."),
    answers: str = typer.Option(..., "--answers", help='JSON object from question key to value, e.g. {"1_1_1": "5", "2_1_1": 1, "1_2_1": "text"}.'),
    confirm: bool = typer.Option(False, "--confirm", help="Send it. Final."),
) -> None:
    try:
        given = json.loads(answers)
        if not isinstance(given, dict):
            raise ValueError
    except ValueError:
        fail("answers must be a JSON object", hint='e.g. {"1_1_1": "5"}')
    c = Client()
    rows = c.call("/questionnaire/list")
    course = next((r for r in rows if str(r.get("cos_id")) == course_id), None) if isinstance(rows, list) else None
    teacher = next((t for t in (course or {}).get("teachers") or [] if str(t.get("teacher_id")) == teacher_id), None)
    if not course or not teacher:
        fail("no such survey", why=f"course {course_id}, teacher {teacher_id}", hint="take both from cos_list_surveys")
    template = teacher.get("quest_template") or course.get("quest_template")
    questions = survey_questions(c.call("/questionnaire/data", {"questtemplate": template}))
    payload, problems = survey_answers(questions, given)
    if teacher.get("isFilling") == "Y":
        problems.append("already filled")
    if course.get("isQuest") != "Y" or teacher.get("isQuest") != "Y" or course.get("isCourseWithdrawals") == "Y":
        problems.append("this survey is not open" + (f" ({course.get('isQuestMsg')})" if course.get("isQuestMsg") else ""))
    data: dict[str, Any] = {
        "sent": False, "course": course.get("cos_name"), "teacher": teacher.get("teacher_name"), "template": template,
        "answers": [{"key": q["key"], "question": q["question"], "answer": next((o["label"] for o in q["options"] if str(o["value"]) == str(payload[q["key"]]["value"])), payload[q["key"]]["value"])}
                    for q in questions if q["key"] in payload],
        "blocked": problems,
    }
    if not preview_or_send(confirm, data, "send it (final: the site has no draft)"):
        return
    answer = c.call("/questionnaire/answers", {
        "acy": course.get("acy"), "sem": course.get("sem"), "cos_id": course_id, "teacher": teacher_id, "quest_template": template,
        "teacher_num": teacher.get("teacher_num"), "answers": json.dumps(payload, ensure_ascii=False),
    })
    ok, msg = site_result(answer)
    if not ok:
        fail("the site refused the survey", why=msg)
    emit({**data, "sent": True, "blocked": [], "site_message": msg}, {"confirm": True})


if __name__ == "__main__":
    app()
