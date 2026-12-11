#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU policy recommendation atoms (policyhub.nycu.edu.tw, 校務建言): my suggestions, announcements, submit.

The portal relay lands on /auth/callback with a one-time code; POST
/api/auth/exchange {code} turns it into a cookie session for the JSON API.

`submit` previews by default. Only --confirm calls POST /api/suggestions
and then uploads attachments; the site has no draft.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import http.client
import json
import mimetypes
import re
import time
import uuid
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import text  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU policy recommendation atoms.")
console = Console()

BASE = "https://policyhub.nycu.edu.tw"
# Decision: the site publishes no limits, so stay conservative. A file over the size cap or outside
# the usual document, image and archive types is rejected before anything is created.
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ATTACHMENT_SUFFIXES = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".txt", ".csv", ".rtf",
                       ".png", ".jpg", ".jpeg", ".gif", ".webp", ".zip", ".7z"}
# The MCP server kills this script after 120 s (timeoutMs in src/tools/policyhub.ts) and then the
# output, with the uid of a created suggestion, is lost. `submit` stops starting network calls once
# this budget, counted from its start, is used up, so it always emits before the kill.
SUBMIT_BUDGET_S = 100.0
CALL_TIMEOUT_S = 60.0
MIN_CALL_S = 5.0
clock = time.monotonic


class CallError(Exception):
    """A Hub.call failure that the caller handles itself (soft=True)."""

    def __init__(self, message: str, why: str) -> None:
        super().__init__(message)
        self.message, self.why = message, why


class Hub:
    def __init__(self) -> None:
        try:
            self.opener, _page, url = relay("policyhub")
        except PortalError as e:
            fail(e.message, why=e.why, hint=e.hint)
        code = re.search(r"[?#&]code=([^&]+)", url)
        if not code:
            fail("policyhub sign-in failed", why="the relay gave no sign-in code", hint="try again later")
        self.call("/api/auth/exchange", {"code": code.group(1)})

    def call(self, path: str, body: Any = None, raw: Optional[tuple[bytes, str]] = None, soft: bool = False,
             timeout: float = CALL_TIMEOUT_S) -> Any:
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
        data = None
        if raw is not None:
            data, headers["Content-Type"] = raw
        elif body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        try:
            with self.opener.open(Request(BASE + path, data=data, headers=headers), timeout=timeout) as r:
                text = r.read().decode("utf-8", errors="replace")
        except HTTPError as e:
            why = f"{path}: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:150]}"
            if soft:
                raise CallError("policyhub refused the request", why) from None
            fail("policyhub refused the request", why=why, hint="check the id")
        except (URLError, OSError, http.client.HTTPException) as e:
            if soft:
                raise CallError("policyhub did not answer", str(e) or type(e).__name__) from None
            fail("policyhub did not answer", why=str(e) or type(e).__name__, hint="try again later")
        try:
            return json.loads(text) if text.strip() else None
        except json.JSONDecodeError:
            return text


def suggestion(s: dict) -> dict[str, Any]:
    keep = ("uid", "id", "subject", "description", "status", "created_at", "updated_at", "reply", "response", "department", "dept_name")
    return {k: v for k, v in s.items() if k in keep or not isinstance(v, (dict, list))}


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("list", help="List my suggestions and a count per status.")
def list_mine(page: int = typer.Option(1, "--page", help="Page number.")) -> None:
    h = Hub()
    mine = h.call(f"/api/suggestions/me?page={max(1, page)}&size=20") or {}
    summary = h.call("/api/suggestions/me/stats/summary") or []
    data = [suggestion(s) for s in mine.get("items") or []]
    emit(data, {"count": len(data), "total": mine.get("total_items"), "page": mine.get("current_page"), "has_next_page": mine.get("has_next_page"),
                "by_status": {x.get("status"): x.get("count") for x in summary if isinstance(x, dict)}})


@app.command("get", help="Read one of my suggestions with its handling log.")
def get(suggestion_id: str = typer.Argument(..., help="Suggestion uid from `list`.")) -> None:
    if not re.fullmatch(r"[\w-]{4,64}", suggestion_id):
        fail("invalid suggestion id", why=f"got {suggestion_id!r}", hint="take the uid from policyhub_list_suggestions")
    h = Hub()
    item = h.call(f"/api/suggestions/{suggestion_id}")
    logs = h.call(f"/api/suggestions/{suggestion_id}/logs")
    emit({"suggestion": item, "logs": logs})


