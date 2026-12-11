#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25", "pillow>=11"]
# ///
"""NYCU registrar atoms: semester summaries, course grades, enrollment certificate.

Wraps the registrar's student system (regist.nycu.edu.tw/p_student), reached
through the portal SSO layer in `lib/_nycu_portal.py`. Pages are ASP.NET and
read over HTTP with the relay session's cookies.

The certificate button returns a JPEG image of the A4 certificate (no serial
number, no fee, no quota as of 2026-12). `certificate` saves it as it comes,
or wraps it in a PDF on request.

Read-only. Works off campus.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import datetime as _dt
import os
import re
from typing import Any, Optional
from urllib.parse import urlencode, urljoin
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import hidden_fields, number, rows, table, text  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU registrar atoms: semesters, grades, enrollment certificate.")
console = Console()

SYS_DIRECT = "regist"
SUMMARY = "grd_stdscorelist.aspx?power=5"
GRADES = "grd_stdscoreedit.aspx?power=5"
CERTIFICATE = "grd_stdapplyprove.aspx?power=20"
_TERM = {"上": "1", "下": "2", "暑": "X"}


def acysem(label: str) -> Optional[str]:
    """'114上' -> '1141', '114下' -> '1142', '114暑' -> '114X'; codes pass through."""
    label = (label or "").strip()
    if re.fullmatch(r"\d{3}[12X]", label):
        return label
    m = re.fullmatch(r"(\d{2,3})\s*([上下暑])", label)
    return f"{m.group(1)}{_TERM[m.group(2)]}" if m else None


def parse_semesters(page: str) -> list[dict[str, Any]]:
    """Rows of the semester summary table: credits, GPA and rank per semester."""
    out = []
    for cells in rows(table(page, "GridView1")):
        if len(cells) < 9 or not cells[0].isdigit():
            continue
        out.append({
            "semester": acysem(cells[1]) or cells[1],
            "status": cells[2] or None,
            "class": cells[3] or None,
            "credits_taken": number(cells[5]),
            "credits_earned": number(cells[6]),
            "gpa": number(cells[7]),
            "rank": cells[8] or None,
            "note": (cells[10] if len(cells) > 10 else "") or None,
        })
    return out


def parse_grades(page: str) -> dict[str, Any]:
    """Course rows and, for one semester, its totals line."""
    courses = []
    for cells in rows(table(page, "GridView1")):
        if len(cells) < 10 or not cells[0].isdigit():
            continue
        courses.append({
            "semester": acysem(cells[1]) or cells[1],
            "course_id": cells[2] or None,
            "department": cells[3] or None,
            "name": cells[4],
            "type": cells[5] or None,
            "credits": number(cells[6]),
            "grade": cells[7] or None,
            "grade_status": cells[8] or None,
            "teachers": [t for t in re.split(r"[;；]", cells[9]) if t],
        })
    flat = text(page)
    totals = {}
    for key, label in (("credits_taken", "修課學分"), ("credits_earned", "實得學分"), ("gpa", "平均"), ("rank", "名次"), ("class_size", "班級人數")):
        m = re.search(rf"{label}[:：]\s*([\d.]+|-)?", flat)
        if m and m.group(1) and m.group(1) != "-":
            totals[key] = number(m.group(1)) if key not in ("rank", "class_size") else m.group(1)
    return {"courses": courses, "totals": totals or None}


def _get(opener, url: str) -> tuple[str, bytes, dict]:
    with opener.open(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        return r.geturl(), r.read(), dict(r.headers)


def _session():
    try:
        opener, _page, url = relay(SYS_DIRECT)
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    return opener, url


def sniff(body: bytes) -> Optional[str]:
    """File type from the first bytes: jpg, png or pdf."""
    if body[:3] == b"\xff\xd8\xff":
        return "jpg"
    if body[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if body[:4] == b"%PDF":
        return "pdf"
    return None


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command(help="List every semester with credits taken and earned, GPA and rank.")
def semesters() -> None:
    opener, url = _session()
    _, body, _ = _get(opener, urljoin(url, SUMMARY))
    data = parse_semesters(body.decode("utf-8", errors="replace"))
    emit(data, {"count": len(data)}, human=lambda d, _m: [console.print(f"{s['semester']}  {s['credits_earned']}/{s['credits_taken']}  GPA {s['gpa']}  rank {s['rank'] or '-'}") for s in d])


@app.command(help="List course grades for one semester (e.g. 1142), or every semester when omitted.")
def grades(semester: Optional[str] = typer.Option(None, "--semester", help="Semester code like 1142; omit for every semester.")) -> None:
    if semester and not acysem(semester):
        fail("invalid semester", why=f"got {semester!r}", hint="use a code like 1141, 1142 or 114X")
    opener, url = _session()
    target = urljoin(url, GRADES + (f"&yearterm={semester}" if semester else ""))
    _, body, _ = _get(opener, target)
    data = parse_grades(body.decode("utf-8", errors="replace"))
    if not semester:
        data["totals"] = None
    emit(data, {"count": len(data["courses"]), "semester": semester}, human=lambda d, _m: [console.print(f"{c['semester']} {c['name']}  {c['credits']}  {c['grade']}") for c in d["courses"]])


@app.command(help="Save the enrollment certificate (在學證明) the registrar prints, as JPEG or PDF.")
def certificate(
    out: Optional[_Path] = typer.Option(None, "--out", help="File or directory. Default: ~/Downloads, else the current directory. Never overwrites."),
    fmt: str = typer.Option("jpg", "--format", help="jpg (as issued) or pdf (the same image in a PDF)."),
) -> None:
    if fmt not in ("jpg", "pdf"):
        fail("invalid format", why=f"got {fmt!r}", hint="use jpg or pdf")
    suffix = _named_suffix(out)
    if suffix and suffix not in _SUFFIXES[fmt]:
        fail("the file name does not match the format", why=f"{suffix} with format {fmt}", hint=f"name the file {_SUFFIXES[fmt][0]}, or pass the format that matches {suffix}")
    opener, url = _session()
    page_url, body, _ = _get(opener, urljoin(url, CERTIFICATE))
    page = body.decode("utf-8", errors="replace")
    if not re.search(r"btnPrint", page):
        fail("the certificate page has no print button", why=text(page)[:200], hint="the registrar may have changed the page; open regist.nycu.edu.tw to check")
    form = {**hidden_fields(page), "__EVENTTARGET": "btnPrint", "__EVENTARGUMENT": ""}
    req = Request(page_url, data=urlencode(form).encode(), headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/x-www-form-urlencoded"})
    with opener.open(req, timeout=120) as r:
        image = r.read()
    kind = sniff(image)
    if kind is None:
        fail("the registrar did not return a certificate", why=text(image[:2000].decode("utf-8", errors="replace"))[:200], hint="try again later, or print it at regist.nycu.edu.tw")
    if fmt == "pdf" and kind != "pdf":
        image = to_pdf(image)
        kind = "pdf"
    target = _write_new(_target(out, kind), image)
    emit({"path": str(target), "format": kind, "size": len(image)}, human=lambda d, _m: console.print(f"[green]✓[/] {d['path']} ({d['format']}, {d['size']:,}b)"))


def to_pdf(image: bytes) -> bytes:
    """Wrap an image in a one-page PDF at 300 DPI (A4 for the registrar's 2481x3507 scan)."""
    import io

    from PIL import Image, ImageFile

    ImageFile.LOAD_TRUNCATED_IMAGES = True  # the registrar's JPEG lacks its end marker
    buffer = io.BytesIO()
    Image.open(io.BytesIO(image)).convert("RGB").save(buffer, "PDF", resolution=300)
    return buffer.getvalue()


_SUFFIXES = {"jpg": (".jpg", ".jpeg"), "pdf": (".pdf",)}


def _named_suffix(out: Optional[_Path]) -> str:
    """The suffix of a file the caller named, lower case; empty for a directory or no --out."""
    if out is None or str(out).endswith(("/", "\\")) or out.expanduser().is_dir():
        return ""
    return out.suffix.lower()


def _target(out: Optional[_Path], kind: str) -> _Path:
    """Where the certificate should go. The caller's file name is kept; one without a suffix gets the format's."""
    name = f"nycu-enrollment-certificate-{_dt.date.today():%Y%m%d}.{kind}"
    if out is None:
        downloads = _Path.home() / "Downloads"
        return (downloads if downloads.is_dir() else _Path.cwd()) / name
    if not _named_suffix(out):
        out = out.expanduser()
        return out.resolve() / name if out.is_dir() or str(out).endswith(("/", "\\")) else out.resolve().with_suffix("." + kind)
    target = out.expanduser().resolve()
    return target if target.suffix.lower() in _SUFFIXES[kind] else target.with_suffix("." + kind)


def _write_new(target: _Path, data: bytes) -> _Path:
    """Writes data to a new file, readable by the owner only. An existing file is never replaced: the name gets ' (1)', ' (2)'."""
    target.parent.mkdir(parents=True, exist_ok=True)
    stem, suffix, n = target.stem, target.suffix, 1
    while True:
        try:
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        except FileExistsError:
            target = target.with_name(f"{stem} ({n}){suffix}")
            n += 1
            continue
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return target


if __name__ == "__main__":
    app()
