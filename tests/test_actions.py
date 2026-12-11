#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25"]
# ///
"""Offline self-check for the student action scripts: leave writes, mail, tuition, E3 warnings.

No network and no login. Every fixture is made up. The gate tests run the
write commands against a fake opener that records every request, and check
that nothing reaches the submit endpoints without confirm.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import importlib.util
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


leave, mail, tuition, e3web = load("leave"), load("mail"), load("tuition"), load("e3web")
failures: list[str] = []
total = 0


def check(name: str, condition: bool) -> None:
    global total
    total += 1
    print(f"[{'ok' if condition else 'FAIL'}] {name}")
    if not condition:
        failures.append(name)


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, url: str):
        super().__init__(body)
        self.url = url
        self.headers = {"Content-Type": "text/html"}

    def geturl(self) -> str:
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    """Answers by URL path and records every request."""

    def __init__(self, routes: dict[str, bytes]):
        self.routes = routes
        self.calls: list[tuple[str, str]] = []

    def open(self, req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        self.calls.append((req.get_method() if hasattr(req, "get_method") else "GET", url))
        for key, body in self.routes.items():
            if key in url:
                return FakeResponse(body, url)
        return FakeResponse(b"", url)


def run(fn, **kwargs) -> tuple[dict, int]:
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out):
        try:
            fn(**kwargs)
        except SystemExit as e:
            code = int(e.code or 0)
    return json.loads(out.getvalue().strip().splitlines()[-1]), code


# ── leave: parsers ──
FORM = """<table><tr><td>姓名</td><td>Test Student</td><td>學號</td><td>000000000</td></tr>
<tr><td>系所班級</td><td>Test Dept</td><td>連絡電話</td><td>0900000000</td></tr>
<tr><td>請假類別</td><td>&nbsp;病假(Sick leave)</td></tr>
<tr><td>事由</td><td>&nbsp;sample reason</td><td>請假日期</td><td>&nbsp;2026/01/05 &nbsp;~ 2026/01/06 &nbsp;共計&nbsp;2 日</td></tr>
<tr><td>證明或參考文件</td><td><a href="https://stuoffcourse.nycu.edu.tw/upload/x">note.pdf</a></td></tr></table>
<div>任課老師簽核結果</div><table><tr><td>老師</td><td>課程名稱</td><td>課號 / 課程時間</td><td>是否同意</td><td>備註</td></tr>
<tr><td>Teacher One</td><td>Sample Course</td><td>500001 / M56</td><td>同意</td><td>&nbsp;</td></tr>
<tr><td>Head One</td><td>系主任</td><td>&nbsp;</td><td>待簽核</td><td>&nbsp;</td></tr></table>"""
f = leave.parse_form(FORM, "20260101001")
check("leave form: fields", f["type"] == "病假(Sick leave)" and f["reason"] == "sample reason" and f["from"] == "2026-01-05" and f["to"] == "2026-01-06" and f["days"] == 2.0)
check("leave form: attachment names", f["files"] == ["note.pdf"])
check("leave form: sign-off steps", [s["result"] for s in f["sign_off"]] == ["同意", "待簽核"] and f["sign_off"][0]["signer"] == "Teacher One")
check("leave form: drops student id, name and phone", "000000000" not in str(f) and "Test Student" not in str(f) and "0900000000" not in str(f))

FLOW = {
    "hasNullTea": False, "totalDay": 9, "depBoss": "Head One", "stuBoss": "Dean One", "err": [],
    "oneTeaCourse": {
        "K1": {"teaId": "T1", "teaName": "Teacher One", "no": "500001", "courseName": "Sample Course", "SignFlag": "true", "mainTea": "1", "hasTeaInfo": "true"},
        "K2": {"teaId": "T2", "teaName": "Teacher Two", "no": "500002", "courseName": "No Sign", "SignFlag": "false", "mainTea": "1", "hasTeaInfo": "true"},
    },
    "mulTeaCourse": None,
}
p = leave.parse_flow(FLOW)
check("leave flow: courses", [c["course_no"] for c in p["courses"]] == ["500001", "500002"])
check("leave flow: checkbox value", p["courses"][0]["value"] == "500001_T1_Sample Course")
check("leave flow: teacher who does not sign is not selectable", p["courses"][1]["selectable"] is False and p["courses"][0]["selectable"] is True)
check("leave flow: over 7 days adds the dean", len(p["approvers"]) == 3 and p["can_submit"] is True)
check("leave flow: no department head blocks", leave.parse_flow({**FLOW, "depBoss": ""})["can_submit"] is False)

fields = leave.build_submission(dt.date(2026, 1, 5), dt.date(2026, 1, 6), "B", "r", "0900000000", ["500001_T1_Sample Course"])
check("leave submission: browser field names", [k for k, _ in fields] == ["phone", "fromDate", "toDate", "type", "reason", "checked[]", "apply"])
check("leave submission: dates as the datepicker writes them", dict(fields)["fromDate"] == "2026/01/05")
mental = leave.build_submission(dt.date(2026, 1, 5), dt.date(2026, 1, 5), "M", "r", "1", [], {"exam": True, "concern": 2, "reasons": ["學業壓力"]})
check("leave submission: mental health fields", ("istesttime", "true") in mental and ("concern", "2") in mental and ("mental_reason[]", "學業壓力") in mental)
body, ctype = leave.multipart([("reason", "測試")], [("upload[]", "a.pdf", b"%PDF")])
check("leave multipart: boundary and utf-8", ctype.startswith("multipart/form-data; boundary=") and "測試".encode() in body and b'filename="a.pdf"' in body)
try:
    leave.check_dates(dt.date(2026, 1, 1), dt.date(2026, 1, 2), today=dt.date(2026, 1, 20))
    check("leave dates: older than 7 days rejected", False)
except SystemExit:
    check("leave dates: older than 7 days rejected", True)

# ── leave: confirm gate ──
PENDING = """<table><tr><th>請假單號</th><th>學號</th><th>姓名</th><th>請假類別</th><th>事由</th><th>請假日期</th><th>檢視</th></tr>
<tr><td>20260101009</td><td>000000000</td><td>Test Student</td><td>事假(Personal leave)</td><td>r</td><td>2026/01/05 ~ 2026/01/05</td><td>檢視</td></tr></table>"""
fake = FakeOpener({"get_flow.php": json.dumps(FLOW).encode(), "form_list.php?t=3": PENDING.encode()})
leave.relay = lambda _direct: (fake, "", "")
today = dt.date.today().isoformat()
args = dict(start=today, end=today, kind="sick", reason="r", phone="0900000000", course=["500001"], attach=[], exam=False, concern=1, mental_reason=[])
out, code = run(leave.apply, **args, confirm=False)
check("leave apply: preview succeeds", code == 0 and out["data"]["submitted"] is False and out["metadata"]["confirm"] is False)
check("leave apply: preview never posts submit.php", not any("submit.php" in u for _, u in fake.calls))
check("leave apply: preview picks the course", [c["course_no"] for c in out["data"]["picked_courses"]] == ["500001"])
fake.calls.clear()
out, code = run(leave.apply, **{**args, "reason": ""}, confirm=True)
check("leave apply: missing reason blocks even with confirm", out["data"]["submitted"] is False and "reason" in out["data"]["missing"] and not any("submit.php" in u for _, u in fake.calls))
out, code = run(leave.apply, **{**args, "course": ["500002"]}, confirm=True)
check("leave apply: a course whose teacher does not sign fails", code == 1 and not any("submit.php" in u for _, u in fake.calls))
fake.calls.clear()
out, code = run(leave.apply, **args, confirm=True)
check("leave apply: confirm posts submit.php once", sum("submit.php" in u for _, u in fake.calls) == 1)

fake.calls.clear()
out, code = run(leave.withdraw, form_id="20260101009", confirm=False)
check("leave withdraw: preview shows the pending form", code == 0 and out["data"]["withdrawn"] is False and out["data"]["form"]["form_id"] == "20260101009")
check("leave withdraw: preview never calls cancel_form.php", not any("cancel_form.php" in u for _, u in fake.calls))
out, code = run(leave.withdraw, form_id="20260101001", confirm=True)
check("leave withdraw: a form that is not pending is refused", code == 1 and not any("cancel_form.php" in u for _, u in fake.calls))
out, code = run(leave.withdraw, form_id="20260101009", confirm=True)
check("leave withdraw: confirm calls cancel_form.php with the id", any(u.endswith("cancel_form.php?s=20260101009") for _, u in fake.calls))

# ── mail ──
MAIL = """<table><tr><td>編號(Serial Number)</td><td>日期(Date)</td><td>收件者(Recipient)</td><td>單位名稱(Division of Sender)</td>
<td>郵件號碼(Letter Item Number)</td><td>備註(Remarks)</td><td>領取地Claim by (Bring Your ID)</td></tr>
<tr><td>12</td><td>2026/1/5</td><td>Test Student</td><td>Sample Office</td><td>000001</td><td></td><td>文書組</td></tr>
<tr><td>13</td><td>2026/2/10</td><td>Test Student</td><td>Sample Dept</td><td>000002</td><td>包裹</td><td>系辦</td></tr></table>"""
m = mail.parse_letters(MAIL)
check("mail: two letters newest first", [x["date"] for x in m] == ["2026-02-10", "2026-01-05"])
check("mail: fields", m[0]["sender_unit"] == "Sample Dept" and m[0]["pickup"] == "系辦" and m[0]["note"] == "包裹" and m[1]["note"] is None)
check("mail: empty result", mail.parse_letters("<center></center>") == [])

# ── tuition ──
BILLS = """<table><tr><td>學院_系所</td><td>繳費單</td><td>繳費單說明</td><td>繳費證明</td></tr>
<tr><td>Dept</td><td></td><td></td><td><a href=../student/std?annual=114&term=2&type=mcs&dep=0001 target=mainFrame>114下學期學雜費繳費證明</a></td></tr>
<tr><td>Dept</td><td><a href=../student/mcspage?annual=115&term=1&cashiertype=mcs&dep=0001 target=mainFrame>115上學期學雜費繳費單</a></td>
<td><a href=../student/paydescription?annual=115&term=1&type=1 target=mainFrame>115上學期學雜費繳費單說明</a></td><td></td></tr></table>"""
b = tuition.parse_bills(BILLS)
check("tuition: three documents", len(b) == 3)
check("tuition: newest semester first, bill before notes", [(x["semester"], x["kind"]) for x in b] == [("1151", "bill"), ("1151", "payment_notes"), ("1142", "receipt")])
check("tuition: ids and urls", b[2]["id"] == "receipt:1142:mcs:0001" and b[2]["url"] == "https://tuition.nycu.edu.tw/student/std?annual=114&term=2&type=mcs&dep=0001" and b[2]["format"] == "pdf")

# ── E3 warnings ──
NONE = '<section id="region-main"><div role="main"><ul class="nav nav-tabs"><li><a class="nav-link active">說明</a></li></ul></div></section>'
w = e3web.parse_warnings(NONE)
check("e3 warnings: none", w["warnings"] == [] and w["tabs"] == ["說明"])
SOME = '<section id="region-main"><table><tr><th>課程</th><th>教師</th><th>預警原因</th></tr><tr><td>Sample Course</td><td>Teacher One</td><td>缺課</td></tr></table></section>'
check("e3 warnings: rows keyed by header", e3web.parse_warnings(SOME)["warnings"] == [{"課程": "Sample Course", "教師": "Teacher One", "預警原因": "缺課"}])

print(f"\n{total - len(failures)}/{total} passed")
sys.exit(1 if failures else 0)
