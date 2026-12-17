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
