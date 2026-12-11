#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU student affairs atoms on saofficeph2.nycu.edu.tw: conduct score (獎懲, esrp) and financial aid (學雜費減免, 弱勢助學金, 生活助學金).

Both apps take the token the portal relay puts in the landing URL, swap it at
<app>/api/auth/login for a Bearer token and read JSON. Read-only: applying for
aid is not built, because the site saves and prints the form in one step.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import json
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU conduct score and financial aid atoms (read-only).")
console = Console()

AID = {"tuition_waiver": ("tuitionWaiver", "學雜費減免"), "disadvantaged_scholarship": ("disadvantagedScholarship", "弱勢助學金"), "living_grant": ("livingGrant", "生活助學金")}


class App:
    def __init__(self, direct: str, prefix: str) -> None:
        try:
            self.opener, _page, url = relay(direct)
        except PortalError as e:
            fail(e.message, why=e.why, hint=e.hint)
        token = (parse_qs(urlparse(url).query).get("token") or [None])[0]
        if not token:
            fail("sign-in failed", why="the relay gave no token", hint="try again later")
        self.base = f"https://{urlparse(url).netloc}{prefix}"
        self.bearer = ""
        auth = self.call("/api/auth/login", {"token": token})
        self.bearer = ((auth or {}).get("data") or {}).get("token") or ""
        if not self.bearer:
            fail("sign-in failed", why="no token in the login answer", hint="try again later")

    def call(self, path: str, body: Optional[dict] = None) -> Any:
        headers = {"Accept": "application/json", "User-Agent": "Mozilla/5.0"}
        if self.bearer:
            headers["Authorization"] = "Bearer " + self.bearer
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        try:
            with self.opener.open(Request(self.base + path, data=data, headers=headers), timeout=60) as r:
                return json.loads(r.read())
        except HTTPError as e:
            fail("the system refused the request", why=f"{path}: HTTP {e.code}", hint="try again later")
        except (URLError, json.JSONDecodeError) as e:
            fail("the system did not answer", why=str(e)[:150], hint="try again later")


def score_rows(data: list[dict]) -> list[dict[str, Any]]:
    keep = lambda r: {k: v for k, v in r.items() if not isinstance(v, (dict, list)) and k not in ("stdCode", "studentName", "id")}  # noqa: E731
    return [{"year": s.get("year"), "semester": s.get("semester"), "score": s.get("score"), "records": [keep(r) for r in s.get("records") or [] if isinstance(r, dict)]} for s in data]


def window_rows(options: dict) -> list[dict[str, Any]]:
    out = []
    for kind, (key, label) in AID.items():
        for w in options.get(key) or []:
            out.append({"kind": kind, "label": label, "name": w.get("name"), "start": w.get("startDate"), "end": w.get("endDate"), "system": w.get("system")})
    return out


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("conduct", help="Show my conduct score (操行成績) per semester with its reward and penalty records.")
def conduct() -> None:
    a = App("rewards", "/esrp")
    data = score_rows((a.call("/api/student/score") or {}).get("data") or [])
    emit(data, {"count": len(data)}, human=lambda d, _m: [console.print(f"{x['year']}-{x['semester']}  {x['score']}") for x in d])


@app.command("aid", help="List the financial aid windows and my applications for tuition waiver, disadvantaged aid and the living grant.")
def aid() -> None:
    a = App("tuition-fee", "/scholarship")
    windows = window_rows(((a.call("/api/options/open_date") or {}).get("data")) or {})
    apps = []
    for kind, (_key, label) in AID.items():
        for r in (a.call(f"/api/student/{kind}?Page=1&Limit=50") or {}).get("data") or []:
            apps.append({"kind": kind, "label": label, **{k: v for k, v in r.items() if not isinstance(v, (dict, list)) and k not in ("stdCode", "studentName", "idNo", "phone", "email", "address")}})
    emit({"windows": windows, "applications": apps}, {"windows": len(windows), "applications": len(apps)})


if __name__ == "__main__":
    app()
