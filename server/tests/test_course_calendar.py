"""个人课表日历导出的真实接口回归测试。"""


def _events(ics):
    return [block for block in ics.split("BEGIN:VEVENT\r\n")[1:] if "END:VEVENT" in block]


def _event(ics, title, start):
    return next(
        block
        for block in _events(ics)
        if f"SUMMARY:{title}\r\n" in block and f"DTSTART;TZID=Asia/Shanghai:{start}\r\n" in block
    )


def test_demo_student_course_calendar_export_uses_term_weeks_and_adjustments(client):
    calendar = client.get("/api/course-calendar", params={"student_id": "demo-001"})
    assert calendar.status_code == 200
    data = calendar.json()
    assert data["semester"] == {
        "name": "2026 秋季学期",
        "start": "2026-09-07",
        "end": "2026-12-25",
        "time_zone": "Asia/Shanghai",
    }
    courses = {course["title"]: course for course in data["courses"]}
    assert courses["数据素养"]["teaching_weeks"] == "1-16"
    assert courses["星图设计"]["week_parity"] == "odd"
    assert courses["协作写作"]["week_parity"] == "even"
    assert courses["数字叙事"]["teaching_weeks"] == "2,4,6,8,10,12,14,16"
    assert [item["action"] for item in data["adjustments"]] == ["move", "cancel"]

    response = client.post(
        "/api/course-calendar/export",
        json={"student_id": "demo-001", "reminder_minutes": 10},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    assert response.headers["content-disposition"].endswith('.ics"')
    ics = response.text
    assert "TZID:Asia/Shanghai\r\n" in ics
    assert "X-WR-TIMEZONE:Asia/Shanghai\r\n" in ics
    assert "X-LIC-LOCATION:Asia/Shanghai\r\n" in ics

    events = _events(ics)
    ordinary = _event(ics, "数据素养", "20260907T090000")
    assert "DTEND;TZID=Asia/Shanghai:20260907T103000\r\n" in ordinary
    assert "LOCATION:星轨教学楼 101\r\n" in ordinary
    assert "TRIGGER:-PT10M\r\n" in ordinary

    assert _event(ics, "星图设计", "20260909T140000")
    assert not any("DTSTART;TZID=Asia/Shanghai:20260916T140000\r\n" in block for block in events)
    assert _event(ics, "协作写作", "20260918T100000")
    assert not any("DTSTART;TZID=Asia/Shanghai:20260911T100000\r\n" in block for block in events)
    assert _event(ics, "数字叙事", "20260915T130000")
    assert not any("DTSTART;TZID=Asia/Shanghai:20260922T130000\r\n" in block for block in events)

    moved = _event(ics, "数据素养", "20261006T090000")
    assert "DTEND;TZID=Asia/Shanghai:20261006T103000\r\n" in moved
    assert "LOCATION:星轨教学楼 101\r\n" in moved
    assert not any("DTSTART;TZID=Asia/Shanghai:20261005T090000\r\n" in block for block in events)
    assert not any("DTSTART;TZID=Asia/Shanghai:20261102T090000\r\n" in block for block in events)
    assert all("TRIGGER:-PT10M\r\n" in block for block in events)

    no_reminder = client.post("/api/course-calendar/export", json={"student_id": "demo-001"})
    assert no_reminder.status_code == 200
    assert "BEGIN:VALARM" not in no_reminder.text
    thirty_minute_reminder = client.post(
        "/api/course-calendar/export",
        json={"student_id": "demo-001", "reminder_minutes": 30},
    )
    assert thirty_minute_reminder.status_code == 200
    assert "TRIGGER:-PT30M\r\n" in thirty_minute_reminder.text
    assert client.post(
        "/api/course-calendar/export",
        json={"student_id": "demo-001", "reminder_minutes": 20},
    ).status_code == 422


def test_saved_timetable_snapshot_takes_priority_and_applies_exceptions(client):
    snapshot = {
        "options": {
            "termStart": "2026-10-05",
            "termEnd": "2026-12-31",
            "teachingWeeks": 8,
            "timeZone": "Asia/Shanghai",
        },
        "meetings": [
            {"id": "weekly", "course": "常规课程", "weekday": 1, "start": "09:00", "end": "10:00", "room": "新楼 301", "weeks": None},
            {"id": "odd", "course": "单周课程", "weekday": 2, "start": "10:00", "end": "11:00", "room": "东楼 202", "weeks": None, "parity": "odd"},
            {"id": "even", "course": "双周课程", "weekday": 3, "start": "13:00", "end": "14:00", "room": "西楼 103", "weeks": None, "parity": "even"},
            {"id": "selected", "course": "指定周课程", "weekday": 4, "start": "15:00", "end": "16:00", "room": "中楼 405", "weeks": [1, 3, 6]},
        ],
        "exclusions": [{"date": "2026-10-20", "reason": "校庆停课"}],
        "adjustments": [{
            "schedule_id": "weekly", "action": "move", "original_date": "2026-10-12",
            "date": "2026-10-13", "start": "08:30", "end": "09:30",
            "building": "新楼", "classroom": "302", "reason": "调课",
        }],
    }
    response = client.post(
        "/api/course-calendar/export",
        json={"student_id": "missing-student", "reminder_minutes": 30, "timetable_snapshot": snapshot},
    )
    assert response.status_code == 200
    ics = response.text

    assert "DTSTART;TZID=Asia/Shanghai:20261005T090000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261006T100000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261014T130000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261008T150000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261022T150000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261112T150000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261013T083000\r\n" in ics
    assert "LOCATION:新楼 302\r\n" in ics
    assert "TRIGGER:-PT30M\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261020T100000\r\n" not in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261012T090000\r\n" not in ics
    assert "DTSTART;TZID=Asia/Shanghai:20261130T090000\r\n" not in ics


def test_preview_and_export_skip_missing_weeks_and_filter_final_event_dates(client):
    store = client.app.state.store
    with store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            ("week-choice", "测试学期", "2026-09-07", "2026-09-25", "Asia/Shanghai"),
        )
        db.executemany(
            "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (90, "week-choice", 1, "course", "每周课", "orbit-101", "09:00", "10:00", None),
                (91, "week-choice", 3, "course", "单周课", "orbit-204", "10:00", "11:00", None),
                (92, "week-choice", 5, "course", "指定周课", "light-201", "13:00", "14:00", None),
            ],
        )
        db.execute(
            """INSERT INTO course_schedule_adjustments
               (id, student_id, schedule_id, action, original_date, date, reason)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (90, "week-choice", 90, "move", "2026-09-07", "2026-09-15", "调课"),
        )

    calendar = client.get("/api/course-calendar", params={"student_id": "week-choice"})
    assert calendar.status_code == 200
    assert all(course["weeks_required"] for course in calendar.json()["courses"])

    preview = client.post(
        "/api/course-calendar/preview",
        json={
            "student_id": "week-choice",
            "export_start": "2026-09-09",
            "export_end": "2026-09-18",
        },
    )
    assert preview.status_code == 200
    assert preview.json()["events"] == []
    assert {item["course"] for item in preview.json()["skipped"]} == {
        "每周课", "单周课", "指定周课",
    }
    assert all("缺少教学周设置" in item["reason"] for item in preview.json()["skipped"])

    export_without_selections = client.post(
        "/api/course-calendar/export",
        json={"student_id": "week-choice"},
    )
    assert export_without_selections.status_code == 200
    assert _events(export_without_selections.text) == []

    invalid_selection = client.post(
        "/api/course-calendar/export",
        json={"student_id": "week-choice", "week_selections": {"999": "weekly"}},
    )
    assert invalid_selection.status_code == 422

    response = client.post(
        "/api/course-calendar/export",
        json={
            "student_id": "week-choice",
            "export_start": "2026-09-09",
            "export_end": "2026-09-18",
            "week_selections": {"90": "weekly", "91": "odd", "92": [2]},
        },
    )
    assert response.status_code == 200
    ics = response.text
    assert "DTSTART;TZID=Asia/Shanghai:20260909T100000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20260915T090000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20260914T090000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20260918T130000\r\n" in ics
    assert "DTSTART;TZID=Asia/Shanghai:20260907T090000\r\n" not in ics
    assert "DTSTART;TZID=Asia/Shanghai:20260925T130000\r\n" not in ics


def test_preview_skips_incomplete_makeup_and_keeps_its_saved_reason(client):
    store = client.app.state.store
    with store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            ("adjustment-test", "测试学期", "2026-09-07", "2026-09-25", "Asia/Shanghai"),
        )
        db.execute(
            """INSERT INTO course_schedule_adjustments
               (id, student_id, action, date, title, reason)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (100, "adjustment-test", "add", "2026-09-15", "临时补课", "教室和时间待确认"),
        )

    preview = client.post(
        "/api/course-calendar/preview",
        json={
            "student_id": "adjustment-test",
            "export_start": "2026-09-07",
            "export_end": "2026-09-25",
        },
    )
    assert preview.status_code == 200
    assert preview.json()["events"] == []
    assert preview.json()["skipped"] == [{
        "course": "临时补课",
        "reason": "调课记录不完整，已跳过：补课记录需要填写开始和结束时间。（记录说明：教室和时间待确认）",
    }]

    exported = client.post("/api/course-calendar/export", json={"student_id": "adjustment-test"})
    assert exported.status_code == 200
    assert _events(exported.text) == []


