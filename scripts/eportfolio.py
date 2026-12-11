#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU learning portfolio (eportfolio.nycu.edu.tw, 學習歷程) and digital student ID (dsid.nycu.edu.tw, 數位學生證) atoms.

The portfolio relay lands with ?jwt=, used as a Bearer token on the API at
port 8000. The student ID relay page embeds an accessToken for /student/api.
Read-only; personal fields (ID number, birthday, phone) are never returned.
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
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU learning portfolio and student ID atoms (read-only).")
console = Console()

EP = "https://eportfolio.nycu.edu.tw:8000/api"
DSID = "https://dsid.nycu.edu.tw/student/api/student"


def _relay(direct: str):
    try:
        return relay(direct)
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)


def _get(opener, url: str, token: str) -> Any:
    req = Request(url, headers={"Accept": "application/json", "Authorization": "Bearer " + token, "User-Agent": "Mozilla/5.0"})
    try:
        with opener.open(req, timeout=60) as r:
            body = json.loads(r.read())
    except HTTPError as e:
        fail("the system refused the request", why=f"{urlparse(url).path}: HTTP {e.code}", hint="try again later")
    except (URLError, json.JSONDecodeError) as e:
        fail("the system did not answer", why=str(e)[:150], hint="try again later")
    return body.get("data") if isinstance(body, dict) else body


def requirement_rows(rows: list[dict]) -> list[dict[str, Any]]:
    return [{"program": r.get("grd_name"), "credits_to_graduate": r.get("grd_credit"), "general_education": r.get("gen_course"),
             "language": r.get("lan_course"), "arts": r.get("art_course"), "service_learning": r.get("service_course")} for r in rows or []]


def term_rows(rows: list[dict]) -> list[dict[str, Any]]:
    """Credits and GPA per term; the row with year 0 is the total so far."""
    return [{"year": None if str(r.get("trm_year")) == "0" else r.get("trm_year"), "term": None if str(r.get("trm_term")) == "0" else r.get("trm_term"),
             "total": str(r.get("trm_year")) == "0", "credits": r.get("trm_gcredit"), "gpa": r.get("trm_ascore_gpa")} for r in rows or []]


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("portfolio", help="Show my graduation requirements, credits per term, status changes, activities and awards from the learning portfolio.")
def portfolio() -> None:
    opener, _page, url = _relay("eportfolio")
    token = (parse_qs(urlparse(url).query).get("jwt") or [None])[0]
    if not token:
        fail("portfolio sign-in failed", why="the relay gave no token", hint="try again later")
    status = _get(opener, EP + "/v1/student/status", token) or {}
    scores = _get(opener, EP + "/v1/grade/scores", token) or {}
    events = _get(opener, EP + "/v1/study/event", token) or {}
    data = {
        "requirements": requirement_rows(_get(opener, EP + "/v1/grade/requirements", token)),
        "terms": term_rows(scores.get("credits")),
        "status_changes": status.get("chg") or [],
        "suspensions": status.get("sus") or [],
        "extracurriculars": events.get("extracurriculars") or [],
        "academic_activities": events.get("academics") or [],
        "awards": _get(opener, EP + "/v1/experience/awards", token) or [],
    }
    emit(data, {"terms": len(data["terms"]), "awards": len(data["awards"])}, human=lambda d, _m: console.print_json(data=d))


@app.command("student-id", help="Show whether I have an active digital student ID and my applications for one.")
def student_id() -> None:
    opener, page, _url = _relay("dsid")
    m = re.search(r"accessToken\s*:\s*['\"]([^'\"]+)", page)
    if not m:
        fail("student ID sign-in failed", why="the relay page gave no access token", hint="try again later")
    card = _get(opener, DSID + "/card/current", m.group(1)) or {}
    apps = (_get(opener, DSID + "/applications", m.group(1)) or {}).get("applications") or []
    info = card.get("cardInfo") or {}
    data = {
        "active": bool(card.get("hasActiveCard")),
        "has_applied": bool(card.get("hasApplicationRecord")),
        "card": {k: v for k, v in info.items() if not isinstance(v, (dict, list)) and k not in ("studentId", "name", "idNumber", "birthDate", "phone", "email", "photo")} or None,
        "applications": [{k: v for k, v in a.items() if not isinstance(v, (dict, list)) and k not in ("studentId", "name", "idNumber", "phone", "email")} for a in apps if isinstance(a, dict)],
    }
    emit(data, {"applications": len(data["applications"])})


if __name__ == "__main__":
    app()
