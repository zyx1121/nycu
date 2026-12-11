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
import http.client
import datetime as dt
import importlib.util
from urllib.error import URLError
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


leave, mail, tuition, e3web, cos, library = load("leave"), load("mail"), load("tuition"), load("e3web"), load("cos"), load("library")
policyhub = load("policyhub")
classroom, saoffice, eportfolio = load("classroom"), load("saoffice"), load("eportfolio")
card = load("card")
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


class FlakyOpener(FakeOpener):
    """Records every request and raises on the nth request whose URL contains fail_on."""

    def __init__(self, routes, fail_on, exc, nth=1, on_read=False):
        super().__init__(routes)
        self.fail_on, self.exc, self.nth, self.on_read, self.seen = fail_on, exc, nth, on_read, 0

    def open(self, req, timeout=None):
        resp = super().open(req, timeout)
        if self.fail_on in (req.full_url if hasattr(req, "full_url") else str(req)):
            self.seen += 1
            if self.seen == self.nth:
                if not self.on_read:
                    raise self.exc
                exc = self.exc

                def broken_read(*_a):
                    raise exc
                resp.read = broken_read
        return resp


good = fake


def flaky_apply(fail_on, exc, nth=1, on_read=False):
    opener = FlakyOpener(good.routes, fail_on, exc, nth, on_read)
    leave.relay = lambda _direct: (opener, "", "")
    out, code = run(leave.apply, **args, confirm=True)
    return out, code, sum("submit.php" in u for _, u in opener.calls)


def unknown(out, code):
    return code == 1 and "may or may not" in json.dumps(out) and "leave_list_forms" in json.dumps(out)


out, code, posts = flaky_apply("submit.php", TimeoutError("timed out"))
check("leave apply: a timeout on submit.php reports an unknown outcome", unknown(out, code) and posts == 1)
out, code, posts = flaky_apply("submit.php", http.client.IncompleteRead(b"partial"), on_read=True)
check("leave apply: IncompleteRead on the submit reply reports an unknown outcome", unknown(out, code) and posts == 1)
out, code, posts = flaky_apply("form_list.php", URLError("down"), nth=2)
check("leave apply: the list fetch after the POST failing reports an unknown outcome", unknown(out, code) and posts == 1)
out, code, posts = flaky_apply("form_list.php", http.client.BadStatusLine("x"), nth=2)
check("leave apply: an HTTPException on the list after the POST reports an unknown outcome", unknown(out, code) and posts == 1)
out, code, posts = flaky_apply("form_list.php", URLError("down"))
check("leave apply: offline before the POST says to retry and never posts", code == 1 and "did not answer" in json.dumps(out) and posts == 0)
leave.relay = lambda _direct: (good, "", "")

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
import tempfile as _tempfile
with _tempfile.TemporaryDirectory() as _d:
    _first = tuition._write_new(tuition._target(Path(_d), "r.pdf"), b"one")
    _second = tuition._write_new(tuition._target(Path(_d), "r.pdf"), b"two")
    check("tuition: a second download keeps the first", _first.read_bytes() == b"one" and _second.name == "r (1).pdf" and _second.read_bytes() == b"two")
    check("tuition: saved for the owner only", (_first.stat().st_mode & 0o777) == 0o600)

# ── E3 warnings ──
NONE = '<section id="region-main"><div role="main"><ul class="nav nav-tabs"><li><a class="nav-link active">說明</a></li></ul></div></section>'
w = e3web.parse_warnings(NONE)
check("e3 warnings: none", w["warnings"] == [] and w["tabs"] == ["說明"])
SOME = '<section id="region-main"><table><tr><th>課程</th><th>教師</th><th>預警原因</th></tr><tr><td>Sample Course</td><td>Teacher One</td><td>缺課</td></tr></table></section>'
check("e3 warnings: rows keyed by header", e3web.parse_warnings(SOME)["warnings"] == [{"課程": "Sample Course", "教師": "Teacher One", "預警原因": "缺課"}])

