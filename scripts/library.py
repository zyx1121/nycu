#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU library atoms (Ex Libris Primo, nycu.primo.exlibrisgroup.com): search the catalogue, read my account.

`search` uses Primo's public search API with no login. The account commands
relay through the portal (lib_reader_mgmt), follow the SAML sign-in into
Primo, swap the login id for a user JWT and read /primaws/rest/priv/myaccount.

Read-only. Renewing a loan or cancelling a request is not built yet: the
request bodies have not been captured from the site.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import html
import json
import re
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urljoin, urlparse
from urllib.request import Request, urlopen

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU library atoms (read-only).")
console = Console()

BASE = "https://nycu.primo.exlibrisgroup.com"
INST = "886UST_NYCU"
VID = "886UST_NYCU:886UST_NYCU"
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json, text/html, */*"}


def _first(value: Any) -> Optional[str]:
    if isinstance(value, list):
        value = value[0] if value else None
    return re.sub(r"\$\$Q.*$", "", str(value)).strip() if value else None


def parse_docs(data: dict) -> list[dict[str, Any]]:
    """Search hits: title, authors, year, type, publisher, ISBN, availability and a link."""
    out = []
    for d in data.get("docs") or []:
        pnx = d.get("pnx") or {}
        disp, ctl, add = pnx.get("display") or {}, pnx.get("control") or {}, pnx.get("addata") or {}
        rid = _first(ctl.get("recordid"))
        delivery = d.get("delivery") or {}
        loc = delivery.get("bestlocation") or {}
        out.append({
            "id": rid,
            "title": _first(disp.get("title")),
            "authors": [re.sub(r"\$\$Q.*$", "", a).strip() for a in (disp.get("creator") or []) + (disp.get("contributor") or [])][:6],
            "year": _first(disp.get("creationdate")),
            "type": _first(disp.get("type")),
            "publisher": _first(disp.get("publisher")),
            "isbn": (add.get("isbn") or [None])[0],
            "availability": delivery.get("displayedAvailability") or loc.get("availabilityStatus") or None,
            "location": " ".join(x for x in (loc.get("mainLocation"), loc.get("subLocation"), loc.get("callNumber")) if x) or None,
            "online": "Alma-E" in (delivery.get("deliveryCategory") or []) or bool(delivery.get("availabilityLinksUrl")),
            "url": f"{BASE}/discovery/fulldisplay?docid={quote(rid or '')}&vid={VID}&lang=zh-tw" if rid else None,
        })
    return out


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("search", help="Search the NYCU library catalogue and articles. No login.")
def search(
    query: str = typer.Argument(..., help="Words, a title, an author or an ISBN."),
    limit: int = typer.Option(10, "--limit", help="Hits to return, at most 50."),
    local_only: bool = typer.Option(False, "--local", help="Only what NYCU holds (books, theses, e-resources), not the article index."),
) -> None:
    params = {"inst": INST, "lang": "zh-tw", "limit": max(1, min(limit, 50)), "offset": 0, "q": f"any,contains,{query}",
              "scope": "MyInstitution" if local_only else "MyInst_and_CI", "tab": "LibraryCatalog" if local_only else "Everything", "vid": VID}
    try:
        with urlopen(Request(f"{BASE}/primaws/rest/pub/pnxs?{urlencode(params)}", headers=UA), timeout=60) as r:
            data = json.loads(r.read())
    except (HTTPError, URLError, json.JSONDecodeError) as e:
        fail("the library search did not answer", why=str(e)[:200], hint="try again later")
    hits = parse_docs(data)
    emit(hits, {"count": len(hits), "total": (data.get("info") or {}).get("total")}, human=lambda d, _m: [console.print(f"{x['year']}  {x['title']}  {x['availability']}") for x in d])


class Account:
    """A signed-in Primo session: portal relay, then the SAML hop, then a user JWT."""

    def __init__(self) -> None:
        try:
            self.opener, _page, _url = relay("lib_reader_mgmt")
        except PortalError as e:
            fail(e.message, why=e.why, hint=e.hint)
        target = quote(f"{BASE}/discovery/account?vid={VID}&section=overview&lang=zh-tw", safe="")
        url = (f"{BASE}/primaws/suprimaExtLogin?institution={INST}&lang=zh-tw&target-url={target}&authenticationProfile=NYCU_SAML"
               f"&idpCode=NYCU_SAML&auth=SAML&view={quote(VID, safe='')}&isSilent=false")
        final = url
        for _ in range(6):
            final, body = self._get(url)
            form = re.search(r'(?is)<form[^>]*action="([^"]*)"[^>]*>(.*?)</form>', body)
            if not form or not re.search(r"SAML(Request|Response)|RelayState", form.group(2)):
                break
            action = urljoin(final, html.unescape(form.group(1)))
            fields = {html.unescape(a): html.unescape(b) for a, b in re.findall(r'name="([^"]+)"[^>]*value="([^"]*)"', form.group(2))}
            if "redirect" in action:
                final, body = self._get(action + "?" + urlencode(fields))
            else:
                final, body = self._get(action, urlencode(fields).encode())
            url = final
            if "primo" in urlparse(final).netloc:
                break
        login = re.search(r"loginId=([^&]+)", final)
        if not login:
            fail("library sign-in failed", why="Primo gave no login id after the SAML hop", hint="sign in at the library website once, then try again")
        _u, jwt = self._get(f"{BASE}/primaws/rest/pub/loginJwtCache/{login.group(1)}?vid={VID}")
        self.jwt = jwt.strip().strip('"')

    def _get(self, url: str, data: Optional[bytes] = None) -> tuple[str, str]:
        headers = dict(UA)
        if data is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            with self.opener.open(Request(url, data=data, headers=headers), timeout=60) as r:
                return r.geturl(), r.read().decode("utf-8", errors="replace")
        except HTTPError as e:
            return url, e.read().decode("utf-8", errors="replace")
        except URLError as e:
            fail("the library did not answer", why=str(e), hint="try again later")

    def read(self, path: str) -> Any:
        req = Request(f"{BASE}/primaws/rest/priv/myaccount/{path}", headers={**UA, "Authorization": "Bearer " + self.jwt})
        try:
            with self.opener.open(req, timeout=60) as r:
                return json.loads(r.read())
        except (HTTPError, URLError, json.JSONDecodeError) as e:
            fail("the library account did not answer", why=f"{path}: {str(e)[:120]}", hint="try again later")


def records(data: Any, *keys: str) -> list[dict]:
    """The item list inside a myaccount answer, wherever Primo nests it."""
    node = data.get("data") if isinstance(data, dict) and "data" in data else data
    for k in keys:
        if isinstance(node, dict) and k in node:
            node = node[k]
    if isinstance(node, dict):
        node = next((v for v in node.values() if isinstance(v, list)), [node] if node else [])
    return [r for r in node if isinstance(r, dict)] if isinstance(node, list) else []


def loan_item(r: dict) -> dict[str, Any]:
    pick = lambda *names: next((r.get(n) for n in names if r.get(n) not in (None, "")), None)  # noqa: E731
    return {
        "title": pick("title"), "author": pick("author", "mainAuthor"), "due": pick("duedate", "dueDate", "due_date"),
        "status": pick("loanstatus", "loanStatus", "status"), "renewable": pick("renew", "renewable"),
        "library": pick("mainlocation", "mainLocation", "library"), "call_number": pick("callnumber", "callNumber"),
        "fine": pick("fine", "finesum"), "raw": {k: v for k, v in r.items() if not isinstance(v, (dict, list))},
    }


@app.command("account", help="Read my library account: loans, requests (holds), fines and blocks.")
def account() -> None:
    a = Account()
    loans = records(a.read("loans?lang=zh-tw&type=active"), "loans", "loan")
    requests_ = records(a.read("requests?lang=zh-tw"), "requests", "holds")
    fines = records(a.read("fines?lang=zh-tw"), "fines", "fine")
    blocks = a.read("blocks_messages")
    data = {
        "loans": [loan_item(r) for r in loans],
        "requests": [{k: v for k, v in r.items() if not isinstance(v, (dict, list))} for r in requests_],
        "fines": [{k: v for k, v in r.items() if not isinstance(v, (dict, list))} for r in fines],
        "blocks": records(blocks, "blocksmessages", "blockmessage") if blocks else [],
    }
    emit(data, {"loans": len(data["loans"]), "requests": len(data["requests"]), "fines": len(data["fines"])}, human=lambda d, _m: console.print_json(data=d))


if __name__ == "__main__":
    app()
