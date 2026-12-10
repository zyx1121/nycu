"""Credential store that `nycu init` writes and the tools read.

Each secret is a (account, value) pair under one key: portal, totp,
salaryweb or national-id. The OS credential store holds them through
`keyring` (macOS Keychain, Windows Credential Manager, Linux Secret
Service). When no OS store works, they go to a mode 600 JSON file in the
NYCU config directory. NYCU_CREDENTIAL_STORE=file forces the file.

Values never reach a log line or an error message from this module.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional
from urllib.parse import quote

KEYRING_SERVICE = "nycu"
KEYS = ("portal", "totp", "salaryweb", "national-id")

# The older per-secret names, still used by the Keychain items and the
# kilo secrets store that existed before `nycu init`.
LEGACY_NAMES = {
    "kilo/nycu-portal": "portal",
    "kilo/nycu-totp": "totp",
    "kilo/nycu-salaryweb": "salaryweb",
    "kilo/national-id": "national-id",
}


def file_path(env=None) -> Path:
    env = os.environ if env is None else env
    root = Path(env.get("XDG_CONFIG_HOME") or "~/.config").expanduser()
    return root / "nycu" / "credentials.json"


def _file_only() -> bool:
    return os.environ.get("NYCU_CREDENTIAL_STORE", "").strip().lower() == "file"


def _keyring():
    """The usable OS keyring module, or None (no backend, or file forced)."""
    if _file_only():
        return None
    try:
        import keyring
        from keyring.backends import fail

        if isinstance(keyring.get_keyring(), fail.Keyring):
            return None
        return keyring
    except Exception:
        return None


def _read_file() -> dict:
    p = file_path()
    try:
        data = json.loads(p.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_file(data: dict) -> None:
    p = file_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    p.chmod(0o600)


def get(key: str) -> Optional[tuple[str, str]]:
    """Return (account, value) for key, or None when nothing is stored."""
    kr = _keyring()
    if kr is not None:
        try:
            raw = kr.get_password(KEYRING_SERVICE, key)
        except Exception:
            raw = None
        if raw:
            try:
                entry = json.loads(raw)
                return str(entry.get("account") or ""), str(entry["value"])
            except (ValueError, KeyError, TypeError, AttributeError):
                return None
    entry = _read_file().get(key)
    if isinstance(entry, dict) and entry.get("value"):
        return str(entry.get("account") or ""), str(entry["value"])
    return from_env(key)


def from_env(key: str, env=None) -> Optional[tuple[str, str]]:
    """Return (account, value) for key from NYCU_* environment variables, or None."""
    env = os.environ if env is None else env

    def var(name: str) -> str:
        return (env.get(name) or "").strip()

    student, national = var("NYCU_STUDENT_ID"), var("NYCU_NATIONAL_ID").upper()
    if key == "portal" and student and var("NYCU_PASSWORD"):
        return student, var("NYCU_PASSWORD")
    if key == "totp" and student and var("NYCU_TOTP"):
        raw = var("NYCU_TOTP")
        if raw.lower().startswith("otpauth://"):
            return student, raw
        secret = raw.replace(" ", "").replace("-", "").upper()
        return student, f"otpauth://totp/NYCU:{quote(student)}?secret={secret}&issuer=NYCU"
    if key == "salaryweb" and national and var("NYCU_SALARY_PASSWORD"):
        return national, var("NYCU_SALARY_PASSWORD")
    if key == "national-id" and national:
        return national, national
    return None


def put(key: str, account: str, value: str) -> str:
    """Store one secret and return where it went: 'keyring:<backend>' or the file path."""
    payload = {"account": account, "value": value}
    kr = _keyring()
    if kr is not None:
        try:
            kr.set_password(KEYRING_SERVICE, key, json.dumps(payload))
            return f"keyring:{type(kr.get_keyring()).__name__}"
        except Exception:
            pass
    data = _read_file()
    data[key] = payload
    _write_file(data)
    return str(file_path())


def delete_all() -> list[str]:
    """Remove every stored secret; return a description of what was removed."""
    removed = []
    kr = _keyring()
    if kr is not None:
        for key in KEYS:
            try:
                kr.delete_password(KEYRING_SERVICE, key)
                removed.append(f"keyring {KEYRING_SERVICE}/{key}")
            except Exception:
                pass
    p = file_path()
    if p.exists():
        p.unlink()
        removed.append(str(p))
    return removed
