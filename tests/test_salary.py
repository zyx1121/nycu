#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "pypdf>=5"]
# ///
"""Offline self-check for scripts/salary.py's parsing. No network and no login; all values are made up."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("salary", ROOT / "scripts" / "salary.py")
salary = importlib.util.module_from_spec(spec)
sys.modules["salary"] = salary
spec.loader.exec_module(salary)  # type: ignore[union-attr]

failures: list[str] = []
total = 0


def check(name: str, condition: bool) -> None:
    global total
    total += 1
    print(f"[{'ok' if condition else 'FAIL'}] {name}")
    if not condition:
        failures.append(name)


check("roc dot date", salary.from_roc_dot("115.09.15") == "2026-09-15")
check("bad roc dot date is None", salary.from_roc_dot("115.13.01") is None and salary.from_roc_dot("入帳日期") is None)
check("pay type and income code", salary.split_kind("講座鐘點費 {50}") == ("講座鐘點費", "50"))
check("pay type without code", salary.split_kind("出差旅費") == ("出差旅費", None))

ROWS = [
    ["入帳日期", "明細列印", "備 註", "應支金額", "應扣金額", "實支金額", "傳票號碼", "職員編號", "姓名", "銀行別", "類別"],
    ["115.10.15", "講座鐘點費 {50}", "11509月 115W000001", "3,000", "0", "3,000", "W300001", "A123456789", "王小明", "郵局", "發放"],
    ["115.09.15", "出差旅費", "08-08月 115R000001 研究計畫", "12,345", "45", "12,300", "R200001", "0001", "王小明", "郵局", "發放"],
    ["1"],
]
items = salary.parse_rows(ROWS)
check("header and pager rows are skipped", len(items) == 2)
check("lecture fee amounts", items[0]["kind"] == "講座鐘點費" and items[0]["income_code"] == "50" and items[0]["net"] == 3000)
check("travel deductions", items[1]["gross"] == 12345 and items[1]["deductions"] == 45 and items[1]["net"] == 12300)
dumped = json.dumps(items, ensure_ascii=False)
check("no ID number or name in the output", "A123456789" not in dumped and "王小明" not in dumped)

SLIP = """  出差旅費
教職員生商編號 :  A123456789
  姓名全銜:  王小明  匯入銀行:  郵局
  入帳日期:  115年09月15日  008XXXXXX81234匯入帳號:
  項目名稱  應發金額  扣項名稱  應扣金額
  08-08月 115R000001 研究  12,345  匯費  45
  計畫出差
  應發合計:  12,345應扣合計:  45
  實發金額:  12,300
"""
slip = salary.parse_detail(SLIP)
check("account last 4 only", slip["account_last4"] == "1234")
check("pay line joins its wrapped name", slip["lines"][0] == {"type": "pay", "name": "08-08月 115R000001 研究計畫出差", "amount": 12345})
check("deduction line", slip["lines"][1] == {"type": "deduction", "name": "匯費", "amount": 45})
check("slip without a body gives no lines", salary.parse_detail("nothing here") == {"account_last4": None, "lines": []})
check("mask hides ID numbers and account numbers", salary.mask("A123456789 帳號 00812345678901 pw", "pw") == "<id> 帳號 *8901 <pw>")
check("mask keeps ROC dates and budget codes", salary.mask("餐費：1150708研究討論會議 115W020542") == "餐費：1150708研究討論會議 115W020542")

print(f"\n{total - len(failures)}/{total} passed")
sys.exit(1 if failures else 0)
