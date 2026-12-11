#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["typer", "rich", "playwright>=1.57", "keyring>=25", "pillow>=11"]
# ///
"""Offline self-check for the campus system parsers: regist, cos, leave, phonebook.

No network and no login. Every fixture below is made up: the names, ids,
courses and scores are synthetic, shaped like the real pages.
"""
from __future__ import annotations

import importlib.util
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


regist, cos, leave, phonebook = load("regist"), load("cos"), load("leave"), load("phonebook")
timetable, e3p = load("timetable"), load("e3p")
failures: list[str] = []
total = 0


def check(name: str, condition: bool) -> None:
    global total
    total += 1
    print(f"[{'ok' if condition else 'FAIL'}] {name}")
    if not condition:
        failures.append(name)


# ── regist ──
SUMMARY = """<table id="GridView3"><tr><td>Test Dept 1</td><td>000000000</td><td>Test Student</td></tr></table>
<table id="GridView1">
<tr><th>筆</th><th>學期</th><th>狀況</th><th>系所組班</th><th>學期數</th><th>修課學分</th><th>實得學分</th><th>等第積分平均</th><th>排名</th><th>功能</th><th>備註</th></tr>
<tr><td>1</td><td>114上</td><td>在學</td><td>Test Dept 1</td><td>1</td><td>12.00</td><td>12.00</td><td>3.90</td><td>3/20</td><td><input type="image" name="GridView1$ctl02$lbtnView"/></td><td></td></tr>
<tr><td>2</td><td>115上</td><td>在學</td><td>Test Dept 2</td><td>3</td><td>3.00</td><td>3.00</td><td>&nbsp;</td><td></td><td></td><td></td></tr>
</table>"""
sems = regist.parse_semesters(SUMMARY)
check("regist: 2 semesters", len(sems) == 2)
check("regist: semester code", [s["semester"] for s in sems] == ["1141", "1151"])
check("regist: numbers", sems[0]["credits_taken"] == 12.0 and sems[0]["gpa"] == 3.9 and sems[0]["rank"] == "3/20")
check("regist: blank gpa is None", sems[1]["gpa"] is None and sems[1]["rank"] is None)
check("regist: acysem labels", regist.acysem("114下") == "1142" and regist.acysem("113暑") == "113X" and regist.acysem("1151") == "1151" and regist.acysem("x") is None)

GRADES = """<table id="GridView1">
<tr><th>筆</th><th>學期</th><th>課號</th><th>開課單位</th><th>課程名稱</th><th>選別</th><th>學分</th><th>等級成績</th><th>成績狀態</th><th>任課老師</th><th>向度</th></tr>
<tr><td>1</td><td>1142</td><td>500001</td><td>Test Dept</td><td>Sample Course A</td><td>選修</td><td>3.00</td><td>A</td><td>已送註冊組</td><td>Teacher One;Teacher Two</td><td></td></tr>
<tr><td>2</td><td>1142</td><td>500002</td><td>Test Dept</td><td>Sample Seminar</td><td>必修</td><td>0.00</td><td>通過</td><td>已送註冊組</td><td>Test Dept</td><td></td></tr>
</table><table><tr><td>修課學分：</td><td>3.00</td><td>實得學分：</td><td>3.00</td><td>平均：</td><td>4.30</td><td>名次：</td><td>-</td><td>班級人數：</td><td></td></tr></table>"""
g = regist.parse_grades(GRADES)
check("regist grades: 2 courses", len(g["courses"]) == 2)
check("regist grades: fields", g["courses"][0]["course_id"] == "500001" and g["courses"][0]["grade"] == "A" and g["courses"][0]["credits"] == 3.0)
check("regist grades: teachers split", g["courses"][0]["teachers"] == ["Teacher One", "Teacher Two"])
check("regist grades: totals", g["totals"] == {"credits_taken": 3.0, "credits_earned": 3.0, "gpa": 4.3})
check("regist: sniff", regist.sniff(b"\xff\xd8\xff\xe0") == "jpg" and regist.sniff(b"%PDF-1.4") == "pdf" and regist.sniff(b"<html") is None)

from PIL import Image  # noqa: E402

