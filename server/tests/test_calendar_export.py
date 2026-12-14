"""合并导出课程和作业的接口回归测试。"""

import pytest


def _property(event, name):
    return next(line.split(":", 1)[1] for line in event.splitlines() if line.startswith(f"{name}:"))


def _export_events(client, request):
    response = client.post("/api/calendar/export", json=request)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/calendar")
    assert response.headers["content-disposition"] == 'attachment; filename="campus-calendar.ics"'

    content = response.text.replace("\r\n ", "").replace("\r\n\t", "")
    assert content.count("BEGIN:VCALENDAR\r\n") == 1
    assert content.endswith("END:VCALENDAR\r\n")
    events = content.split("\r\nBEGIN:VEVENT\r\n")[1:]
    by_title = {_property(event, "SUMMARY"): event for event in events}
    assert len(by_title) == len(events) == content.count("\r\nEND:VEVENT\r\n")
    return by_title


def test_unified_export_filters_by_type_and_inclusive_local_dates(client):
    link = "https://submit.example/report"
    for title, due_at, details in [
        ("范围前作业", "2026-09-06T23:59:59+08:00", {}),
        ("报告, 一版; 复核", "2026-09-07T00:00:00+08:00", {
            "notes": "上传 PDF; 附摘要\nEND:VEVENT\nBEGIN:VEVENT",
            "submit_url": link,
        }),
        ("最后一天作业", "2026-09-09T23:59:59+08:00", {}),
        ("范围后作业", "2026-09-10T00:00:00+08:00", {}),
    ]:
        created = client.post("/api/coursework", json={
            "student_id": "demo-001", "title": title, "course": "数据素养", "due_at": due_at, **details,
        })
        assert created.status_code == 201, created.text

    request = {
        "student_id": "demo-001",
        "export_start": "2026-09-07",
        "export_end": "2026-09-09",
        "coursework": [
            {"id": "local-date", "title": "指定日期阅读", "course": "数据素养", "deadline": "2026-09-08"},
            {"id": "local-undated", "title": "待安排草稿", "course": "数据素养"},
        ],
    }
    report_title = r"作业截止：报告\, 一版\; 复核"
    course_titles = {"数据素养", "星图设计"}
    coursework_titles = {report_title, "作业截止：最后一天作业", "作业截止：指定日期阅读"}
    events = _export_events(client, request)
    assert events.keys() == course_titles | coursework_titles
    assert len({_property(event, "UID") for event in events.values()}) == len(events)

    course = events["数据素养"]
    assert _property(course, "DTSTART;TZID=Asia/Shanghai") == "20260907T090000"
    assert _property(course, "LOCATION") == "星轨教学楼 101"
    assert _property(events["星图设计"], "DTSTART;TZID=Asia/Shanghai") == "20260909T140000"

    report = events[report_title]
    assert _property(report, "DTSTART") == "20260906T160000Z"
    description = _property(report, "DESCRIPTION")
    assert "数据素养" in description
    assert r"上传 PDF\; 附摘要\nEND:VEVENT\nBEGIN:VEVENT" in description
    assert link in report
    assert _property(events["作业截止：最后一天作业"], "DTSTART") == "20260909T155959Z"

    all_day = events["作业截止：指定日期阅读"]
    assert _property(all_day, "DTSTART;VALUE=DATE") == "20260908"
    assert _property(all_day, "DTEND;VALUE=DATE") == "20260909"

    for kind, titles in [("courses", course_titles), ("coursework", coursework_titles)]:
        filtered = _export_events(client, {**request, "kind": kind})
        assert filtered.keys() == titles
        for title in titles:
            assert _property(filtered[title], "UID") == _property(events[title], "UID")

    response = client.post("/api/calendar/export", json={**request, "format": "preview"})
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["total"] == len(events)
    assert preview["course_count"] == len(course_titles)
    assert preview["coursework_count"] == len(coursework_titles)
    assert preview["all_day_count"] == 1
    assert preview["time_zone"] == "Asia/Shanghai"
    assert preview["export_start"] == request["export_start"]
    assert preview["export_end"] == request["export_end"]
    assert preview["skipped_count"] == 1
    [skipped] = preview["skipped"]
    assert (skipped["kind"], skipped["id"], skipped["title"]) == ("coursework", "local-undated", "待安排草稿")
    assert "截止" in skipped["reason"]