# ── E3 mail ──
LIST = """<div class="mail_list"><div class="mail_item mail_unread r1"><span class="mail_flags"></span><a href="https://e3p.nycu.edu.tw/local/dcpcmail/view.php?t=inbox&amp;m=101&amp;offset=0" class="mail_link"><span class="mail_users">Dept / Teacher One</span><span class="mail_summary"><span class="mail_label mail_course">1151.500001</span><span class="mail_group_labels"></span>Sample notice</span><span class="mail_date" title="2026年12月2日,23:01">12月 2日</span></a></div>
<div class="mail_item r0"><a href="https://e3p.nycu.edu.tw/local/dcpcmail/view.php?t=inbox&amp;m=102&amp;offset=0" class="mail_link"><span class="mail_users">Teacher Two</span><span class="mail_summary"><span class="mail_label mail_course">1141.500002</span><span class="mail_group_labels"></span>Old one</span><span class="mail_date" title="2026年1月3日,08:05">1月 3日</span></a></div></div>"""
ml = e3web.parse_mail_list(LIST, "inbox")
check("e3 mail list: ids, subjects, unread", [(m["id"], m["subject"], m["unread"]) for m in ml] == [("101", "Sample notice", True), ("102", "Old one", False)])
check("e3 mail list: course and iso time", ml[0]["course"] == "1151.500001" and ml[1]["date"] == "2026-01-03T08:05:00+08:00")
VIEW = """<div class="mail_view"><div class="mail_subject"><h3 class="">Hello</h3></div><div class="mail_info"><a class="user_from" href="#">Teacher One</a><span class="mail_date" title="">2026年09月24日,22:29</span>
<div class="mail_recipients"><div><span class="mail_role">收件人</span><a href="#">Student A</a> <a href="#">Student B</a></div></div></div>
<div class="mail_body"><div class="mail_content"><p>line one</p><p>line two</p><a href="https://e3p.nycu.edu.tw/pluginfile.php/1/x/notes.pdf">notes.pdf</a></div><div id="local_dcpcmail_form_new_label"></div></div></div>"""
mv = e3web.parse_mail(VIEW, "101")
check("e3 mail view: fields", mv["subject"] == "Hello" and mv["from"] == "Teacher One" and mv["date"] == "2026-09-24T22:29:00+08:00")
check("e3 mail view: recipients and body", mv["recipients"] == {"收件人": ["Student A", "Student B"]} and "line one" in mv["body"] and "line two" in mv["body"])
check("e3 mail view: attachments", mv["attachments"] == [{"name": "notes.pdf", "url": "https://e3p.nycu.edu.tw/pluginfile.php/1/x/notes.pdf"}])

# ── library ──
DOCS = {"docs": [{"pnx": {"display": {"title": ["Sample Book "], "creator": ["Author, One$$QAuthor"], "creationdate": ["2020"], "type": ["book"], "publisher": ["Pub"]},
                          "control": {"recordid": ["alma1"]}, "addata": {"isbn": ["9780000000000"]}},
                  "delivery": {"displayedAvailability": None, "bestlocation": {"availabilityStatus": "available", "mainLocation": "Main", "subLocation": "Stacks", "callNumber": "Q1"}, "deliveryCategory": ["Alma-P"]}}]}
lb = library.parse_docs(DOCS)[0]
check("library: hit fields", lb["title"] == "Sample Book" and lb["authors"] == ["Author, One"] and lb["isbn"] == "9780000000000" and lb["year"] == "2020")
check("library: shelf and availability", lb["availability"] == "available" and lb["location"] == "Main Stacks Q1" and lb["online"] is False and "alma1" in lb["url"])
check("library: nested account records", library.records({"data": {"loans": {"loan": [{"title": "x"}]}}}, "loans", "loan") == [{"title": "x"}])

# ── policyhub ──
class NoHub:
    def __init__(self):
        raise AssertionError("preview must not sign in")


