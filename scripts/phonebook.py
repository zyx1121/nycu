#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich"]
# ///
"""NYCU phone directory atoms (ga-ephone.nycu.edu.tw): search people and units.

The directory is public and needs no login. Results are grouped by unit, with
the unit's extension, direct line, fax and campus, then its listed staff.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import http.cookiejar
import re
from typing import Any, Optional
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import rows, text  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU phone directory search.")
console = Console()

BASE = "https://ga-ephone.nycu.edu.tw"
MODES = {"unit": "", "person": "?Job=SeType2", "keyword": "?Job=SeType3"}
_LOCALE = re.compile(r"""\{\{\s*locale\s*==\s*'tw'\s*\?\s*"([^"]*)"\s*:\s*"([^"]*)"\s*\}\}""")
_LABEL = re.compile(r"""\{\{\s*\$t\('columns\.([^']+)'\)\s*\}\}""")


def _zh(fragment: str) -> str:
    return _LABEL.sub(r"\1", _LOCALE.sub(r"\1", fragment))


def _en(fragment: str) -> str:
    return _LOCALE.sub(r"\2", fragment)


def _field(line: str, label: str) -> Optional[str]:
    m = re.search(rf"{label}\s*[:：]\s*(\S+)", line)
    return m.group(1) if m and not m.group(1).endswith(("：", ":")) and not re.match(r"(代表分機|專線電話|傳真|單位網址)", m.group(1)) else None


def parse_results(page: str) -> list[dict[str, Any]]:
    """Units in result order, each with its contact lines and staff rows."""
    blocks = re.split(r'(?=<td class="font-skyblue-15">)', page)[1:]
    out = []
    for block in blocks:
        title = re.search(r'(?s)<td class="font-skyblue-15">(.*?)</td>', block)
        path_zh = [p.strip() for p in text(_zh(title.group(1))).split(">")]
        path_en = [p.strip() for p in text(_en(title.group(1))).split(">")]
        info = text(_zh(block.split('class="tab-title"', 1)[0]))
        link = re.search(r'單位網址\'\)\}\}\s*:\s*(?:<[^>]*href="([^"]+)")', block)
        staff = []
        for r in rows(_zh(block)):
            if len(r) == 6 and r[0] != "姓名":
                staff.append({"name": r[0], "title": r[1] or None, "phone": r[3] or None, "extension": r[4] or None, "email": r[5] or None})
        out.append({
            "unit": path_zh[-1] if path_zh else None,
            "unit_en": path_en[-1] if path_en else None,
            "campus": path_zh[0] if len(path_zh) > 1 else None,
            "category": path_zh[1] if len(path_zh) > 2 else None,
            "extension": _field(info, "代表分機"),
            "phone": _field(info, "專線電話"),
            "fax": _field(info, "傳真"),
            "url": link.group(1) if link else None,
            "staff": staff,
        })
    return out


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command(help="Search the directory by unit name, person name, or any keyword.")
def search(
    query: str = typer.Argument(..., help="Unit, person or keyword, in Chinese or English."),
    by: str = typer.Option("keyword", "--by", help="unit, person or keyword."),
    limit: int = typer.Option(20, "--limit", help="Maximum units to return."),
) -> None:
    if by not in MODES:
        fail("invalid search mode", why=f"got {by!r}", hint="use unit, person or keyword")
    opener = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
    try:
        home = opener.open(Request(BASE + "/index.php", headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read().decode("utf-8", errors="replace")
        token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', home)
        if not token:
            fail("the phone directory changed", why="no csrf_token on the search page", hint="open ga-ephone.nycu.edu.tw to check")
        req = Request(BASE + "/search/index.php" + MODES[by], data=urlencode({"sKeyword": query, "csrf_token": token.group(1)}).encode(), headers={"User-Agent": "Mozilla/5.0"})
        page = opener.open(req, timeout=30).read().decode("utf-8", errors="replace")
    except URLError:
        fail("the phone directory did not answer", hint="try again later")
    units = parse_results(page)
    emit(units[:limit], {"count": min(len(units), limit), "total": len(units), "by": by}, human=lambda d, _m: [console.print(f"{u['unit']}  ext {u['extension']}  {u['phone']}  ({len(u['staff'])} staff)") for u in d])


if __name__ == "__main__":
    app()