def test_snapshot_applies_term_weeks_and_adjustments_before_filtering(client):
    request = {
        "student_id": "demo-001",
        "export_start": "2026-10-17",
        "export_end": "2026-10-19",
        "reminder_minutes": 30,
        "timetable_snapshot": {
            "options": {
                "termStart": "2026-10-07",
                "termEnd": "2026-12-25",
                "teachingWeeks": 3,
                "timeZone": "America/New_York",
            },
            "meetings": [
                {"id": "moved", "course": "指定周课程", "weekday": 1, "start": "09:00", "end": "10:00", "weeks": [2]},
                {"id": "odd", "course": "单周课程", "weekday": 1, "start": "13:00", "end": "14:00", "parity": "odd"},
                {"id": "excluded", "course": "双周课程", "weekday": 7, "start": "10:00", "end": "11:00", "parity": "even"},
            ],
            "exclusions": [{"date": "2026-10-18", "reason": "校庆停课"}],
            "adjustments": [
                {
                    "schedule_id": "moved", "action": "move", "original_date": "2026-10-12", "date": "2026-10-17",
                    "start": "08:30", "end": "09:30", "building": "东楼", "classroom": "301", "reason": "实验室调整",
                },
                {
                    "action": "add", "date": "2026-10-18", "title": "补课", "start": "16:00", "end": "17:00",
                    "building": "西楼", "classroom": "201", "reason": "补足课时",
                },
            ],
        },
        "coursework": [
            {"id": "browser-timed", "title": "本地实验报告", "dueAt": "2026-10-17T00:00:00"},
            {"id": "browser-date", "title": "本地全天阅读", "deadline": "2026-10-18"},
            {"id": "outside", "title": "范围后作业", "due_at": "2026-10-20T04:00:00Z"},
            {"id": "browser-exam", "title": "浏览器考试", "type": "exam", "deadline": "2026-10-18"},
        ],
    }
    events = _export_events(client, request)
    assert events.keys() == {"指定周课程", "单周课程", "补课", "作业截止：本地实验报告", "作业截止：本地全天阅读"}
    start = "DTSTART;TZID=America/New_York"
    moved = events["指定周课程"]
    assert _property(moved, start) == "20261017T083000"
    assert _property(moved, "DTEND;TZID=America/New_York") == "20261017T093000"
    assert _property(moved, "LOCATION") == "东楼 301"
    assert "实验室调整" in _property(moved, "DESCRIPTION")
    assert _property(events["单周课程"], start) == "20261019T130000"
    assert _property(events["补课"], start) == "20261018T160000"
    assert "补足课时" in _property(events["补课"], "DESCRIPTION")
    assert _property(events["作业截止：本地实验报告"], "DTSTART") == "20261017T040000Z"
    all_day = events.pop("作业截止：本地全天阅读")
    assert _property(all_day, "DTSTART;VALUE=DATE") == "20261018"
    assert "具体时间" in _property(all_day, "DESCRIPTION")
    assert "BEGIN:VALARM" not in all_day
    assert all(event.count("BEGIN:VALARM") == 1 and _property(event, "TRIGGER") == "-PT30M" for event in events.values())


def test_identical_course_snapshots_have_student_specific_uids(client):
    request = {
        "kind": "courses",
        "timetable_snapshot": {
            "options": {
                "termStart": "2026-09-07", "termEnd": "2026-09-07",
                "teachingWeeks": 1, "timeZone": "Asia/Shanghai",
            },
            "meetings": [
                {"id": "shared-meeting", "course": "校园生态", "weekday": 1, "start": "09:00", "end": "10:00"},
            ],
        },
    }
    first = _export_events(client, {**request, "student_id": "demo-001"})["校园生态"]
    second = _export_events(client, {**request, "student_id": "demo-002"})["校园生态"]
    assert _property(first, "UID") != _property(second, "UID")