real_hub = policyhub.Hub
policyhub.Hub = NoHub
out, code = run(policyhub.submit, subject="s", description="d", attach=[], confirm=False)
check("policyhub submit: preview never signs in or sends", code == 0 and out["data"]["sent"] is False)
out, code = run(policyhub.submit, subject=" ", description="d", attach=[], confirm=True)
check("policyhub submit: empty subject blocks confirm", code == 0 and out["data"]["sent"] is False and out["data"]["blocked"] == ["subject is empty"])
out, code = run(policyhub.submit, subject="s", description="d", attach=["/nonexistent/x.pdf"], confirm=True)
check("policyhub submit: missing attachment fails before sign-in", code != 0)
import tempfile
with tempfile.TemporaryDirectory() as td:
    bad = Path(td) / "run.exe"
    bad.write_bytes(b"x")
    empty = Path(td) / "e.pdf"
    empty.write_bytes(b"")
    big = Path(td) / "big.pdf"
    big.write_bytes(b"x" * (policyhub.MAX_ATTACHMENT_BYTES + 1))
    out, code = run(policyhub.submit, subject="s", description="d", attach=[str(bad), str(empty), str(big)], confirm=True)
    check("policyhub submit: bad type, empty and oversize attachments block before create", code == 0 and out["data"]["sent"] is False and len(out["data"]["blocked"]) == 3)

    locked = Path(td) / "locked.pdf"
    locked.write_bytes(b"x")
    locked.chmod(0)
    try:
        locked.open("rb").close()
        readable = True
    except OSError:
        readable = False
    if not readable:  # root can read anything, so this only runs as a normal user
        out, code = run(policyhub.submit, subject="s", description="d", attach=[str(locked)], confirm=True)
        check("policyhub submit: unreadable attachment blocks before create", code == 0 and out["data"]["sent"] is False and "cannot read" in out["data"]["blocked"][0])

    good1, good2 = Path(td) / "a.pdf", Path(td) / "b.pdf"
    good1.write_bytes(b"x")
    good2.write_bytes(b"y")
    calls: list[str] = []

    class FlakyHub:
        def call(self, path, body=None, raw=None, soft=False, timeout=60):
            calls.append(path)
            if path == "/api/suggestions":
                return {"uid": "u-123"}
            if len(calls) == 2:
                raise policyhub.CallError("policyhub refused the request", "HTTP 413")
            return None

    policyhub.Hub = FlakyHub
    out, code = run(policyhub.submit, subject="s", description="d", attach=[str(good1), str(good2)], confirm=True)
    res = out["data"].get("attachment_results") or []
    check("policyhub submit: failed upload still reports sent and uid, and goes on", code == 0 and out["data"]["sent"] is True and out["data"]["uid"] == "u-123"
          and [r["uploaded"] for r in res] == [False, True] and "do NOT send it again" in out["data"]["next"] and calls.count("/api/suggestions") == 1)

    # A slow upload uses up the time budget: the rest are not tried, and the uid is still emitted before the MCP kill.
    now = [0.0]
    timeouts: list[float] = []

    class SlowHub:
        def call(self, path, body=None, raw=None, soft=False, timeout=60):
            timeouts.append(timeout)
            if path == "/api/suggestions":
                now[0] += 10
                return {"uid": "u-9"}
            now[0] += timeout
            raise policyhub.CallError("policyhub did not answer", "timed out")

    policyhub.Hub, real_clock, policyhub.clock = SlowHub, policyhub.clock, lambda: now[0]
    out, code = run(policyhub.submit, subject="s", description="d", attach=[str(good1), str(good2), str(good1)], confirm=True)
    res = out["data"].get("attachment_results") or []
    check("policyhub submit: time budget stops uploads and still reports the uid", code == 0 and out["data"]["uid"] == "u-9" and now[0] <= policyhub.SUBMIT_BUDGET_S
          and timeouts == [60, 60, 30] and [r["uploaded"] for r in res] == [False, False, False] and res[2]["why"] == "not tried: time budget used up")
    policyhub.clock = real_clock

    # The real Hub.call maps an http.client.HTTPException (truncated upload response) to a per-file failure.
    import http.client

    class BrokenOpener:
        def open(self, req, timeout=None):
            if req.full_url.endswith("/api/suggestions"):
                return contextlib.nullcontext(io.BytesIO(b'{"data": {"uid": "u-7"}}'))
            raise http.client.IncompleteRead(b"")

    class RealCallHub(real_hub):
        def __init__(self):
            self.opener = BrokenOpener()

    policyhub.Hub = RealCallHub
    out, code = run(policyhub.submit, subject="s", description="d", attach=[str(good1)], confirm=True)
    res = out["data"].get("attachment_results") or []
    check("policyhub submit: IncompleteRead on upload keeps the uid", code == 0 and out["data"]["uid"] == "u-7" and res and res[0]["uploaded"] is False)
policyhub.Hub = real_hub