def test_move_without_time_overrides_uses_course_times(client):
    store = client.app.state.store
    with store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            ("move-test", "测试学期", "2026-09-07", "2026-09-25", "Asia/Shanghai"),
        )
        db.execute(
            "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (101, "move-test", 1, "course", "调课课程", "orbit-101", "09:00", "10:00", None),
        )
        db.execute(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks) VALUES (?, ?)",
            (101, "1-3"),
        )
        db.execute(
            """INSERT INTO course_schedule_adjustments
               (id, student_id, schedule_id, action, original_date, date, reason)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (101, "move-test", 101, "move", "2026-09-07", "2026-09-08", "原教室临时关闭"),
        )

    preview = client.post(
        "/api/course-calendar/preview",
        json={
            "student_id": "move-test",
            "export_start": "2026-09-08",
            "export_end": "2026-09-08",
        },
    )
    assert preview.status_code == 200
    assert preview.json()["events"] == [{
        "date": "2026-09-08",
        "start": "09:00",
        "end": "10:00",
        "title": "调课课程",
        "location": "星轨教学楼 101",
    }]


def test_preview_and_export_skip_course_with_missing_time(client):
    store = client.app.state.store
    with store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            ("missing-time", "测试学期", "2026-09-07", "2026-09-25", "Asia/Shanghai"),
        )
        db.execute(
            "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (102, "missing-time", 1, "course", "时间未定课程", "orbit-101", "", "10:00", None),
        )
        db.execute(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks) VALUES (?, ?)",
            (102, "1-3"),
        )

    preview = client.post(
        "/api/course-calendar/preview",
        json={
            "student_id": "missing-time",
            "export_start": "2026-09-07",
            "export_end": "2026-09-25",
        },
    )
    assert preview.status_code == 200
    assert preview.json()["events"] == []
    assert preview.json()["skipped"] == [{
        "course": "时间未定课程",
        "reason": "缺少课程开始或结束时间，无法确定课程时间。",
    }]

    exported = client.post("/api/course-calendar/export", json={"student_id": "missing-time"})
    assert exported.status_code == 200
    assert _events(exported.text) == []


def test_empty_timetable_preview_and_export_have_no_events(client):
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            ("empty-calendar", "测试学期", "2026-09-07", "2026-09-25", "Asia/Shanghai"),
        )

    preview = client.post(
        "/api/course-calendar/preview",
        json={
            "student_id": "empty-calendar",
            "export_start": "2026-09-07",
            "export_end": "2026-09-25",
        },
    )
    assert preview.status_code == 200
    assert preview.json()["events"] == []

    exported = client.post("/api/course-calendar/export", json={"student_id": "empty-calendar"})
    assert exported.status_code == 200
    assert _events(exported.text) == []