jpeg = io.BytesIO()
Image.new("RGB", (40, 56), "white").save(jpeg, "JPEG")
truncated = jpeg.getvalue()[:-2]  # the registrar's JPEG has no end marker
pdf = regist.to_pdf(truncated)
check("regist: pdf wrap of truncated jpeg", pdf[:4] == b"%PDF")

import tempfile  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    first = regist._write_new(regist._target(d, "jpg"), b"one")
    second = regist._write_new(regist._target(d, "jpg"), b"two")
    check("regist: a second certificate the same day gets a new name", first != second and second.name.endswith(" (1).jpg") and first.read_bytes() == b"one")
    check("regist: the certificate is the owner's only", (first.stat().st_mode & 0o777) == 0o600)
    (d / "thesis.jpg").write_bytes(b"keep")
    kept = regist._write_new(regist._target(d / "thesis.jpg", "jpg"), b"new")
    check("regist: an existing file is never replaced", (d / "thesis.jpg").read_bytes() == b"keep" and kept.name == "thesis (1).jpg")
    check("regist: the caller's name is kept", regist._target(d / "cert.jpeg", "jpg").name == "cert.jpeg" and regist._target(d / "cert", "pdf").name == "cert.pdf")
    check("regist: a mismatched name is caught before any request", regist._named_suffix(d / "thesis.pdf") == ".pdf" and ".pdf" not in regist._SUFFIXES["jpg"])
    check("regist: a directory has no named suffix", regist._named_suffix(d) == "" and regist._named_suffix(None) == "")

# ── cos ──
COURSES = [{"acy": "115", "sem": "1", "cos_id": "500001", "cos_cname": "範例課程", "cos_ename": "Sample Course", "cos_credit": "3", "cos_hours": "3",
            "lecturers": "Teacher One,Teacher Two", "cos_time": "M56R7-EC115", "num_limit": "60", "registered_num": "45", "reserved_num": "0",
            "cos_type_code": "2", "Lock": "0", "備註": "", "brief": "", "URL": ""}]
c = cos.parse_courses(COURSES)
check("cos: course fields", c[0]["semester"] == "1151" and c[0]["limit"] == 60 and c[0]["registered"] == 45 and c[0]["credits"] == 3.0)
check("cos: teachers split", c[0]["teachers"] == ["Teacher One", "Teacher Two"])
check("cos: blanks are None", c[0]["note"] is None and c[0]["url"] is None and c[0]["locked"] is False)
check("cos: non-list is empty", cos.parse_courses({"status": "error"}) == [])
WISH = {"G1": {"GroupUID": "G1", "wType_cname": "體育", "wType_ename": "Physical Education", "GroupName": "體育", "GroupName_E": "PE", "wish_limit": "5", "cos_limit": "1", "wish": {"1": "500010", "2": "0", "F": "0"}}}
w = cos.parse_wishes(WISH)
check("cos: wishes keep filled slots", w[0]["wishes"] == {"1": "500010"} and w[0]["wish_limit"] == 5)
WD = {"status": "success", "data": [{"acy": "115", "sem": "1", "cos_id": "500001", "cos_cname": "範例", "cos_credit": "2", "lecturer": "T", "registration_status": "已停修", "flowflag": "簽核完成", "application_date": "2026/10/16 下午 03:09:15", "reason": "x"}]}
check("cos: withdrawal date to ISO", cos.parse_withdrawals(WD)[0]["applied"] == "2026-10-16T15:09:15+08:00")
check("cos: iso_time morning 12", cos.iso_time("2026/01/02 上午 12:05:00") == "2026-01-02T00:05:00+08:00")
check("cos: iso_time 24h passes", cos.iso_time("2026-12-04 17:00") == "2026-12-04T17:00:00+08:00")

# ── leave ──
LEAVE = """<table><tr><td>已簽核完成文件</td></tr>
<tr><th>請假單號</th><th>學號</th><th>姓名</th><th>請假類別</th><th>事由</th><th>請假日期</th><th>檢視</th></tr>
<tr><td>20260101001</td><td>000000000</td><td>Test Student</td><td>事假(Personal leave)</td><td>sample reason</td><td>2026/01/05 ~ 2026/01/06</td><td><a href="show_form.php?s=20260101001">檢視</a></td></tr>
</table>"""
f = leave.parse_forms(LEAVE, "approved")
check("leave: one form", len(f) == 1)
check("leave: fields", f[0]["form_id"] == "20260101001" and f[0]["from"] == "2026-01-05" and f[0]["to"] == "2026-01-06" and f[0]["status"] == "approved")
check("leave: drops student id and name", "000000000" not in str(f) and "Test Student" not in str(f))
check("leave: empty list", leave.parse_forms("<table><tr><th>請假單號</th><th>學號</th></tr></table>", "pending") == [])