# ── campus life ──
rooms = classroom.room_rows([{"rid": "r2", "name": "B2", "resourceLocation": {"name": "Hall B"}}, {"rid": "r1", "name": "A1", "resourceLocation": {"name": "Hall A"}, "rentalPrice": 0}])
check("classroom: rooms sorted by building", [r["room"] for r in rooms] == ["A1", "B2"] and rooms[0]["building"] == "Hall A")
score = saoffice.score_rows([{"id": 1, "year": 114, "semester": 1, "stdCode": "x", "studentName": "x", "score": 85, "records": [{"id": 9, "reason": "r", "studentName": "x"}]}])
check("saoffice: conduct drops identity fields", score == [{"year": 114, "semester": 1, "score": 85, "records": [{"reason": "r"}]}])
win = saoffice.window_rows({"tuitionWaiver": [{"name": "1", "startDate": "a", "endDate": "b", "system": "tuition_waiver"}], "livingGrant": []})
check("saoffice: aid windows", win == [{"kind": "tuition_waiver", "label": "學雜費減免", "name": "1", "start": "a", "end": "b", "system": "tuition_waiver"}])
terms = eportfolio.term_rows([{"trm_year": "0", "trm_term": "0", "trm_gcredit": "30", "trm_ascore_gpa": "4"}, {"trm_year": "114", "trm_term": "1", "trm_gcredit": "9", "trm_ascore_gpa": "4"}])
check("eportfolio: total row is flagged", terms[0]["total"] is True and terms[0]["year"] is None and terms[1]["year"] == "114")
for bad in (("2026-13-40", "10:00", "11:00"), ("2026-12-14", "25:00", "26:00"), ("2026-12-14", "11:00", "10:00")):
    out, code = run(classroom.check_slot, day=bad[0], start=bad[1], end=bad[2])
    check(f"classroom: bad slot {bad} fails", code != 0)

# ── cos writes ──
ROW = {"acy": "115", "sem": "2", "cos_id": "500001", "cos_cname": "範例", "cos_credit": "3", "lecturers": "Teacher One", "cos_time": "M56", "num_limit": "60",
       "registered_num": "10", "wType": "X", "wType_cname": "一般課程", "conflict_num": "0", "cos_type_code": "2"}
COS = {
    "/registration/check": {"status": "success", "cmsg": "開放"},
    "/preregistration/list": [],
    "/parameter/user-info": {"type": "2", "dep_category": "2*", "college_no": "C", "dep_uid": "U", "group": "*", "grade": "*", "class": "*", "regist_acysem": [{"acysem": "1152"}]},
    "/preregistration/course-list": [ROW],
    "/registration/course-list": {"500001": {"status": "success", "cos_type_code": "2", "wType": "X", "category_type": ""}},
    "/registration/semester-list": [ROW],
    "/withdrawal/setting": {"status": "success", "isWithinPeriod": True, "start": "s", "end": "e", "setting": {"withdrawalLimit": "2"}},
    "/withdrawal/courses": {"status": "success", "data": [{"cos_id": "500001", "cos_cname": "範例", "cos_credit": "3", "lecturer": "Teacher One"}]},
    "/withdrawal/list": {"data": [{"acy": "115", "sem": "2", "cos_id": "500002", "cos_cname": "Other"}]},
}
WRITES = ("/registration/add", "/registration/delete", "/preregistration/add", "/preregistration/delete", "/withdrawal/apply", "/withdrawal/cancel")
cos_fake = FakeOpener({"portalLogin": b'sessionStorage.setItem("token","t")', **{k: json.dumps(v).encode() for k, v in COS.items()}, **{k: b'[{"status":"success","cmsg":"ok"}]' for k in WRITES}})
cos_fake.routes = dict(sorted(cos_fake.routes.items(), key=lambda kv: -len(kv[0])))
cos.relay = lambda _direct: (cos_fake, 'sessionStorage.setItem("token","t")', "https://cos.nycu.edu.tw/")
cases = [
    (cos.plan, dict(course_id="500001", department=None)),
    (cos.add, dict(course_id="500001", wish=None, department=None)),
    (cos.drop, dict(course_id="500001")),
    (cos.withdraw, dict(course_id="500001", reason="r", semester=None)),
    (cos.cancel_withdrawal, dict(course_id="500002", semester=None)),
]
for fn, kw in cases:
    cos_fake.calls.clear()
    out, code = run(fn, **kw, confirm=False)
    sent = [u for _, u in cos_fake.calls if u.endswith(WRITES)]
    check(f"cos {fn.__name__}: preview sends no write", code == 0 and out["metadata"]["confirm"] is False and not sent)
