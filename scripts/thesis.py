#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU thesis submission atoms (smtc.lib.nycu.edu.tw, 博碩士論文提交系統): progress and history.

Reached through the portal SSO relay (lib04). Read-only: uploading the full
text, the bibliographic record, the authorization and the final submit stay
on the website, because they upload files and sign a licence.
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
from _html import rows, text  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU thesis submission atoms (read-only).")
console = Console()

BASE = "https://smtc.lib.nycu.edu.tw/stu/"
_PRIVATE = ("帳號", "姓名")


def parse_profile(page: str) -> dict[str, Any]:
    """The progress card and the 9-step bar. Account and name rows are dropped."""
    page = re.sub(r"(?s)<!--.*?-->", "", page)
    steps = []
    for classes, body in re.findall(r'(?is)<div class="stepper-item([^"]*)">(.*?)</div>\s*</div>', page):
        name = re.search(r'(?is)class="step-name">(.*?)</div>', body + "</div>")
        steps.append({"step": text(name.group(1)) if name else None, "done": "completed" in classes, "current": "active" in classes})
    card = re.search(r"(?is)<h4>提交進度</h4>(.*?)</table>", page)
    fields = {}
    for r in rows(card.group(1) if card else ""):
        if len(r) >= 2 and r[0].rstrip(":：") not in _PRIVATE:
            fields[r[0].rstrip(":：")] = r[1] or None
    return {"status": fields.pop("提交進度", None), "details": fields, "steps": steps}


def parse_record(page: str) -> dict[str, list[dict]]:
    """The rejection history and the file log tables of /stu/record."""
    out: dict[str, list[dict]] = {"rejections": [], "files": []}
    for table in re.findall(r"(?is)<table\b.*?</table>", re.sub(r"(?s)<!--.*?-->", "", page)):
        grid = rows(table)
        if len(grid) < 2:
            continue
        head = grid[0]
        key = "rejections" if "退件日期" in head else "files" if "檔案" in " ".join(head) else None
        if key:
            out[key] += [dict(zip(head, r)) for r in grid[1:] if len(r) == len(head) and any(r)]
    for f in out["files"]:
        f.pop("IP", None)
    return out


def _get(opener, path: str) -> str:
    try:
        with opener.open(Request(BASE + path, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
            return r.read().decode("utf-8", errors="replace")
    except URLError as e:
        fail("the thesis system did not answer", why=str(e), hint="try again later")


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("status", help="Show my thesis submission progress, the step I am on, rejections and the file log.")
def status() -> None:
    try:
        opener, _page, _url = relay("lib04")
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    data = parse_profile(_get(opener, "thesis_profile"))
    data.update(parse_record(_get(opener, "record")))
    emit(data, {"rejections": len(data["rejections"]), "files": len(data["files"])}, human=lambda d, _m: console.print_json(data=d))


if __name__ == "__main__":
    app()
