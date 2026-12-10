#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright>=1.57", "keyring>=25"]
# ///
"""First-run setup for the NYCU MCP server: `npx -y @zyx1121/nycu init`.

Asks for the student ID, the portal password and the TOTP secret at the
terminal, stores them in the OS credential store (or a mode 600 file),
installs Chromium, tests one portal login and one E3 login, then prints
the MCP config for each client. `reset` removes everything it stored.

This script talks to a person at a terminal. It never prints a secret.
"""
from __future__ import annotations

import sys as _sys
from pathlib import Path as _Path

_sys.path[:] = [p for p in _sys.path if _Path(p).resolve() != _Path(__file__).resolve().parent]
_LIB = str(_Path(__file__).resolve().parent.parent / "lib")
if _LIB not in _sys.path:
    _sys.path.insert(0, _LIB)

import argparse
import getpass
import json
import os
import platform
import shutil
import subprocess
from urllib.parse import parse_qs, quote, urlparse

import _store  # noqa: E402
from _paths import config_path  # noqa: E402

PACKAGE = "@zyx1121/nycu"
SCRIPTS = _Path(__file__).resolve().parent


def say(text: str = "") -> None:
    print(text, flush=True)


def ask(prompt: str, secret: bool = False) -> str:
    try:
        return (getpass.getpass(prompt) if secret else input(prompt)).strip()
    except (EOFError, KeyboardInterrupt):
        say()
        raise SystemExit(1)


def normalize_totp(raw: str, account: str) -> str:
    """Return an otpauth://totp URI from a pasted URI or a bare base32 secret.

    Raises ValueError when the input is neither.
    """
    from _nycu_portal import totp

    raw = raw.strip()
    if raw.lower().startswith("otpauth-migration://"):
        raise ValueError("this is a Google Authenticator export link; use the portal's own QR code or secret key")
    if raw.lower().startswith("otpauth://"):
        uri = raw
        if not parse_qs(urlparse(uri).query).get("secret"):
            raise ValueError("the otpauth:// URI has no secret")
    else:
        key = raw.replace(" ", "").replace("-", "").upper()
        if not key:
            raise ValueError("empty secret")
        uri = f"otpauth://totp/NYCU:{quote(account)}?secret={key}&issuer=NYCU"
    try:
        totp(uri)
    except Exception as e:
        raise ValueError("the secret is not valid base32") from e
    return uri


def install_chromium() -> bool:
    say("Installing Chromium for the portal login (first time only)...")
    result = subprocess.run([_sys.executable, "-m", "playwright", "install", "chromium"], capture_output=True, text=True)
    if result.returncode != 0:
        say("  Chromium install failed:")
        say("  " + (result.stderr or result.stdout).strip()[-400:])
        return False
    return True


def test_portal() -> bool:
    import _nycu_portal as portal

    say("Testing the portal login (about 20 seconds)...")
    try:
        portal.token(force=True)
        portal.api("getUserStatus")
    except portal.PortalError as e:
        say(f"  Portal login failed: {e.message}")
        if e.hint:
            say(f"  Hint: {e.hint}")
        return False
    say("  Portal login works.")
    return True