cos_fake.calls.clear()
out, code = run(cos.add, course_id="500001", wish=None, department=None, confirm=True)
check("cos add: confirm plans then registers", [u.rsplit("/", 2)[-2] + "/" + u.rsplit("/", 1)[-1] for _, u in cos_fake.calls if u.endswith(WRITES)] == ["preregistration/add", "registration/add"] and out["data"]["registered"] is True)
cos_fake.calls.clear()
out, code = run(cos.withdraw, course_id="500001", reason="", semester=None, confirm=True)
check("cos withdraw: no reason blocks even with confirm", out["data"]["applied"] is False and not [u for _, u in cos_fake.calls if u.endswith(WRITES)])
SURVEY_LIST = [{"acy": "115", "sem": "1", "cos_id": "500001", "cos_name": "範例", "quest_template": "K", "isQuest": "Y", "isCourseWithdrawals": "N", "isQuestMsg": "",
                "teachers": [{"teacher_id": "T1", "teacher_name": "Teacher One", "teacher_num": "1", "quest_template": "K", "isQuest": "Y", "isFilling": "N"}]}]
SURVEY_DATA = {"templateName": {}, "1": {"categoryName": {"tw": "A"}, "cdata": {"1": {"gdata": {"1": {"questName": "Q1", "questType": "1", "questOption": ""}}},
                                                                   "2": {"gdata": {"1": {"questName": "Q2", "questType": "3", "questOption": ""}}}}},
               "2": {"categoryName": {"tw": "B"}, "cdata": {"1": {"gdata": {"1": {"questName": "Q3", "questType": "2", "questOption": "[{'sn': 1, 'qeustName': 'x'}, {'sn': 2, 'qeustName': 'y'}]"}}}}}}
qs = cos.survey_questions(SURVEY_DATA)
check("cos survey: keys and types", [(q["key"], q["type"]) for q in qs] == [("1_1_1", "rating"), ("1_2_1", "text"), ("2_1_1", "choice")])
payload, problems = cos.survey_answers(qs, {"1_1_1": "5", "2_1_1": 2, "1_2_1": "a & b"})
check("cos survey: payload like the site", payload == {"1_1_1": {"value": "5", "qtype": "1"}, "2_1_1": {"value": 2, "qtype": "2"}, "1_2_1": {"value": "a ＆ b", "qtype": "3"}} and not problems)
check("cos survey: missing rating is flagged, text is optional", cos.survey_answers(qs, {"2_1_1": 1})[1] == ["1_1_1 (Q1) needs an answer"])
cos_fake.routes.update({"/questionnaire/list": json.dumps(SURVEY_LIST).encode(), "/questionnaire/data": json.dumps(SURVEY_DATA).encode(), "/questionnaire/answers": b'{"status":"success","msg":"ok"}'})
cos_fake.routes = dict(sorted(cos_fake.routes.items(), key=lambda kv: -len(kv[0])))
cos_fake.calls.clear()
out, code = run(cos.answer_survey, course_id="500001", teacher_id="T1", answers='{"1_1_1": "5", "2_1_1": 1}', confirm=False)
check("cos survey: preview sends nothing", code == 0 and out["data"]["sent"] is False and not any("/questionnaire/answers" in u for _, u in cos_fake.calls))
out, code = run(cos.answer_survey, course_id="500001", teacher_id="T1", answers='{"2_1_1": 1}', confirm=True)
check("cos survey: incomplete answers block confirm", out["data"]["sent"] is False and not any("/questionnaire/answers" in u for _, u in cos_fake.calls))
out, code = run(cos.answer_survey, course_id="500001", teacher_id="T1", answers='{"1_1_1": "5", "2_1_1": 1}', confirm=True)
check("cos survey: confirm sends once", sum("/questionnaire/answers" in u for _, u in cos_fake.calls) == 1 and out["data"]["sent"] is True)
check("cos menu paths", cos.menu_paths([{"value": 1, "label": "A", "children": [{"value": "x", "label": "B"}]}]) == [(["1", "x"], ["A", "B"])])
check("cos menu keys padded", cos.menu_for(["1", "2"]) == {"type": "1", "dep_category": "2", "college_no": "", "dep_uid": "", "group": "", "grade": "", "class": ""})

# ── card office ──
tok = card.jwt_encode({"a": 1, "名": "x"})
check("card jwt: round trip", card.jwt_payload(tok) == {"a": 1, "名": "x"})
check("card jwt: HS256 signature like PyJWT", tok.split(".")[0] == "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9")
check("card address split", card.split_address("300新竹市東區大學路1001號") == {"zip_code": "300", "city": "新竹市", "district": "東區", "addr": "大學路1001號"})
check("card mask keeps the tail", card.mask("0900000123") == "*******123")


