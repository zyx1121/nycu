#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""NYCU card office atoms (card.nycu.edu.tw, the card management system): my student cards, loss reports.

The portal relay lands on /sso_login/?data=<JWT>; its payload carries the
access token for the API. Every API call is a multipart POST whose `data`
field is an HS256 JWT of the parameters, signed with the key the site's own
front end ships in its public bundle, and every answer's `data` is a JWT too.

`report-loss` and `cancel-loss` preview unless --confirm. A loss report
blocks the card, so the preview spells out what is sent. Neither write has been sent for real.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import base64
import hashlib
import hmac
import json
import re
import time
import uuid
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request

import typer
from rich.console import Console

from _envelope import emit, fail  # noqa: E402
from _nycu_portal import PortalError, relay  # noqa: E402

app = typer.Typer(rich_markup_mode=None, no_args_is_help=True, add_completion=False, help="NYCU card office atoms.")
console = Console()

API = "https://card.nycu.edu.tw/api"
# Not a secret: the site's public front end bundle signs every request with it.
FRONT_KEY = b"44c8d16e754b064c9dc64d54bb87547b"
REASONS = {"lost": ("B", "遺失"), "damaged": ("A", "損壞")}
LOSS_STATUS = {0: "pending", 1: "reported", 2: "failed", 3: "ticket link failed"}
NO_REFUND_FORM = "this card has no stored-value purse"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def jwt_encode(payload: dict, key: bytes = FRONT_KEY) -> str:
    head = _b64(json.dumps({"typ": "JWT", "alg": "HS256"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())
    sig = hmac.new(key, f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(sig)}"


def jwt_payload(token: str) -> Any:
    """The payload of a JWT, unverified: the site signs its answers with the same public key."""
    try:
        part = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    except (IndexError, ValueError):
        return None


def split_address(addr: str) -> dict[str, str]:
    """'300新竹市東區大學路1001號' -> zip, city, district and the rest, as the form keeps them."""
    m = re.match(r"\s*(\d{3,6})?\s*(\S{2}[市縣])?(\S{1,3}?[區鄉鎮市])?(.*)", addr or "")
    zip_code, city, district, rest = (m.group(i) or "" for i in range(1, 5)) if m else ("", "", "", addr or "")
    return {"zip_code": zip_code, "city": city, "district": district, "addr": rest.strip()}


def mask(value: Optional[str], keep: int = 3) -> Optional[str]:
    if not value:
        return value
    return "*" * max(0, len(value) - keep) + value[-keep:]


class Card:
    def __init__(self) -> None:
        try:
            self.opener, _page, url = relay("card")
        except PortalError as e:
            fail(e.message, why=e.why, hint=e.hint)
        outer = jwt_payload(parse_qs(urlparse(url).query).get("data", [""])[0]) or {}
        self.token = ((outer.get("data") or {}) if isinstance(outer, dict) else {}).get("access_token")
        if not self.token:
            fail("card office sign-in failed", why="the relay gave no access token", hint="sign in at card.nycu.edu.tw once, then try again")

    def call(self, path: str, params: Optional[dict] = None) -> Any:
        boundary = "----nycu" + uuid.uuid4().hex
        body = jwt_encode({**(params or {}), "exp": int(time.time()) + 600})
        data = f'--{boundary}\r\nContent-Disposition: form-data; name="data"\r\n\r\n{body}\r\n--{boundary}--\r\n'.encode()
        req = Request(API + path, data=data, headers={"Authorization": "Bearer " + self.token, "User-Agent": "Mozilla/5.0",
                                                       "Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with self.opener.open(req, timeout=60) as r:
                answer = json.loads(r.read() or b"{}")
        except HTTPError as e:
            fail("the card office refused the request", why=f"{path}: HTTP {e.code}", hint="try again later")
        except (URLError, ValueError) as e:
            fail("the card office did not answer", why=f"{path}: {str(e)[:120]}", hint="try again later")
        if answer.get("res_code") != 200:
            fail("the card office refused the request", why=f"{path}: {answer.get('res_msg')}", hint="check the card with card_get_cards")
        inner = answer.get("data")
        if isinstance(inner, str) and inner.count(".") == 2:
            inner = (jwt_payload(inner) or {}).get("data")
        return {"data": inner, "message": answer.get("res_msg")}


def card_rows(cards: list[dict], types: dict[int, str], identities: dict[int, str]) -> list[dict[str, Any]]:
    return [{"serial_no": c.get("serial_no"), "card_no": c.get("oct_in"), "type": types.get(c.get("type_id"), c.get("type_id")),
             "identity": identities.get(c.get("identify_id"), c.get("identify_id")), "issued_at": c.get("run_at"),
             "stored_value": bool(c.get("loss")), "status": c.get("status")} for c in cards]


def loss_rows(rows: list[dict]) -> list[dict[str, Any]]:
    return [{"id": r.get("id"), "serial_no": r.get("serial_no"), "card_no": r.get("oct_in"), "reported_at": r.get("logout_at") or r.get("run_at"),
             "reason": r.get("logout_reason"), "status": LOSS_STATUS.get(r.get("report_status"), r.get("report_status")),
             "cancellable": r.get("report_status") == 0} for r in rows]


def lookup(c: Card, path: str, key: str, name: str) -> dict[int, str]:
    return {x.get(key): x.get(name) for x in (c.call(path)["data"] or []) if isinstance(x, dict)}


def read_cards(c: Card) -> list[dict[str, Any]]:
    return card_rows(c.call("/front/cgi_get_card_log")["data"] or [], lookup(c, "/front/cgi_get_type", "type_id", "type_name"),
                     lookup(c, "/front/cgi_get_identify", "identify_id", "identify_name"))


@app.callback()
def _main() -> None:
    """Keeps every command a subcommand."""


@app.command("cards", help="List my cards and my loss reports.")
def cards() -> None:
    c = Card()
    data = {"cards": read_cards(c), "loss_reports": loss_rows(c.call("/front/cgi_get_loss")["data"] or [])}
    emit(data, {"cards": len(data["cards"]), "loss_reports": len(data["loss_reports"])},
         human=lambda d, _m: [console.print(f"{x['serial_no']}  {x['type']}  {x['identity']}") for x in d["cards"]])


def loss_form(card: dict, people: dict, kind: str, email_notify: bool) -> dict[str, Any]:
    """The fields the site sends: the short form, or the refund form for a card with a purse."""
    code, reason = REASONS[kind]
    form: dict[str, Any] = {"oct_in": card["oct_in"], "serial_no": card["serial_no"], "logout_type": code, "logout_reason": reason}
    if not card.get("loss"):
        return form
    birth = (people.get("birth") or "")[:10]
    return {**form, "cname": people.get("cname"), "uid": people.get("uid"), "orgunit_pack": card.get("orgunit_pack") or people.get("orgunit_pack"),
            "email": people.get("email"), "tel": people.get("tel"), "birth": birth, "country": "TW",
            "refund_type": "2", "refund_bank_username": people.get("cname"), "batch_flag": "1", "batch_at": "", "email_notify": email_notify,
            **split_address(people.get("addr") or "")}


def full_address(form: dict) -> dict:
    """The site joins city, district and street into addr just before it sends."""
    if "city" in form:
        return {**form, "addr": f"{form['city']}{form['district']}{form['addr']}"}
    return form


@app.command("report-loss", help="Report a card lost or damaged (掛失). Previews unless --confirm.")
def report_loss(
    serial_no: str = typer.Option(..., "--serial", help="The card's serial_no from `cards`."),
    kind: str = typer.Option("lost", "--reason", help="lost or damaged."),
    confirm: bool = typer.Option(False, "--confirm", help="Send the report."),
) -> None:
    if kind not in REASONS:
        fail("invalid reason", why=f"got {kind!r}", hint="use lost or damaged")
    c = Card()
    raw = [x for x in (c.call("/front/cgi_get_card_log")["data"] or []) if x.get("serial_no") == serial_no]
    if not raw:
        fail("no such card", why=f"serial {serial_no!r} is not one of my cards", hint="take serial_no from card_get_cards")
    card = raw[0]
    people = (c.call("/front/cgi_get_people_detail")["data"] or {}) if card.get("loss") else {}
    web = ({x.get("key"): x.get("value") for x in (c.call("/config/cgi_get_web")["data"] or []) if isinstance(x, dict)}) if card.get("loss") else {}
    form = full_address(loss_form(card, people, kind, str(web.get("TICKET_SCHOOL_EMAIL_NOTIFY", "")).upper() == "TRUE"))
    blocked = [m for m, bad in (("the profile has no email", card.get("loss") and not form.get("email")),
                                ("the profile has no phone", card.get("loss") and not form.get("tel")),
                                ("the profile has no address", card.get("loss") and not form.get("city"))) if bad]
    data: dict[str, Any] = {
        "sent": False, "serial_no": serial_no, "card_no": card.get("oct_in"), "reason": REASONS[kind][1],
        "form": "loss and refund" if card.get("loss") else "loss",
        "refund": "the card office notifies you about the purse balance (refund by bank transfer is only on the website)" if card.get("loss") else NO_REFUND_FORM,
        "contact_sent": {"email": mask(form.get("email"), 12), "phone": mask(form.get("tel")), "address": (form.get("city") or "") + (form.get("district") or "")} if card.get("loss") else None,
        "blocked": blocked,
    }
    if not confirm or blocked:
        data["next"] = ("fix: " + "; ".join(blocked)) if blocked else ("call again with confirm=true to report it; the card office blocks the card, "
                                                                          "and only a report still pending can be cancelled with card_cancel_loss")
        emit(data, {"confirm": False})
        return
    answer = c.call("/front/cgi_update_loss", form)
    emit({**data, "sent": True, "message": answer["message"]}, {"confirm": True})


@app.command("cancel-loss", help="Cancel a loss report still pending (申請中). Previews unless --confirm.")
def cancel_loss(
    report_id: str = typer.Option(..., "--id", help="The loss report id from `cards`."),
    confirm: bool = typer.Option(False, "--confirm", help="Cancel it."),
) -> None:
    c = Card()
    rows = [r for r in (c.call("/front/cgi_get_loss")["data"] or []) if str(r.get("id")) == report_id]
    if not rows:
        fail("no such loss report", why=f"id {report_id!r} is not one of my reports", hint="take the id from card_get_cards")
    r = rows[0]
    blocked = [] if r.get("report_status") == 0 else [f"the report is {LOSS_STATUS.get(r.get('report_status'), r.get('report_status'))}; only a pending one can be cancelled"]
    data: dict[str, Any] = {"cancelled": False, "report": loss_rows([r])[0], "blocked": blocked}
    if not confirm or blocked:
        data["next"] = ("fix: " + "; ".join(blocked)) if blocked else "call again with confirm=true to cancel the loss report"
        emit(data, {"confirm": False})
        return
    answer = c.call("/front/cgi_delete_loss", {"oct_in": r.get("oct_in"), "serial_no": r.get("serial_no"), "cancel_id": r.get("id")})
    emit({**data, "cancelled": True, "message": answer["message"]}, {"confirm": True})


if __name__ == "__main__":
    app()
