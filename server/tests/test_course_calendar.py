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


def test_course_calendar_adjustments_do_not_join_another_students_schedule(client):
    store = client.app.state.store
    with store.connection(write=True) as db:
        db.execute(
            """INSERT INTO course_schedule_adjustments
               (id, student_id, schedule_id, action, original_date, date, reason)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (99, "demo-002", 1, "move", "2026-10-05", "2026-10-06", "数据隔离回归"),
        )

    response = client.get("/api/course-calendar", params={"student_id": "demo-002"})

    assert response.status_code == 200
    adjustment = next(item for item in response.json()["adjustments"] if item["id"] == 99)
    assert adjustment["title"] is None
    assert adjustment["start"] is None
    assert adjustment["end"] is None
    assert adjustment["building"] is None
    assert adjustment["classroom"] is None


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


def test_export_requires_per_course_weeks_and_filters_final_event_dates(client):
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

    missing_selection = client.post(
        "/api/course-calendar/export",
        json={"student_id": "week-choice"},
    )
    assert missing_selection.status_code == 422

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