def card_answer(data) -> bytes:
    return json.dumps({"res_code": 200, "res_msg": "ok", "data": card.jwt_encode({"exp": 1, "data": data})}).encode()


CARD = {"serial_no": "0000000001", "oct_in": "111", "oct_out": "222", "type_id": 3, "identify_id": 1, "run_at": "2025-01-01T00:00:00", "loss": True, "status": 1}
card_fake = FakeOpener({
    "/front/cgi_get_card_log": card_answer([CARD]), "/front/cgi_get_type": card_answer([{"type_id": 3, "type_name": "Purse card"}]),
    "/front/cgi_get_identify": card_answer([{"identify_id": 1, "identify_name": "Student"}]),
    "/front/cgi_get_loss": card_answer([{"id": 7, "oct_in": "111", "serial_no": "0000000001", "report_status": 0}, {"id": 8, "oct_in": "111", "serial_no": "0000000001", "report_status": 1}]),
    "/front/cgi_get_people_detail": card_answer({"cname": "Test Student", "uid": "000000000", "email": "test@example.edu", "tel": "0900000123", "addr": "300新竹市東區大學路1號", "birth": "2000-01-01T00:00:00"}),
    "/config/cgi_get_web": card_answer([]), "/front/cgi_update_loss": card_answer(None), "/front/cgi_delete_loss": card_answer(None),
})
card.relay = lambda _direct: (card_fake, "", "https://card.nycu.edu.tw/sso_login/?data=" + card.jwt_encode({"data": {"access_token": "t"}}))
out, code = run(card.cards)
check("card list: type and identity names", code == 0 and out["data"]["cards"][0]["type"] == "Purse card" and out["data"]["cards"][0]["stored_value"] is True)
check("card list: pending report is cancellable", [r["cancellable"] for r in out["data"]["loss_reports"]] == [True, False])
card_fake.calls.clear()
out, code = run(card.report_loss, serial_no="0000000001", kind="lost", confirm=False)
check("card loss: preview sends nothing", code == 0 and out["data"]["sent"] is False and not any("cgi_update_loss" in u for _, u in card_fake.calls))
check("card loss: preview masks contact details", "0900000123" not in json.dumps(out) and "test@" not in json.dumps(out))
out, code = run(card.report_loss, serial_no="0000000001", kind="lost", confirm=True)
check("card loss: confirm sends once", sum("cgi_update_loss" in u for _, u in card_fake.calls) == 1 and out["data"]["sent"] is True)
form = card.full_address(card.loss_form(CARD, {"addr": "300新竹市東區大學路1號", "cname": "A", "birth": "2000-01-01T00"}, "damaged", False))
check("card loss form: refund form fields like the site", form["logout_type"] == "A" and form["refund_type"] == "2" and form["addr"] == "新竹市東區大學路1號" and form["zip_code"] == "300")
check("card loss form: card without a purse sends the short form", set(card.loss_form({**CARD, "loss": False}, {}, "lost", False)) == {"oct_in", "serial_no", "logout_type", "logout_reason"})
card_fake.calls.clear()
out, code = run(card.cancel_loss, report_id="8", confirm=True)
check("card cancel: processed report blocks even with confirm", out["data"]["cancelled"] is False and not any("cgi_delete_loss" in u for _, u in card_fake.calls))
out, code = run(card.cancel_loss, report_id="7", confirm=False)
check("card cancel: preview sends nothing", out["data"]["cancelled"] is False and not any("cgi_delete_loss" in u for _, u in card_fake.calls))

# ── classroom booking ──
check("classroom periods: span", classroom.period_span("34") == ("10:10", "12:00") and classroom.period_span("n5") == ("12:20", "14:10"))
check("classroom fee parts: site rule", [classroom.fee_parts(p) for p in ("34", "n", "n5", "4n5", "89a")] == [1, 1, 1, 2, 2])
check("classroom fee: discount", classroom.fee_total(8000, 1, {"feeRequired": "Y", "discountPercent": 90}) == (90, 800) and classroom.fee_total(8000, 2, {"feeRequired": "N"}) == (0, 0))
for bad in ("35", "x"):
    try:
        classroom.period_span(bad)
        check(f"classroom periods: {bad!r} rejected", False)
    except SystemExit:
        check(f"classroom periods: {bad!r} rejected", True)
