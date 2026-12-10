"""Small HTML helpers for the server-rendered NYCU pages (ASP.NET, PHP).

Regex based on purpose: the pages are simple tables, and a parser
dependency would slow every uv cold start.
"""
from __future__ import annotations

import html as _html
import re

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
_DROP = re.compile(r"(?is)<(script|style)\b.*?</\1>")


def text(fragment: str) -> str:
    """Visible text of an HTML fragment, whitespace collapsed."""
    return _SPACE.sub(" ", _html.unescape(_TAG.sub(" ", _DROP.sub(" ", fragment)))).strip()


def table(page: str, table_id: str) -> str:
    """The HTML of the table with this id, or "" when absent."""
    m = re.search(rf'(?is)<table[^>]*\bid="{re.escape(table_id)}"[^>]*>(.*?)</table>', page)
    return m.group(1) if m else ""


def rows(fragment: str) -> list[list[str]]:
    """Each <tr> as its cell texts; rows without cells are skipped."""
    out = []
    for tr in re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr>", fragment):
        cells = [text(c) for c in re.findall(r"(?is)<t[dh]\b[^>]*>(.*?)</t[dh]>", tr)]
        if cells:
            out.append(cells)
    return out


def hidden_fields(page: str) -> dict[str, str]:
    """Hidden inputs of a form page (ASP.NET view state and friends)."""
    fields = {}
    for tag in re.findall(r"(?i)<input\b[^>]*>", page):
        if not re.search(r'(?i)type="hidden"', tag):
            continue
        name = re.search(r'(?i)\bname="([^"]+)"', tag)
        value = re.search(r'(?i)\bvalue="([^"]*)"', tag)
        if name:
            fields[name.group(1)] = _html.unescape(value.group(1)) if value else ""
    return fields


def number(value: str):
    """A float from a cell like "12.00", or None for blanks and dashes."""
    value = (value or "").strip()
    try:
        return float(value)
    except ValueError:
        return None
