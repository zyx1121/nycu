#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "pypdf>=5", "keyring>=25"]
# ///
"""NYCU salary atom: every pay item the salary and income tax system lists.

Wraps the "各類薪資入帳查詢" page of salaryweb.nycu.edu.tw. Besides payroll
and cashier payments, it lists the irregular income the cashier inquiry
system leaves out: lecture fees, travel reimbursements, honoraria and
scholarships.

salaryweb has its own account, not the portal SSO: the user name is the
national ID number and the password is set on salaryweb. Six wrong
passwords in a row lock the account, so a call signs in once and never
retries a rejected sign-in.

Read-only. Works off campus. Never outputs the ID number, a full account
number or the password.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]

_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import datetime as _dt
import io
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from typing import Any, Optional

import typer
from rich.console import Console
from rich.table import Table

from _envelope import emit, fail  # noqa: E402
from _nycu_portal import _SSL_CTX, PortalError, scrub, secret  # noqa: E402

app = typer.Typer(
    rich_markup_mode=None,
    no_args_is_help=True,
    add_completion=False,
    help="NYCU salary atom: pay items from the salary and income tax system.",
)
console = Console()


@app.callback()
def _main() -> None:
    """Keeps `list` a subcommand: Typer runs a lone command as the whole app."""


ORIGIN = "https://salaryweb.nycu.edu.tw/"
QUERY_PAGE = "fmSary03.aspx"
P = "#ctl00_ContentPlaceHolder1_"
# The password lives here; its account is the national ID number, or empty when NATIONAL_ID holds it.
SALARY_SERVICE = "kilo/nycu-salaryweb"
NATIONAL_ID = "kilo/national-id"
PAGE_ROWS = 500
# Pay slips are PDFs fetched one request each; a few at a time keeps a 3 year range near half a minute.
SLIP_WORKERS = 8
SLIP_TRIES = 3

_ID_RE = re.compile(r"[A-Z][12]\d{8}")
# Bank accounts run 10+ digits; shorter runs are ROC dates (1150708) and budget codes, which memos need.
_LONG_DIGITS = re.compile(r"\d{10,}")


def mask(text: Optional[str], *secrets: str) -> Optional[str]:
    """Scrub secrets, ID numbers and runs of 10+ digits (account numbers) from text bound for output."""
    text = scrub(text, *secrets)
    if not text:
        return text
    text = _ID_RE.sub("<id>", text)
    return _LONG_DIGITS.sub(lambda m: "*" + m.group(0)[-4:], text)


def credentials() -> tuple[str, str]:
    """(national ID, password). The account of the salaryweb secret wins; else the national-id secret."""
    ident, password = secret(SALARY_SERVICE, need_account=False)
    if not ident:
        _, ident = secret(NATIONAL_ID, need_account=False)
    return ident.strip().upper(), password


def _amount(value: Any) -> Optional[int]:
    digits = re.sub(r"[^\d-]", "", str(value or ""))
    try:
        return int(digits)
    except ValueError:
        return None


def _text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def from_roc_dot(value: str) -> Optional[str]:
    """115.09.15 -> 2026-09-15."""
    m = re.fullmatch(r"(\d{2,3})\.(\d{1,2})\.(\d{1,2})", value.strip())
    if not m:
        return None
    try:
        return _dt.date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return None


def split_kind(label: str) -> tuple[str, Optional[str]]:
    """'講座鐘點費 {50}' -> ('講座鐘點費', '50'): the pay type and its income tax code."""
    m = re.match(r"(.*?)\s*\{(\w+)\}\s*$", label)
    if m:
        return _text(m.group(1)), m.group(2)
    return _text(label), None


def parse_rows(rows: list[list[str]]) -> list[dict]:
    """Grid rows -> pay items.

    Columns: 入帳日期, 明細列印 (pay type), 備註, 應支, 應扣, 實支, 傳票號碼, 職員編號, 姓名, 銀行別, 類別.
    The staff number column can hold the ID number, and the name is the user's own: both are dropped.
    """
    out = []
    for cells in rows:
        if len(cells) < 11:
            continue
        date = from_roc_dot(cells[0])
        if not date:
            continue
        kind, code = split_kind(cells[1])
        out.append({
            "date": date,
            "kind": kind,
            "income_code": code,
            "memo": mask(_text(cells[2])),
            "gross": _amount(cells[3]),
            "deductions": _amount(cells[4]),
            "net": _amount(cells[5]),
            "voucher": _text(cells[6]) or None,
            "bank": _text(cells[9]) or None,
            "status": _text(cells[10]) or None,
            "account_last4": None,
            "lines": [],
        })
    return out


_AMOUNT_TOKEN = re.compile(r"^-?[\d,]+$")


def parse_detail(text: str) -> dict:
    """Text of one pay slip PDF -> account_last4 and its lines.

    A slip lists earnings on the left and deductions on the right, between the
    header row and the totals. A line without an amount continues the item above.
    """
    last4 = None
    m = re.search(r"\b(\d{2,4}X{3,}\d{2,})", text)
    if m:
        last4 = re.sub(r"\D", "", m.group(1))[-4:]
    lines: list[dict] = []
    body = text
    start = re.search(r"應扣金額", body)
    end = re.search(r"應發合計", body)
    if start and end and end.start() > start.end():
        body = body[start.end():end.start()]
    else:
        body = ""
    last: Optional[dict] = None
    for raw in body.splitlines():
        parts = [p for p in re.split(r"\s{2,}", raw.strip()) if p]
        if not parts:
            continue
        pairs: list[tuple[str, int]] = []
        name_parts: list[str] = []
        for part in parts:
            if _AMOUNT_TOKEN.match(part) and any(c.isdigit() for c in part):
                pairs.append((" ".join(name_parts), _amount(part) or 0))
                name_parts = []
            else:
                name_parts.append(part)
        if not pairs:
            # A wrapped Chinese item name: the next piece follows with no space.
            if last is not None:
                last["name"] += "".join(name_parts)
            continue
        for i, (name, amount) in enumerate(pairs):
            line = {"type": "pay" if i == 0 else "deduction", "name": _text(name), "amount": amount}
            lines.append(line)
            if i == 0:
                last = line
    for line in lines:
        line["name"] = mask(line["name"])
    return {"account_last4": last4, "lines": lines}


def pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text(extraction_mode="layout") or "" for page in reader.pages)


def _slip(path: Optional[str], cookie: str) -> Optional[dict]:
    """One pay slip PDF -> its lines, or None when it does not come back as a PDF."""
    if not path:
        return None
    req = Request(ORIGIN + path, headers={"Cookie": cookie, "User-Agent": "nycu-plugin/1.0", "Referer": ORIGIN + QUERY_PAGE})
    # A slip request sometimes fails when several run at once (cause unknown); a short pause and a retry help.
    for attempt in range(SLIP_TRIES):
        try:
            with urlopen(req, timeout=60, context=_SSL_CTX) as res:
                body = res.read()
            if body[:4] == b"%PDF":
                return parse_detail(pdf_text(body))
            why = f"not a PDF: {body[:40]!r}"
        except OSError as e:
            why = str(e)[:120]
        _sys.stderr.write(f"slip attempt {attempt + 1} failed: {why}\n")
        time.sleep(1 + attempt)
    return None


def fetch(start: _dt.date, end: _dt.date, details: bool) -> list[dict]:
    """Sign in once in headless Chromium, query the months from start to end, and read each pay slip."""
    ident, password = credentials()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise PortalError("playwright is not installed", why=str(e), hint="call `nycu_setup` to install Chromium") from e

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except Exception as e:
            raise PortalError("Chromium is not installed", why=str(e)[:300], hint="call `nycu_setup` to install Chromium") from e
        page = browser.new_page(locale="zh-TW")
        try:
            page.goto(ORIGIN + QUERY_PAGE, timeout=60000)
            page.fill("#email", ident)
            page.fill("#password", password)
            with page.expect_navigation(timeout=60000):
                page.click("#Btnsignin")
            page.wait_for_load_state("networkidle")
            if "DeskTopDefault" in page.url:
                note = page.locator("#pop-msg").inner_text() if page.locator("#pop-msg").count() else ""
                # Terminal: six wrong passwords lock the account, so never try again by ourselves.
                raise PortalError(
                    "salaryweb sign-in rejected",
                    why=mask(_text(note), password, ident) or "the sign-in page came back",
                    hint=f"check the password in {SALARY_SERVICE} on salaryweb by hand before calling again; 6 wrong passwords in a row lock the account",
                )
            if QUERY_PAGE.lower() not in page.url.lower():
                page.goto(ORIGIN + QUERY_PAGE, timeout=60000)
                page.wait_for_load_state("networkidle")
            years = page.eval_on_selector_all(f"{P}YY1 option", "os => os.map(o => o.value)")
            for day in (start, end):
                if str(day.year - 1911) not in years:
                    raise PortalError(
                        f"salaryweb keeps no data for {day.year}",
                        why=f"it offers ROC years {', '.join(years)}",
                        hint="ask for a range inside those years; salaryweb keeps about the last 3 years",
                    )
            page.select_option(f"{P}YY1", str(start.year - 1911))
            page.select_option(f"{P}MM1", f"{start.month:02d}")
            page.select_option(f"{P}YY2", str(end.year - 1911))
            page.select_option(f"{P}MM2", f"{end.month:02d}")
            page.fill(f"{P}tbCounts", str(PAGE_ROWS))
            with page.expect_navigation(timeout=60000):
                page.click(f"{P}Button1")
            page.wait_for_load_state("networkidle")
            raw = page.evaluate(
                """() => Array.from(document.querySelectorAll('#ctl00_ContentPlaceHolder1_DataGrid2 tr')).map(r => {
                    const a = Array.from(r.querySelectorAll('a')).find(x => /fmSaryDetail/.test(x.getAttribute('href') || ''));
                    const path = a ? ((a.getAttribute('href').match(/(fmSaryDetail\\w*\\.aspx\\?idx=\\d+)/) || [])[1] || null) : null;
                    return {cells: Array.from(r.cells).map(c => c.innerText), path};
                })"""
            )
            items, paths = [], []
            for row in raw:
                parsed = parse_rows([row["cells"]])
                if not parsed:
                    continue
                item = parsed[0]
                if not (start.isoformat() <= item["date"] <= end.isoformat()):
                    continue
                items.append(item)
                paths.append(row["path"])
            if details:
                cookie = "; ".join(f"{c['name']}={c['value']}" for c in page.context.cookies(ORIGIN))
                with ThreadPoolExecutor(max_workers=SLIP_WORKERS) as pool:
                    slips = list(pool.map(lambda path: _slip(path, cookie), paths))
                for item, slip in zip(items, slips):
                    if slip:
                        item.update(slip)
            if len(raw) > PAGE_ROWS:
                raise PortalError("salaryweb answered more rows than one page", why=f"{len(raw)} rows", hint="ask for a shorter range")
        except PortalError:
            raise
        except Exception as e:
            raise PortalError(
                "salaryweb did not load",
                why=mask(f"stopped at {page.url.split('?')[0]}: {str(e)[:300]}", password, ident),
                hint="the system may be down, or its page changed; open https://salaryweb.nycu.edu.tw to check",
            ) from e
        finally:
            browser.close()
    return sorted(items, key=lambda i: (i["date"], i["kind"], i["net"] or 0))


def _date(value: Optional[str], default: _dt.date, name: str) -> _dt.date:
    if not value:
        return default
    try:
        return _dt.date.fromisoformat(value)
    except ValueError:
        fail(f"{name} must be YYYY-MM-DD", why=f"got {value!r}")


@app.command(name="list", help="List pay items from the salary system between two dates, with each pay slip's lines.")
def list_salary(
    start: Optional[str] = typer.Option(None, "--from", help="First day, YYYY-MM-DD. Default: January 1 of this year."),
    end: Optional[str] = typer.Option(None, "--to", help="Last day, YYYY-MM-DD. Default: today."),
    details: bool = typer.Option(True, "--details/--no-details", help="Read each pay slip for its lines and account. Default: on."),
) -> None:
    today = _dt.date.today()
    first = _date(start, today.replace(month=1, day=1), "--from")
    last = _date(end, today, "--to")
    if first > last:
        fail("--from is after --to", why=f"{first} > {last}")
    try:
        items = fetch(first, last, details)
    except PortalError as e:
        fail(e.message, why=e.why, hint=e.hint)
    totals = {k: sum(i[k] or 0 for i in items) for k in ("gross", "deductions", "net")}
    # Items whose pay slip did not come back keep their row data but have no lines or account.
    slips_missing = sum(1 for i in items if details and not i["lines"])

    def human(d: list[dict], m: dict) -> None:
        t = Table(show_header=True, header_style="bold")
        for col in ("Date", "Kind", "Net", "Bank", "Memo"):
            t.add_column(col)
        for i in d:
            t.add_row(i["date"], i["kind"], f"{i['net']:,}" if i["net"] is not None else "-", i["bank"] or "-", (i["memo"] or "")[:50])
        console.print(t)
        console.print(f"{m['count']} items, net {m['totals']['net']:,}")

    emit(items, {"from": first.isoformat(), "to": last.isoformat(), "count": len(items), "totals": totals, "slips_missing": slips_missing}, human=human)


if __name__ == "__main__":
    app()
