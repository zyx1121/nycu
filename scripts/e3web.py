#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU E3 web atoms: pages the E3 web service API does not cover, read with a web session.

The portal relay for `e3alert` signs in to the E3 website itself, so these
commands need no E3 token. `warnings` reads the early warning system
(local/midtermwarning), where teachers flag students at risk mid-term.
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

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _html import rows, text  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU E3 web atoms (read-only).")
console = Console()

WARNINGS = "https://e3p.nycu.edu.tw/local/midtermwarning/"


def main_region(page: str) -> str:
    m = re.search(r'(?is)<section[^>]*id="region-main"[^>]*>(.*?)</section>', page)
    return m.group(1) if m else page


def parse_warnings(page: str) -> dict[str, Any]:
    """Tabs and tables of the early warning page. A table's first row is its header."""
    region = main_region(page)
    tabs = [text(t) for t in re.findall(r'(?is)<a[^>]*class="[^"]*nav-link[^"]*"[^>]*>(.*?)</a>', region)]
    items = []
    for table in re.findall(r"(?is)<table\b.*?</table>", region):
        grid = rows(table)
        if len(grid) < 2:
            continue
        head = grid[0]
        for r in grid[1:]:
            if len(r) == len(head) and any(r):
                items.append({h or f"column{i + 1}": (v or None) for i, (h, v) in enumerate(zip(head, r))})
    notice = text(re.sub(r"(?is)<table\b.*?</table>|<ul[^>]*nav-tabs.*?</ul>", " ", region))
    return {"warnings": items, "tabs": tabs, "notice": notice or None}


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("warnings", help="List mid-term early warnings teachers raised for you. Empty when none.")
def warnings() -> None:
    try:
        _opener, page, url = relay("e3alert")
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    except URLError as e:
        fail("E3 did not answer", why=str(e), hint="try again later")
    if "midtermwarning" not in url:
        fail("the early warning page did not open", why=url, hint="sign in at e3p.nycu.edu.tw/local/midtermwarning to check")
    data = parse_warnings(page)
    emit(data, {"count": len(data["warnings"])}, human=lambda d, _m: console.print(d))


if __name__ == "__main__":
    app()