CR = {
    "/rest/auth/user/authentication/ssoToken": b'{"authToken": "t"}',
    "/resourceCates/pager": json.dumps({"resultList": [{"cateId": "C1", "name": "Test Campus", "councilPolicy": {"resourceBookingPolicy": {"policyContents": {"reviewBookingFlag": "Y"}}}}]}).encode(),
    "/resourceAndBookings/available": json.dumps([{"rid": "R1", "code": "EC015", "name": "EC015", "resourceLocation": {"name": "Building"}}]).encode(),
    "/conferenceRooms/R1": b'{"rid": "R1", "roomLevel": "L1", "deptId": "D2"}',
    "/resourceLevel/pager": b'{"resultList": [{"lid": "L1", "name": "A", "fees": 8000}]}',
    "/member/user/depts": json.dumps([{"deptId": "D1", "name": "Top", "childDepts": [{"deptId": "D2", "name": "Office", "engName": "Office"}]}]).encode(),
    "/bookingReason/pager": json.dumps({"resultList": [{"rid": "X1", "name": "Club", "feeRequired": "Y", "discountPercent": 90}, {"rid": "X2", "name": "Make-up", "chooseCourse": "Y", "feeRequired": "N"}]}).encode(),
    "/accounts/myProfile": json.dumps({"memberAccount": {"uuid": "U1", "name": "Test Student", "email": "a@example.edu"}}).encode(),
    "/user/bookings/B1/status/cancel": b"",
    "/user/bookings/B1": b'{"bid": "B1", "mainResourceName": "EC015", "status": "W"}',
    "/rest/council/user/bookings": b'{"bid": "B1", "status": "W"}',
}
cr_fake = FakeOpener(dict(sorted(CR.items(), key=lambda kv: -len(kv[0]))))
classroom.relay = lambda _direct: (cr_fake, "ssoToken=abc", "https://classroom.nycu.edu.tw/")
BOOKS = lambda: [(m, u) for m, u in cr_fake.calls if m == "POST" and u.endswith("/rest/council/user/bookings")]  # noqa: E731
args = dict(day="2030-01-07", periods="34", room="EC015", reason="X1", notes="study", campus="Test", phone=None)
out, code = run(classroom.book, **args, confirm=True)
check("classroom book: no phone on the profile blocks confirm", out["data"]["sent"] is False and not BOOKS())
out, code = run(classroom.book, **{**args, "phone": "0900000000"}, confirm=False)
check("classroom book: preview sends nothing", code == 0 and out["data"]["sent"] is False and not BOOKS() and not [c for c in cr_fake.calls if c[0] == "PUT"])
check("classroom book: preview fee and review", out["data"]["fee"] == 800 and out["data"]["review"] is True and out["data"]["level"] == "A")
out, code = run(classroom.book, **{**args, "reason": "X2", "phone": "0900000000"}, confirm=True)
check("classroom book: course reasons block", out["data"]["sent"] is False and not BOOKS())
out, code = run(classroom.book, **{**args, "phone": "0900000000"}, confirm=True)
check("classroom book: confirm saves the phone, then books once", len(BOOKS()) == 1 and out["data"]["booking_id"] == "B1"
      and [u.rsplit("/", 1)[-1] for m, u in cr_fake.calls if m == "PUT"] == ["myProfile"])
body = classroom.booking_body({"uuid": "U1", "name": "N"}, {"rid": "R1", "deptId": "D2"}, {"name": "A", "fees": 8000}, {"name": "Office", "engName": "Office"},
                              {"name": "Club", "feeRequired": "Y"}, "2030-01-07", "10:10", "12:00", "n", 800, 90)
check("classroom book: body like the site", body["mainResourceId"] == "R1" and body["bookingStartDate"] == "2030/01/07 10:10:00" and body["bookingMode"] == "single" and body["bookingTotalFees"] == 800)
cr_fake.calls.clear()
out, code = run(classroom.cancel, booking_id="B1", reason="r", confirm=False)
check("classroom cancel: preview sends nothing", out["data"]["cancelled"] is False and not [c for c in cr_fake.calls if c[0] == "PUT"])
out, code = run(classroom.cancel, booking_id="B1", reason="r", confirm=True)
check("classroom cancel: confirm cancels once", [u.rsplit("/", 3)[-3:] for m, u in cr_fake.calls if m == "PUT"] == [["B1", "status", "cancel"]] and out["data"]["cancelled"] is True)


