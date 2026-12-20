"""个人周课表 ICS 导出的真实接口回归测试。"""


def _insert_calendar(client, student_id, courses, term_end="2026-09-20"):
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            (student_id, "ICS 导出测试学期", "2026-09-07", term_end, "Asia/Shanghai"),
        )
        for course_id, title, weekday, start, end, room in courses:
            room_id = f"ics-export-room-{course_id}"
            db.execute(
                "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
                (room_id, "星轨教学楼", room, 40),
            )
            db.execute(
                "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (course_id, student_id, weekday, "course", title, room_id, start, end, None),
            )


def _events(ics):
    return [block for block in ics.split("BEGIN:VEVENT\r\n")[1:] if "END:VEVENT" in block]


def test_user_weekly_ics_export_has_event_fields_timezone_and_selected_week(client):
    student_id = "weekly-ics"
    _insert_calendar(
        client,
        student_id,
        [
            (1201, "算法基础", 1, "09:00", "10:30", "A101"),
            (1202, "数据实验", 3, "13:00", "14:00", "B202"),
        ],
    )

    response = client.post(
        "/api/course-calendar/export",
        json={"student_id": student_id, "week_selections": {"1201": [2], "1202": [1]}},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    assert response.headers["content-disposition"].endswith('.ics"')
    ics = response.text
    for timezone_field in (
        "TZID:Asia/Shanghai\r\n",
        "X-WR-TIMEZONE:Asia/Shanghai\r\n",
        "X-LIC-LOCATION:Asia/Shanghai\r\n",
    ):
        assert timezone_field in ics

    events = _events(ics)
    assert len(events) == 2
    assert any(
        "SUMMARY:算法基础\r\n" in event
        and "DTSTART;TZID=Asia/Shanghai:20260914T090000\r\n" in event
        and "DTEND;TZID=Asia/Shanghai:20260914T103000\r\n" in event
        and "LOCATION:星轨教学楼 A101\r\n" in event
        and "UID:" in event
        and "DTSTAMP:" in event
        for event in events
    )
    assert any(
        "SUMMARY:数据实验\r\n" in event
        and "DTSTART;TZID=Asia/Shanghai:20260909T130000\r\n" in event
        and "DTEND;TZID=Asia/Shanghai:20260909T140000\r\n" in event
        and "LOCATION:星轨教学楼 B202\r\n" in event
        for event in events
    )
    assert all("DTSTART;TZID=Asia/Shanghai:20260907T090000\r\n" not in event for event in events)
    assert all("DTSTART;TZID=Asia/Shanghai:20260916T130000\r\n" not in event for event in events)


def test_user_weekly_ics_export_explains_when_student_has_no_courses(client):
    student_id = "weekly-ics-empty"
    _insert_calendar(client, student_id, [])

    response = client.post("/api/course-calendar/export", json={"student_id": student_id})

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert any(phrase in detail for phrase in ("没有课程", "暂无课程", "没有可导出的课程", "课表为空"))


def test_user_weekly_ics_export_explains_when_class_time_is_missing(client):
    student_id = "weekly-ics-missing-time"
    _insert_calendar(client, student_id, [(1203, "缺少时间的课程", 1, "", "10:00", "C303")])

    response = client.post(
        "/api/course-calendar/export",
        json={"student_id": student_id, "week_selections": {"1203": "weekly"}},
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert any(phrase in detail for phrase in ("开始时间", "结束时间", "上课时间", "课程时间"))


def test_get_weekly_ics_export_filters_selected_week_and_honors_week_parity(client):
    student_id = "weekly-ics-get-weeks"
    _insert_calendar(
        client,
        student_id,
        [
            (1301, "每周课程", 1, "09:00", "10:00", "A101"),
            (1302, "单周课程", 2, "10:00", "11:00", "B202"),
            (1303, "双周课程", 3, "13:00", "14:00", "C303"),
        ],
        term_end="2026-09-27",
    )
    with client.app.state.store.connection(write=True) as db:
        db.executemany(
            "INSERT INTO course_week_patterns VALUES (?, ?, ?)",
            [(1301, "weekly", None), (1302, "odd", "odd"), (1303, "even", "even")],
        )

    first_week = client.get(
        "/api/course-calendar/export", params={"student_id": student_id, "week": 1}
    )
    second_week = client.get(
        "/api/course-calendar/export", params={"student_id": student_id, "week": 2}
    )

    assert first_week.status_code == 200
    assert second_week.status_code == 200
    assert "week-1.ics" in first_week.headers["content-disposition"]
    assert "week-2.ics" in second_week.headers["content-disposition"]
    first_events = _events(first_week.text)
    second_events = _events(second_week.text)
    assert len(first_events) == 2
    assert any("SUMMARY:每周课程\r\n" in event and "DTSTART;TZID=Asia/Shanghai:20260907T090000\r\n" in event for event in first_events)
    assert any("SUMMARY:单周课程\r\n" in event and "DTSTART;TZID=Asia/Shanghai:20260908T100000\r\n" in event for event in first_events)
    assert all("双周课程" not in event for event in first_events)
    assert len(second_events) == 2
    assert any("SUMMARY:每周课程\r\n" in event and "DTSTART;TZID=Asia/Shanghai:20260914T090000\r\n" in event for event in second_events)
    assert any("SUMMARY:双周课程\r\n" in event and "DTSTART;TZID=Asia/Shanghai:20260916T130000\r\n" in event for event in second_events)
    assert all("单周课程" not in event for event in second_events)
    assert all("20260907" not in event and "20260908" not in event for event in second_events)


def test_get_weekly_ics_export_explains_when_selected_week_is_empty(client):
    student_id = "weekly-ics-get-empty-week"
    _insert_calendar(client, student_id, [(1304, "单周课程", 2, "10:00", "11:00", "B202")])
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_week_patterns VALUES (?, ?, ?)",
            (1304, "odd", "odd"),
        )

    response = client.get(
        "/api/course-calendar/export", params={"student_id": student_id, "week": 2}
    )

    assert response.status_code == 422
    assert "所选日期范围内没有可导出的课程" in response.json()["detail"]


def test_get_weekly_ics_export_explains_when_adjustment_date_is_missing(client):
    student_id = "weekly-ics-get-missing-date"
    _insert_calendar(client, student_id, [(1305, "调课课程", 1, "09:00", "10:00", "A101")])
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            """INSERT INTO course_schedule_adjustments
               (id, student_id, schedule_id, action, date, reason)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (1305, student_id, 1305, "move", "2026-09-08", "测试缺少原日期"),
        )

    response = client.get(
        "/api/course-calendar/export", params={"student_id": student_id, "week": 1}
    )

    assert response.status_code == 422
    assert "停课或调课记录需要填写原上课日期" in response.json()["detail"]


def test_get_weekly_ics_export_explains_when_class_time_is_missing(client):
    student_id = "weekly-ics-get-missing-time"
    _insert_calendar(client, student_id, [(1306, "缺少时间的课程", 1, "", "10:00", "A101")])

    response = client.get(
        "/api/course-calendar/export", params={"student_id": student_id, "week": 1}
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert any(phrase in detail for phrase in ("开始时间", "结束时间", "上课时间", "课程时间"))


def test_get_weekly_ics_export_rejects_invalid_times_without_modifying_timetable(client):
    student_id = "weekly-ics-invalid-time"
    _insert_calendar(client, student_id, [(1307, "无效时间课程", 1, "9:00", "10:00", "A101")])
    store = client.app.state.store

    def scheduled_course():
        with store.connection() as db:
            return tuple(db.execute("SELECT * FROM schedule WHERE student_id = ?", (student_id,)).fetchone())

    before = scheduled_course()
    response = client.get(
        "/api/course-calendar/export", params={"student_id": student_id, "week": 1}
    )

    assert response.status_code == 422
    assert "HH:MM" in response.json()["detail"]
    assert scheduled_course() == before


def test_get_weekly_ics_export_rejects_reversed_times_without_modifying_timetable(client):
    student_id = "weekly-ics-reversed-time"
    _insert_calendar(client, student_id, [(1308, "倒序时间课程", 1, "10:00", "09:00", "A101")])
    store = client.app.state.store

    def scheduled_course():
        with store.connection() as db:
            return tuple(db.execute("SELECT * FROM schedule WHERE student_id = ?", (student_id,)).fetchone())

    before = scheduled_course()
    response = client.get(
        "/api/course-calendar/export", params={"student_id": student_id, "week": 1}
    )

    assert response.status_code == 422
    assert "开始时间必须早于结束时间" in response.json()["detail"]
    assert scheduled_course() == before


def test_get_weekly_ics_export_does_not_modify_timetable(client):
    student_id = "demo-001"
    store = client.app.state.store

    def timetable_state():
        with store.connection() as db:
            return (
                tuple(tuple(row) for row in db.execute(
                    "SELECT * FROM course_calendar_terms WHERE student_id = ?", (student_id,)
                )),
                tuple(tuple(row) for row in db.execute(
                    "SELECT * FROM schedule WHERE student_id = ? ORDER BY id", (student_id,)
                )),
                tuple(tuple(row) for row in db.execute(
                    """SELECT p.* FROM course_week_patterns AS p
                       JOIN schedule AS s ON s.id = p.schedule_id
                       WHERE s.student_id = ? ORDER BY p.schedule_id""",
                    (student_id,),
                )),
                tuple(tuple(row) for row in db.execute(
                    "SELECT * FROM course_schedule_adjustments WHERE student_id = ? ORDER BY id",
                    (student_id,),
                )),
            )

    before = timetable_state()
    response = client.get(
        "/api/course-calendar/export", params={"student_id": student_id, "week": 1}
    )
    after = timetable_state()

    assert response.status_code == 200
    assert before == after