@app.command("announcements", help="List the active announcements of the policy recommendation system.")
def announcements() -> None:
    rows = Hub().call("/api/announcements?status=active") or []
    data = [{"title": text(r.get("title_zh") or ""), "title_en": text(r.get("title_en") or ""), "date": r.get("post_date"), "pinned": r.get("is_pinned"),
             "attachments": r.get("attachments") or []} for r in rows if isinstance(r, dict)]
    emit(data, {"count": len(data)})


def attachment_problem(f: _Path) -> Optional[str]:
    """Why this file cannot be uploaded, or None. Checked before the suggestion is created."""
    if f.suffix.lower() not in ATTACHMENT_SUFFIXES:
        return f"{f.name}: type {f.suffix or '(none)'} is not allowed"
    try:
        size = f.stat().st_size
        open(f, "rb").close()
    except OSError as e:
        return f"{f.name}: cannot read ({e.strerror})"
    if size == 0:
        return f"{f.name}: file is empty"
    if size > MAX_ATTACHMENT_BYTES:
        return f"{f.name}: {size // 1024} KB is over the {MAX_ATTACHMENT_BYTES // 1024 // 1024} MB limit"
    return None


def multipart(path: _Path) -> tuple[bytes, str]:
    boundary = "----nycu" + uuid.uuid4().hex
    kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{path.name}"\r\nContent-Type: {kind}\r\n\r\n').encode()
    return body + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


@app.command("submit", help="Submit a suggestion to the university. Without --confirm it only previews; a send is final.")
def submit(
    subject: str = typer.Option(..., "--subject", help="Subject."),
    description: str = typer.Option(..., "--description", help="The suggestion itself."),
    attach: list[str] = typer.Option([], "--attach", help="File to attach, repeatable."),
    confirm: bool = typer.Option(False, "--confirm", help="Send it."),
) -> None:
    files = []
    for p in attach:
        f = _Path(p).expanduser()
        if not f.is_file():
            fail("attachment not found", why=str(f), hint="pass an absolute path")
        files.append(f)
    blocked = [m for m, bad in (("subject is empty", not subject.strip()), ("description is empty", not description.strip())) if bad]
    blocked += [m for m in map(attachment_problem, files) if m]
    data: dict[str, Any] = {"sent": False, "subject": subject.strip(), "description": description.strip(), "attachments": [f.name for f in files], "blocked": blocked}
    if not confirm or blocked:
        data["next"] = "fix: " + "; ".join(blocked) if blocked else "call again with confirm=true to send it; the university's offices read it and the send is final"
        emit(data, {"confirm": False})
        return
    start = clock()

    def left() -> float:
        return SUBMIT_BUDGET_S - (clock() - start)

    h = Hub()
    if left() < MIN_CALL_S:
        fail("policyhub sign-in took too long", why="no time was left to send the suggestion; nothing was sent", hint="try again later")
    try:
        created = h.call("/api/suggestions", {"subject": data["subject"], "description": data["description"]}, soft=True,
                         timeout=min(CALL_TIMEOUT_S, left()))
    except CallError as e:
        fail(e.message, why=e.why, hint="the suggestion may exist anyway; check policyhub_list_suggestions before sending again")
    uid = (created.get("data") or created).get("uid") if isinstance(created, dict) else None
    if not uid:
        fail("policyhub did not return the new suggestion", why=str(created)[:200], hint="check policyhub_list_suggestions before sending again")
    results: list[dict[str, Any]] = []
    for f in files:
        if left() < MIN_CALL_S:
            results.append({"file": f.name, "uploaded": False, "why": "not tried: time budget used up"})
            continue
        try:
            h.call(f"/api/suggestions/{uid}/attachments", raw=multipart(f), soft=True, timeout=min(CALL_TIMEOUT_S, left()))
            results.append({"file": f.name, "uploaded": True})
        except Exception as e:  # noqa: BLE001 - the suggestion exists; any failure must still emit the uid
            results.append({"file": f.name, "uploaded": False, "why": getattr(e, "why", None) or str(e)})
    failed = [r["file"] for r in results if not r["uploaded"]]
    out: dict[str, Any] = {**data, "sent": True, "blocked": [], "uid": uid, "attachment_results": results}
    if failed:
        out["next"] = f"the suggestion already exists (uid {uid}); do NOT send it again. These attachments did not upload: {', '.join(failed)}. Tell the user to add them on policyhub.nycu.edu.tw"
    emit(out, {"confirm": True})


if __name__ == "__main__":
    app()
