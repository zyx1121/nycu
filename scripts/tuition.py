#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU tuition atoms (tuition.nycu.edu.tw): tuition bills, payment notes and payment receipts.

Reached through the portal SSO relay; the site only answers campus
addresses, so off campus it needs the NYCU VPN. Only lists and downloads;
it never pays.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import datetime as _dt
import html as _html
import os
import re
from typing import Any, Optional
from urllib.error import URLError
from urllib.parse import parse_qs, urljoin, urlparse
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import text  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU tuition atoms (read-only).")
console = Console()

SYS_DIRECT = "Tuition"
BASE = "https://tuition.nycu.edu.tw/"
LIST = BASE + "student/mcspaymentshow"
KINDS = {"mcspage": "bill", "paydescription": "payment_notes", "std": "receipt"}
TERMS = {"上": "1", "下": "2", "暑": "X"}


def parse_bills(page: str) -> list[dict[str, Any]]:
    """Links of the bills page: one item per document, keyed so `download` can find it again."""
    out = []
    for href, label in re.findall(r'(?is)<a[^>]*href=["\']?([^"\' >]*/student/(?:mcspage|paydescription|std)\?[^"\' >]+)["\']?[^>]*>(.*?)</a>', page):
        href = _html.unescape(href)
        q = {k: v[0] for k, v in parse_qs(urlparse(href).query).items()}
        kind = KINDS[urlparse(href).path.rsplit("/", 1)[-1]]
        term = q.get("term")
        semester = f"{q.get('annual', '')}{term if term in ('1', '2') else 'X'}"
        out.append({
            "id": f"{kind}:{semester}:{q.get('type') or q.get('cashiertype') or ''}:{q.get('dep', '')}",
            "semester": semester,
            "kind": kind,
            "fee": q.get("type") or q.get("cashiertype"),
            "department": q.get("dep"),
            "title": text(label),
            "format": "pdf" if kind == "receipt" else "html",
            "url": urljoin(LIST, href),
        })
    order = {"bill": 0, "payment_notes": 1, "receipt": 2}
    out.sort(key=lambda b: (b["semester"], -order[b["kind"]]), reverse=True)
    return out


def _session():
    try:
        opener, _page, _url = relay(SYS_DIRECT)
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    return opener


def _get(opener, url: str) -> tuple[bytes, str]:
    try:
        with opener.open(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=90) as r:
            return r.read(), r.headers.get("Content-Type", "")
    except URLError:
        fail("the tuition system did not answer", why="it only answers campus addresses", hint="connect to the NYCU VPN, then try again")


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("list", help="List tuition bills, payment notes and payment receipts, newest semester first.")
def list_bills() -> None:
    opener = _session()
    body, _ = _get(opener, LIST)
    data = parse_bills(body.decode("utf-8", errors="replace"))
    emit(data, {"count": len(data)}, human=lambda d, _m: [console.print(f"{b['semester']}  {b['kind']:14} {b['title']}") for b in d])


def _target(out: Optional[_Path], name: str) -> _Path:
    if out is None:
        downloads = _Path.home() / "Downloads"
        return (downloads if downloads.is_dir() else _Path.cwd()) / name
    out = out.expanduser()
    if out.is_dir() or str(out).endswith(("/", "\\")):
        return out.resolve() / name
    return out.resolve()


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


@app.command("download", help="Save one bill, payment note or receipt from `list` (receipts are PDF, bills and notes are HTML pages).")
def download(
    bill_id: str = typer.Argument(..., help="An id from `list`, like receipt:1142:mcs:3551."),
    out: Optional[_Path] = typer.Option(None, "--out", help="File or directory. Default: ~/Downloads, else the current directory."),
) -> None:
    opener = _session()
    body, _ = _get(opener, LIST)
    bill = next((b for b in parse_bills(body.decode("utf-8", errors="replace")) if b["id"] == bill_id), None)
    if not bill:
        fail("no such bill", why=f"got {bill_id!r}", hint="take the id from tuition_list_bills")
    data, ctype = _get(opener, bill["url"])
    ext = "pdf" if data[:4] == b"%PDF" else "html"
    if ext == "html" and "html" not in ctype:
        fail("the tuition system returned something unexpected", why=ctype, hint="open tuition.nycu.edu.tw to check")
    if ext == "html":
        page = data.decode("utf-8", errors="replace")
        if "<base" not in page.lower():
            page = re.sub(r"(?i)<head>", f'<head><base href="{bill["url"]}">', page, count=1)
        data = page.encode("utf-8")
    # The id's fee type and department tell two bills of one semester apart.
    parts = [re.sub(r"[^A-Za-z0-9_-]+", "-", p).strip("-") for p in bill["id"].split(":")]
    target = _write_new(_target(out, f"nycu-tuition-{'-'.join(p for p in parts if p)}-{_dt.date.today():%Y%m%d}.{ext}"), data)
    emit({"path": str(target), "format": ext, "size": len(data), "bill": bill}, human=lambda d, _m: console.print(f"[green]✓[/] {d['path']}"))


if __name__ == "__main__":
    app()