# ── phonebook ──
PHONE = """<td class="font-skyblue-15"><strong>{{ locale == 'tw' ? "光復校區" : "Guangfu Campus" }} > {{ locale == 'tw' ? "行政單位" : "Administration Units" }} > {{ locale == 'tw' ? "範例中心" : "Sample Center" }}</strong></td>
</tr><tr><td class="font-gray-12">{{$t('columns.代表分機')}}: <span><strong>31000</strong></span> {{$t('columns.專線電話')}}: <span><strong>03-5700000</strong></span> {{$t('columns.傳真')}}: <span><strong></strong></span> {{$t('columns.單位網址')}}: <a href="https://example.nycu.edu.tw/">Go</a></td></tr>
<tr class="tab-title"><td>{{$t('columns.姓名')}}</td><td>{{$t('columns.職稱')}}</td><td>{{$t('columns.性別')}}</td><td>{{$t('columns.專線電話')}}</td><td>{{$t('columns.分機')}}</td><td>{{$t('columns.信箱')}}</td></tr>
<tr align="center" class="font-gray-12"><td>{{ locale == 'tw' ? "王小明" : "Wang" }}</td><td>{{ locale == 'tw' ? "組長" : "Head" }}</td><td>{{$t('columns.男')}}</td><td></td><td>31001</td><td></td></tr>"""
u = phonebook.parse_results(PHONE)
check("phonebook: one unit", len(u) == 1)
check("phonebook: unit path", u[0]["unit"] == "範例中心" and u[0]["unit_en"] == "Sample Center" and u[0]["campus"] == "光復校區")
check("phonebook: contacts", u[0]["extension"] == "31000" and u[0]["phone"] == "03-5700000" and u[0]["fax"] is None)
check("phonebook: url", u[0]["url"] == "https://example.nycu.edu.tw/")
check("phonebook: staff", u[0]["staff"] == [{"name": "王小明", "title": "組長", "phone": None, "extension": "31001", "email": None}])

# ── timetable ──
import datetime as dt  # noqa: E402

check("timetable: semester in session", [timetable.current_acysem(dt.date(2026, m, 10)) for m in (1, 2, 7, 8, 12)] == ["1141", "1142", "1142", "1151", "1151"])
check("timetable: e3 shortname", timetable.split_e3_id("1151.535702") == ("1151", "535702") and timetable.split_e3_id("535702") == (None, "535702"))
SYL = timetable.parse_syllabus(
    {"acy": "115", "semester": "1", "cos_id": "500001", "cos_name": "範例", "cos_eng_name": "Sample", "tea_name": "Teacher", "sel_type_name": "選修", "dep_name": "Dept   ", "cos_credit": "3.00", "0": "x"},
    {"crs_outline": "<p>Week 1</p>", "crs_textbook": "None", "crs_contact": "by e-mail", "0": "dup"},
)
check("timetable: syllabus merge", SYL["acysem"] == "1151" and SYL["department"] == "Dept" and SYL["credit"] == 3.0 and SYL["contact"] == "by e-mail")
check("timetable: syllabus None text", SYL["textbook"] is None and SYL["outline"] == "Week 1" and "0" not in SYL)

# ── e3p ──
import tempfile  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    first = e3p._download_target(Path(tmp), "notes v1.pdf")
    first.write_bytes(b"x")
    second = e3p._download_target(Path(tmp), "notes v1.pdf")
    check("e3p: download path is absolute", first.is_absolute() and first.name == "notes v1.pdf")
    check("e3p: download never overwrites", second.name == "notes v1 (1).pdf")
check("e3p: numeric grade", e3p._num("85.00000") == 85.0 and e3p._num("A") == "A" and e3p._num(None) is None)

print(f"\n{total - len(failures)}/{total} passed")
sys.exit(1 if failures else 0)