# ── E3 mail: send ──
class E3Fake(FakeOpener):
    """create.php POST lands on compose.php?m=9; a compose.php POST with send leaves the form."""

    def open(self, req, timeout=None):
        url, method = req.full_url, req.get_method()
        data = (req.data or b"").decode()
        self.calls.append((method, url + ("?" + data if method == "POST" else "")))
        if method == "POST" and url.endswith("create.php"):
            return FakeResponse(COMPOSE.encode(), "https://e3p.nycu.edu.tw/local/dcpcmail/compose.php?m=9")
        if method == "POST" and url.endswith("compose.php"):
            return FakeResponse(b"", getattr(self, "after_send", "https://e3p.nycu.edu.tw/local/dcpcmail/view.php?t=inbox"))
        return super().open(req, timeout)


CREATE = '<input name="sesskey" type="hidden" value="s1" /><select class="custom-select" name="c" id="id_c"><option value="1">Site</option><option value="500">Course A</option></select>'
COMPOSE = '<input type="hidden" name="m" value="9" /><input name="sesskey" type="hidden" value="s2" /><input type="hidden" name="content[itemid]" value="44" /><input value="44" name="attachments" type="hidden" />'
PEOPLE = ('<div class="mail_form_recipient"><span class="mail_form_recipient_role mail_hidden" data-role-recipient="11"></span><span class="mail_form_recipient_name">Dept / Teacher One<br></span></div>'
          '<div class="mail_form_recipient"><span class="mail_form_recipient_role mail_hidden" data-role-recipient="12"></span><span class="mail_form_recipient_name">Dept / Student Two<br></span></div>')
check("e3 mail: course options skip the site entry", e3web.parse_courses(CREATE) == [{"id": "500", "name": "Course A"}])
check("e3 mail: recipients", e3web.parse_recipients(PEOPLE) == [{"id": "11", "name": "Dept / Teacher One"}, {"id": "12", "name": "Dept / Student Two"}])
e3_fake = E3Fake({"create.php": CREATE.encode(), "compose.php": COMPOSE.encode(), "ajax.php": json.dumps({"msgerror": "", "info": "", "html": PEOPLE}).encode()})
e3web._mail_session = lambda: e3_fake
SENDS = lambda: [u for m, u in e3_fake.calls if m == "POST" and "compose.php" in u and "send=" in u]  # noqa: E731
DISCARDS = lambda: [u for m, u in e3_fake.calls if m == "POST" and "discard=" in u]  # noqa: E731
margs = dict(course="500", to=["Teacher One"], cc=[], bcc=[], subject="s", body="b")
out, code = run(e3web.send_mail, **margs, confirm=False)
check("e3 mail: preview sends nothing and discards its draft", code == 0 and out["data"]["sent"] is False and not SENDS() and len(DISCARDS()) == 1)
check("e3 mail: preview resolves names", out["data"]["recipients"]["to"] == [{"id": "11", "name": "Dept / Teacher One"}])
out, code = run(e3web.send_mail, **{**margs, "to": ["Dept"]}, confirm=True)
check("e3 mail: ambiguous name blocks confirm", out["data"]["sent"] is False and not SENDS())
out, code = run(e3web.send_mail, **{**margs, "cc": ["11"]}, confirm=True)
check("e3 mail: same person twice blocks confirm", out["data"]["sent"] is False and not SENDS())
e3_fake.calls.clear()
out, code = run(e3web.send_mail, **{**margs, "bcc": ["12"]}, confirm=True)
upd = [u for m, u in e3_fake.calls if "ajax.php" in u and "updaterecipients" in u]
check("e3 mail: confirm sets roles, sends once, keeps the message", out["data"]["sent"] is True and len(SENDS()) == 1 and not DISCARDS()
      and upd and "recipients=11%2C12" in upd[0] and "roleids=0%2C2" in upd[0])
for label, landing in (("login page", "https://e3p.nycu.edu.tw/login/index.php"), ("form again", "https://e3p.nycu.edu.tw/local/dcpcmail/compose.php?m=9")):
    e3_fake.calls.clear()
    e3_fake.after_send = landing
    out, code = run(e3web.send_mail, **{**margs, "bcc": ["12"]}, confirm=True)
    check(f"e3 mail: {label} after send is not reported as sent", code != 0 and out.get("ok") is not True and len(SENDS()) == 1)
    if "login" in label:
        check("e3 mail: unverified send names the draft and keeps it", "draft id 9" in json.dumps(out) and not DISCARDS())
e3_fake.after_send = "https://e3p.nycu.edu.tw/local/dcpcmail/view.php?t=inbox"

print(f"\n{total - len(failures)}/{total} passed")
sys.exit(1 if failures else 0)