def test_coursework_id_cannot_replace_an_idless_deadline(client):
    request = {
        "student_id": "demo-001",
        "kind": "coursework",
        "coursework": [
            {"title": "无编号作业", "deadline": "2026-09-07"},
            {"id": "anonymous-0", "title": "已编号作业", "deadline": "2026-09-07"},
        ],
    }
    events = _export_events(client, request)
    assert events.keys() == {"作业截止：无编号作业", "作业截止：已编号作业"}
    assert len({_property(event, "UID") for event in events.values()}) == 2


def test_component_markers_in_course_titles_stay_in_event_text(client):
    first_title = "示例 END:VEVENT"
    second_title = "示例 END:VCALENDAR"
    request = {
        "student_id": "demo-001",
        "reminder_minutes": 10,
        "timetable_snapshot": {
            "options": {
                "termStart": "2026-09-07", "termEnd": "2026-09-07",
                "teachingWeeks": 1, "timeZone": "Asia/Shanghai",
            },
            "meetings": [
                {"id": "first", "course": first_title, "weekday": 1, "start": "09:00", "end": "10:00", "room": "101"},
                {"id": "second", "course": second_title, "weekday": 1, "start": "10:00", "end": "11:00", "room": "102"},
            ],
        },
        "coursework": [{"title": "示例作业", "deadline": "2026-09-07"}],
    }
    events = _export_events(client, request)
    assert events.keys() == {first_title, second_title, "作业截止：示例作业"}
    for title, room in [(first_title, "101"), (second_title, "102")]:
        assert _property(events[title], "LOCATION") == room
        assert events[title].count("BEGIN:VALARM") == 1
        assert _property(events[title], "TRIGGER") == "-PT10M"


def test_saved_export_skips_incomplete_courses_and_excludes_exams(client):
    with client.app.state.store.connection(write=True) as db:
        db.executemany(
            "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (90, "demo-001", 1, "course", "时间待定课程", "orbit-101", "", "10:00", "2026-09-07"),
                (91, "demo-001", 1, "exam", "课表考试", "orbit-101", "14:00", "15:00", "2026-09-07"),
            ],
        )
    exam = client.post("/api/exam-itinerary", json={
        "student_id": "demo-001", "title": "考试行程", "date": "2026-09-07",
        "start": "16:00", "duration_minutes": 60, "location": "星轨教学楼 101",
    })
    assert exam.status_code == 201, exam.text

    request = {"student_id": "demo-001", "export_start": "2026-09-07", "export_end": "2026-09-07"}
    assert _export_events(client, request).keys() == {"数据素养"}
    response = client.post("/api/calendar/export", json={**request, "format": "preview"})
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["course_count"] == 1
    assert preview["coursework_count"] == 0
    assert preview["skipped_count"] == 1
    [skipped] = preview["skipped"]
    assert (skipped["kind"], skipped["id"], skipped["title"]) == ("course", 90, "时间待定课程")
    assert "时间" in skipped["reason"]


def test_invalid_times_in_dated_and_makeup_classes_do_not_break_export(client):
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (90, "demo-001", 1, "course", "时段倒置课程", "orbit-101", "11:00", "10:00", "2026-09-07"),
        )
        db.execute(
            """INSERT INTO course_schedule_adjustments (id, student_id, action, date, title, start, end)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (91, "demo-001", "add", "2026-09-07", "时间无效补课", "17:60", "18:00"),
        )

    request = {"student_id": "demo-001", "export_start": "2026-09-07", "export_end": "2026-09-07"}
    assert _export_events(client, request).keys() == {"数据素养"}
    response = client.post("/api/calendar/export", json={**request, "format": "preview"})
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["skipped_count"] == 2
    assert {(item["kind"], item["id"], item["title"]) for item in preview["skipped"]} == {
        ("course", 90, "时段倒置课程"),
        ("course", 91, "时间无效补课"),
    }
    assert all("时间" in item["reason"] for item in preview["skipped"])


@pytest.mark.parametrize("selection", [
    {"export_start": "2026-09-09", "export_end": "2026-09-08"},
    {"export_start": "2026-09-31"},
    {"kind": "exams"},
    {"reminder_minutes": 20},
])
def test_export_rejects_invalid_selection(client, selection):
    response = client.post("/api/calendar/export", json={"student_id": "demo-001", **selection})
    assert response.status_code == 422, response.text
