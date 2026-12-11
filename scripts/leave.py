#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU student leave system atoms (stuoffcourse.nycu.edu.tw): list, read, apply for and withdraw leave.

Reached through the portal SSO relay. The site only answers campus
addresses, so off campus it needs the NYCU VPN.

`apply` and `withdraw` preview by default. Only `--confirm` sends the form
(submit.php) or the withdrawal (cancel_form.php); the preview uses the
same get_flow.php call the apply page makes when you pick dates, which
creates nothing.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import datetime as _dt
import http.client
import json
import mimetypes
import re
import uuid
from typing import Any, Optional
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import rows, text  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU student leave system atoms.")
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


TYPES = {
    "personal": "A", "sick": "B", "official": "C", "funeral": "D", "maternity": "E",
    "wedding": "F", "menstrual": "I", "official_abroad": "L", "mental_health": "M",
}
MENTAL_REASONS = ["生涯議題", "學業壓力", "情緒議題", "家庭議題", "感情議題", "性別議題", "生命意義", "身心症狀", "自我照顧", "人際議題", "其他"]
UA = {"User-Agent": "Mozilla/5.0"}


def _get(opener, path: str) -> str:
    with opener.open(Request(BASE + path, headers=UA), timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


def _session():
    try:
        opener, _page, _url = relay(SYS_DIRECT)
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    return opener


def _offline() -> None:
    fail("the leave system did not answer", why="it only answers campus addresses", hint="connect to the NYCU VPN, then try again")


def _unknown_outcome(e: Exception) -> None:
    fail("the leave form may or may not have been sent", why=f"the connection failed after the submit started ({type(e).__name__})", hint="run leave_list_forms and check for a new pending form before submitting again; a retry can notify the teachers twice")


def parse_form(page: str, form_id: str) -> dict[str, Any]:
    """One show_form.php page: the form fields and each sign-off step. Name, student id and phone are dropped."""
    cells: dict[str, str] = {}
    for r in rows(page):
        for i in range(0, len(r) - 1):
            if r[i] in ("請假類別", "事由", "請假日期", "證明或參考文件", "系所班級") and r[i] not in cells:
                cells[r[i]] = r[i + 1]
    dates = re.findall(r"\d{4}/\d{2}/\d{2}", cells.get("請假日期", ""))
    days = re.search(r"共計\s*(\d+(?:\.\d+)?)\s*日", cells.get("請假日期", ""))
    files = [text(a) for a in re.findall(r'(?is)<a[^>]*href="[^"]*/upload/[^"]*"[^>]*>(.*?)</a>', page)]
    steps = []
    table = rows(page)
    head = next((i for i, r in enumerate(table) if r[:2] == ["老師", "課程名稱"]), None)
    if head is not None:
        for r in table[head + 1:]:
            if len(r) < 4:
                continue
            steps.append({"signer": r[0] or None, "course": r[1] or None, "course_id_time": r[2] or None, "result": r[3] or None, "note": (r[4] if len(r) > 4 else "") or None})
    return {
        "form_id": form_id,
        "type": cells.get("請假類別") or None,
        "reason": cells.get("事由") or None,
        "from": dates[0].replace("/", "-") if dates else None,
        "to": dates[-1].replace("/", "-") if dates else None,
        "days": float(days.group(1)) if days else None,
        "files": files,
        "sign_off": steps,
        "url": f"{BASE}show_form.php?s={form_id}",
    }


def parse_flow(data: dict) -> dict[str, Any]:
    """get_flow.php JSON: days counted, the sign-off chain and the courses whose teachers can be picked."""
    courses = []
    for group, multi in ((data.get("oneTeaCourse"), False), (data.get("mulTeaCourse"), True)):
        for key, c in (group or {}).items():
            has_info = str(c.get("hasTeaInfo") or "").lower() not in ("", "false", "0")
            signs = str(c.get("SignFlag") or "").lower() != "false"
            courses.append({
                "key": key,
                "course_no": c.get("no"),
                "course": c.get("courseName"),
                "teacher": c.get("teaName"),
                "main_teacher": str(c.get("mainTea")) == "1",
                "shared_course": multi,
                "selectable": has_info and signs,
                "why_not": None if has_info and signs else ("no teacher data: apply on paper" if not has_info else "this teacher does not sign leave forms"),
                "value": f"{c.get('no')}_{c.get('teaId')}_{c.get('courseName')}",
            })
    days = data.get("totalDay")
    chain = ["chosen course teachers", f"department head ({data.get('depBoss') or 'none on file'})"]
    if isinstance(days, (int, float)) and days > 7:
        chain.append(f"dean of students ({data.get('stuBoss') or 'unknown'})")
    return {"days": days, "approvers": chain, "department_head": data.get("depBoss") or None, "can_submit": bool(data.get("depBoss")), "courses": courses}


def _date(value: str, label: str) -> _dt.date:
    try:
        return _dt.date.fromisoformat(value)
    except ValueError:
        fail(f"invalid {label}", why=f"got {value!r}", hint="use YYYY-MM-DD")


def check_dates(start: _dt.date, end: _dt.date, today: Optional[_dt.date] = None) -> None:
    today = today or _dt.date.today()
    if start > end:
        fail("the leave starts after it ends", why=f"{start} > {end}", hint="swap the dates")
    if start < today - _dt.timedelta(days=7):
        fail("the leave starts more than 7 days ago", why=f"{start} is before {today - _dt.timedelta(days=7)}", hint="the system only takes leave from the last 7 days on; ask the 生輔組 for older leave")


def multipart(fields: list[tuple[str, str]], files: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    """A multipart/form-data body like the browser sends for offForm."""
    boundary = "----nycu" + uuid.uuid4().hex
    out = bytearray()
    for name, value in fields:
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'.encode() + value.encode("utf-8") + b"\r\n"
    for name, filename, body in files:
        kind = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\nContent-Type: {kind}\r\n\r\n'.encode() + body + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


def build_submission(start: _dt.date, end: _dt.date, code: str, reason: str, phone: str, picked: list[str],
                     mental: Optional[dict] = None) -> list[tuple[str, str]]:
    fields = [("phone", phone), ("fromDate", start.strftime("%Y/%m/%d")), ("toDate", end.strftime("%Y/%m/%d")), ("type", code), ("reason", reason)]
    if code == "M":
        mental = mental or {}
        fields.append(("istesttime", "true" if mental.get("exam") else "false"))
        fields.append(("concern", str(mental.get("concern") or 1)))
        fields += [("mental_reason[]", r) for r in mental.get("reasons") or []]
    fields += [("checked[]", v) for v in picked]
    fields.append(("apply", "確定"))
    return fields


def load_files(paths: list[str]) -> list[tuple[str, str, bytes]]:
    out = []
    for p in paths:
        f = _Path(p).expanduser()
        if not f.is_file():
            fail("attachment not found", why=str(f), hint="pass an absolute path to a PDF or JPEG")
        if f.suffix.lower() not in (".pdf", ".jpg", ".jpeg"):
            fail("attachment must be a PDF or JPEG", why=f.name, hint="the leave system only takes pdf and jpg")
        if f.stat().st_size > 2 * 1024 * 1024:
            fail("attachment is over 2 MB", why=f"{f.name}: {f.stat().st_size:,} bytes", hint="compress it first")
        out.append(("upload[]", f.name, f.read_bytes()))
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


@app.command("get", help="Read one leave form: dates, reason, attachments and each sign-off step.")
def get_form(form_id: str = typer.Argument(..., help="Form id from `list`.")) -> None:
    if not re.fullmatch(r"\d{6,}", form_id):
        fail("invalid form id", why=f"got {form_id!r}", hint="take the form_id from leave_list_forms")
    opener = _session()
    try:
        page = _get(opener, f"show_form.php?s={form_id}")
    except URLError:
        _offline()
    if "請假單細節" not in page and "學生請假單" not in page:
        fail("no such leave form", why=f"form {form_id} did not open", hint="take the form_id from leave_list_forms")
    data = parse_form(page, form_id)
    for name, t in LISTS.items():
        try:
            if any(f["form_id"] == form_id for f in parse_forms(_get(opener, f"form_list.php?t={t}"), name)):
                data["status"] = name
                break
        except URLError:
            _offline()
    emit(data, human=lambda d, _m: console.print(json.dumps(d, ensure_ascii=False, indent=2)))


def flow(opener, start: _dt.date, end: _dt.date, code: str) -> dict:
    _get(opener, "apply_form.php")
    body = urlencode({"fromDate": start.strftime("%Y/%m/%d"), "toDate": end.strftime("%Y/%m/%d"), "offType": code}).encode()
    req = Request(BASE + "get_flow.php", data=body, headers={**UA, "Content-Type": "application/x-www-form-urlencoded", "X-Requested-With": "XMLHttpRequest"})
    with opener.open(req, timeout=60) as r:
        raw = r.read().decode("utf-8", errors="replace")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        fail("the leave system did not compute the sign-off flow", why=text(raw)[:200], hint="check the dates: they must fall in this term")


@app.command("apply", help="Apply for leave. Without --confirm it only previews: days, approvers and the courses to pick.")
def apply(
    start: str = typer.Option(..., "--from", help="First day, YYYY-MM-DD."),
    end: str = typer.Option(..., "--to", help="Last day, YYYY-MM-DD."),
    kind: str = typer.Option(..., "--type", help="One of: " + ", ".join(TYPES)),
    reason: str = typer.Option("", "--reason", help="The reason teachers read. Required to submit."),
    phone: str = typer.Option("", "--phone", help="Contact phone, digits only. Required to submit."),
    course: list[str] = typer.Option([], "--course", help="Course key or course number from the preview, repeatable."),
    attach: list[str] = typer.Option([], "--attach", help="PDF or JPEG under 2 MB, repeatable."),
    exam: bool = typer.Option(False, "--exam", help="Mental health leave only: the leave falls in an exam period."),
    concern: int = typer.Option(1, "--concern", help="Mental health leave only: 1, 2 or 3 as on the form."),
    mental_reason: list[str] = typer.Option([], "--mental-reason", help="Mental health leave only: " + ", ".join(MENTAL_REASONS)),
    confirm: bool = typer.Option(False, "--confirm", help="Send the form. Without it nothing is sent."),
) -> None:
    if kind not in TYPES:
        fail("invalid leave type", why=f"got {kind!r}", hint="use one of " + ", ".join(TYPES))
    code = TYPES[kind]
    d1, d2 = _date(start, "start date"), _date(end, "end date")
    check_dates(d1, d2)
    bad = [r for r in mental_reason if r not in MENTAL_REASONS]
    if bad:
        fail("invalid mental health reason", why=", ".join(bad), hint="use " + ", ".join(MENTAL_REASONS))
    files = load_files(attach)
    opener = _session()
    try:
        preview = parse_flow(flow(opener, d1, d2, code))
    except URLError:
        _offline()
    picked, unknown = [], []
    for want in course:
        match = next((c for c in preview["courses"] if want in (c["key"], c["course_no"])), None)
        if not match:
            unknown.append(want)
        elif not match["selectable"]:
            fail("this course cannot be picked", why=f"{match['course']}: {match['why_not']}", hint="drop it from --course")
        else:
            picked.append(match["value"])
    if unknown:
        fail("course not in the leave period", why=", ".join(unknown), hint="pick keys from the preview's courses")
    missing = [n for n, v in (("reason", reason.strip()), ("phone", phone)) if not v]
    if phone and not re.fullmatch(r"\d+", phone):
        fail("invalid phone", why="digits only", hint="write the number without spaces or dashes")
    data: dict[str, Any] = {
        "submitted": False,
        "type": kind,
        "from": d1.isoformat(),
        "to": d2.isoformat(),
        "reason": reason or None,
        "attachments": [f[1] for f in files],
        "picked_courses": [c for c in preview["courses"] if c["value"] in picked],
        **preview,
        "missing": missing,
    }
    if not preview["can_submit"]:
        data["missing"].append("department head on file (apply on paper)")
    if kind in ("personal", "funeral", "official", "sick", "maternity", "wedding") and not files:
        data["warning"] = "this leave type usually needs proof (parent note, doctor's note or unit head's note); you can still attach it before the form is decided"
    if not confirm or data["missing"]:
        data["next"] = "fix: " + ", ".join(data["missing"]) if data["missing"] else "call again with confirm=true to send; the chosen teachers and the department head get notified"
        emit(data, {"confirm": False}, human=lambda d, _m: console.print(json.dumps(d, ensure_ascii=False, indent=2)))
        return
    try:
        before = {f["form_id"] for f in parse_forms(_get(opener, "form_list.php?t=3"), "pending")}
        body, ctype = multipart(build_submission(d1, d2, code, reason.strip(), phone, picked, {"exam": exam, "concern": concern, "reasons": mental_reason}), files)
    except (OSError, http.client.HTTPException):
        _offline()
    try:
        # 60 s keeps the POST inside the MCP runner's 120 s limit, so this handler, not the runner, reports a slow submit.
        with opener.open(Request(BASE + "submit.php", data=body, headers={**UA, "Content-Type": ctype}), timeout=60) as r:
            answer = text(r.read().decode("utf-8", errors="replace"))[:300]
        after = parse_forms(_get(opener, "form_list.php?t=3"), "pending")
    except (OSError, http.client.HTTPException) as e:
        _unknown_outcome(e)
    new = [f for f in after if f["form_id"] not in before]
    if not new:
        fail("the leave system did not list a new form", why=answer or "no answer text", hint="open stuoffcourse.nycu.edu.tw to check before trying again")
    data.update(submitted=True, form_id=new[0]["form_id"], url=new[0]["url"], site_message=answer or None)
    data.pop("next", None)
    emit(data, {"confirm": True}, human=lambda d, _m: console.print(f"[green]✓[/] form {d['form_id']}"))


@app.command("withdraw", help="Withdraw a pending leave form. Without --confirm it only shows the form.")
def withdraw(
    form_id: str = typer.Argument(..., help="Pending form id from `list --status pending`."),
    confirm: bool = typer.Option(False, "--confirm", help="Withdraw it. Without it nothing is sent."),
) -> None:
    if not re.fullmatch(r"\d{6,}", form_id):
        fail("invalid form id", why=f"got {form_id!r}", hint="take the form_id from leave_list_forms")
    opener = _session()
    try:
        pending = parse_forms(_get(opener, "form_list.php?t=3"), "pending")
    except URLError:
        _offline()
    form = next((f for f in pending if f["form_id"] == form_id), None)
    if not form:
        fail("only a pending form can be withdrawn", why=f"form {form_id} is not pending", hint="check leave_list_forms; a decided form cannot be withdrawn here")
    if not confirm:
        emit({"withdrawn": False, "form": form, "next": "call again with confirm=true to withdraw it"}, {"confirm": False, "tested": False})
        return
    try:
        answer = text(_get(opener, f"cancel_form.php?s={form_id}"))[:300]
        still = any(f["form_id"] == form_id for f in parse_forms(_get(opener, "form_list.php?t=3"), "pending"))
    except URLError:
        _offline()
    if still:
        fail("the form is still pending", why=answer or "no answer text", hint="withdraw it at stuoffcourse.nycu.edu.tw, and report the page to the nycu maintainers")
    emit({"withdrawn": True, "form": form, "site_message": answer or None}, {"confirm": True, "tested": False})


if __name__ == "__main__":
    app()