def test_e3(account: str, password: str) -> bool:
    uv = shutil.which("uv")
    if not uv:
        say("  uv is not on PATH, so E3 was skipped.")
        return False
    say("Getting an E3 token with the same student ID and password...")
    env = {**os.environ, "NYCU_E3P_PASSWORD": password}
    result = subprocess.run([uv, "run", "--quiet", "--script", str(SCRIPTS / "e3p.py"), "login", "--username", account], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
    try:
        envelope = json.loads(result.stdout)
    except ValueError:
        envelope = {}
    if envelope.get("success"):
        say("  E3 works.")
        return True
    error = (envelope.get("error") or {}).get("message") or "no response"
    say(f"  E3 login failed: {error}. Run `npx -y {PACKAGE} login e3` to try other E3 credentials.")
    return False


def client_configs() -> str:
    server = {"command": "npx", "args": ["-y", PACKAGE]}
    desktop = {
        "Darwin": "~/Library/Application Support/Claude/claude_desktop_config.json",
        "Windows": "%APPDATA%\\Claude\\claude_desktop_config.json",
    }.get(platform.system(), "~/.config/Claude/claude_desktop_config.json")
    detected = []
    if shutil.which("claude"):
        detected.append("Claude Code")
    if shutil.which("codex"):
        detected.append("Codex")
    if shutil.which("code"):
        detected.append("VS Code")
    if shutil.which("cursor") or _Path("~/.cursor").expanduser().exists():
        detected.append("Cursor")
    if _Path(os.path.expandvars(desktop)).expanduser().parent.exists():
        detected.append("Claude Desktop")
    lines = [
        "Add the server to your client" + (f" (found: {', '.join(detected)})" if detected else "") + ":",
        "",
        "  Claude Code:     claude mcp add --scope user --transport stdio nycu -- npx -y " + PACKAGE,
        "  Codex:           codex mcp add nycu -- npx -y " + PACKAGE,
        "  Muse Code:       muse mcp add nycu --user -- npx -y " + PACKAGE,
        f"  Claude Desktop:  add to {desktop}:",
        "                   " + json.dumps({"mcpServers": {"nycu": server}}),
        "  Cursor:          add to ~/.cursor/mcp.json:",
        "                   " + json.dumps({"mcpServers": {"nycu": server}}),
        "  VS Code:         code --add-mcp '" + json.dumps({"name": "nycu", **server}) + "'",
        "",
        'Then start a new session and ask "Which E3 assignments are due this week?".',
    ]
    return "\n".join(lines)


def cmd_init(args: argparse.Namespace) -> int:
    say("NYCU MCP setup. Type the secrets here, in your terminal. Never paste them into a chat.")
    say()
    account = ask("Student ID: ")
    if not account:
        say("A student ID is required.")
        return 1
    password = ask("Portal password (hidden): ", secret=True)
    if not password:
        say("A password is required.")
        return 1
    say("TOTP: paste the otpauth:// URI from the QR code of your portal two-step verification,")
    say("      or the base32 secret in it.")
    while True:
        try:
            uri = normalize_totp(ask("TOTP URI or secret (hidden): ", secret=True), account)
            break
        except ValueError as e:
            say(f"  {e}. Try again, or press Ctrl+C to stop.")
    where = _store.put("portal", account, password)
    _store.put("totp", account, uri)
    say(f"Saved the student ID, password and TOTP secret to {where}.")
    if where == str(_store.file_path()):
        say("  No OS credential store was available, so the file has mode 600 and only you can read it.")

    if args.salary or ask("Also set up the salary system (salaryweb, its own password)? [y/N] ").lower() == "y":
        national_id = ask("National ID number (the salaryweb user name): ").upper()
        salary_password = ask("Salary system password (hidden): ", secret=True)
        if national_id and salary_password:
            _store.put("salaryweb", national_id, salary_password)
            say("  Saved. nycu_list_salary signs in once per call; salaryweb locks after 6 wrong passwords.")
    say()

    ok = install_chromium() and test_portal()
    e3 = test_e3(account, password)
    say()
    say(client_configs())
    say()
    if not ok:
        say("The portal test failed. Fix the hint above and run init again; the secrets stay saved until then.")
        return 1
    if not e3:
        say("The portal works; E3 tools need `login e3` first.")
    return 0


def cmd_login_e3(_args: argparse.Namespace) -> int:
    uv = shutil.which("uv")
    if not uv:
        say("uv is required: https://docs.astral.sh/uv/getting-started/installation/")
        return 1
    return subprocess.call([uv, "run", "--quiet", "--script", str(SCRIPTS / "e3p.py"), "login"])


def cmd_reset(args: argparse.Namespace) -> int:
    if not args.yes and ask("Remove the stored NYCU secrets and login tokens? [y/N] ").lower() != "y":
        say("Nothing removed.")
        return 0
    removed = _store.delete_all()
    for service in ("portal", "e3p"):
        p = config_path(service)
        if p.exists():
            p.unlink()
            removed.append(str(p))
    if removed:
        say("Removed:")
        for item in removed:
            say(f"  {item}")
    else:
        say("Nothing was stored.")
    say("Older Keychain items or kilo secrets store entries (kilo/nycu-*), if any, are untouched.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="nycu", description="First-run setup for the NYCU MCP server.")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="store your NYCU secrets, test a login and print the client config")
    init.add_argument("--salary", action="store_true", help="also set up the salary system without asking")
    init.set_defaults(run=cmd_init)
    login = sub.add_parser("login", help="log in to one service")
    login.add_argument("service", choices=["e3"])
    login.set_defaults(run=cmd_login_e3)
    reset = sub.add_parser("reset", help="remove the stored secrets and login tokens")
    reset.add_argument("--yes", action="store_true", help="do not ask first")
    reset.set_defaults(run=cmd_reset)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
