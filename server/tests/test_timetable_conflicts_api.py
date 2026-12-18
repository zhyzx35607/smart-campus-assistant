def _insert_calendar(client, student_id, courses, *, semester_end="2026-09-07"):
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            (student_id, "冲突测试学期", "2026-09-07", semester_end, "Asia/Shanghai"),
        )
        for course_id, title, building, classroom, start, end in courses:
            room_id = f"conflict-room-{course_id}"
            db.execute(
                "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
                (room_id, building, classroom, 40),
            )
            db.execute(
                "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (course_id, student_id, 1, "course", title, room_id, start, end, None),
            )


def test_course_calendar_conflicts_returns_occurrence_and_both_courses(client):
    _insert_calendar(
        client,
        "conflict-student",
        [
            (901, "算法基础", "星轨教学楼", "A101", "09:00", "10:30"),
            (902, "概率统计", "星图教学楼", "B202", "10:00", "11:00"),
            (903, "数据实验", "星海教学楼", "C303", "11:00", "12:00"),
        ],
    )

    response = client.get(
        "/api/course-calendar/conflicts", params={"student_id": "conflict-student"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "semester": {
            "name": "冲突测试学期",
            "start": "2026-09-07",
            "end": "2026-09-07",
            "time_zone": "Asia/Shanghai",
        },
        "conflict_count": 1,
        "conflicts": [
            {
                "date": "2026-09-07",
                "weekday": 1,
                "overlap_start": "10:00",
                "overlap_end": "10:30",
                "courses": [
                    {
                        "title": "算法基础",
                        "start": "09:00",
                        "end": "10:30",
                        "location": "星轨教学楼 A101",
                    },
                    {
                        "title": "概率统计",
                        "start": "10:00",
                        "end": "11:00",
                        "location": "星图教学楼 B202",
                    },
                ],
            }
        ],
    }


def test_adjacent_courses_do_not_create_conflicts(client):
    _insert_calendar(
        client,
        "adjacent-student",
        [
            (911, "课程甲", "星轨教学楼", "A101", "09:00", "10:00"),
            (912, "课程乙", "星图教学楼", "B202", "10:00", "11:00"),
        ],
    )

    response = client.get(
        "/api/course-calendar/conflicts", params={"student_id": "adjacent-student"}
    )

    assert response.status_code == 200
    assert response.json()["conflict_count"] == 0
    assert response.json()["conflicts"] == []

    weekly_response = client.get(
        "/api/course-calendar/conflicts",
        params={"student_id": "adjacent-student", "week": 1},
    )

    assert weekly_response.status_code == 200
    assert weekly_response.json()["course_count"] == 2
    assert weekly_response.json()["conflict_count"] == 0
    assert weekly_response.json()["conflicts"] == []


def test_course_calendar_conflicts_expands_week_patterns_and_applies_cancellation(client):
    _insert_calendar(
        client,
        "recurring-student",
        [
            (921, "指定周课程", "星轨教学楼", "A101", "09:00", "10:00"),
            (922, "单周课程", "星图教学楼", "B202", "09:30", "10:30"),
        ],
        semester_end="2026-09-21",
    )

    with client.app.state.store.connection(write=True) as db:
        db.executemany(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity) VALUES (?, ?, ?)",
            [(921, "1,3", None), (922, "", "odd")],
        )
        db.execute(
            """INSERT INTO course_schedule_adjustments
               (id, student_id, schedule_id, action, original_date, date, reason)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (9201, "recurring-student", 922, "cancel", "2026-09-07", "2026-09-07", "停课"),
        )

    response = client.get(
        "/api/course-calendar/conflicts", params={"student_id": "recurring-student"}
    )

    assert response.status_code == 200
    assert response.json() == {
        "semester": {
            "name": "冲突测试学期",
            "start": "2026-09-07",
            "end": "2026-09-21",
            "time_zone": "Asia/Shanghai",
        },
        "conflict_count": 1,
        "conflicts": [
            {
                "date": "2026-09-21",
                "weekday": 1,
                "overlap_start": "09:30",
                "overlap_end": "10:00",
                "courses": [
                    {
                        "title": "指定周课程",
                        "start": "09:00",
                        "end": "10:00",
                        "location": "星轨教学楼 A101",
                    },
                    {
                        "title": "单周课程",
                        "start": "09:30",
                        "end": "10:30",
                        "location": "星图教学楼 B202",
                    },
                ],
            }
        ],
    }

    weekly_response = client.get(
        "/api/course-calendar/conflicts",
        params={"student_id": "recurring-student", "week": 3},
    )

    assert weekly_response.status_code == 200
    assert weekly_response.json() == {
        "semester": {
            "name": "冲突测试学期",
            "start": "2026-09-07",
            "end": "2026-09-21",
            "time_zone": "Asia/Shanghai",
        },
        "week": 3,
        "week_start": "2026-09-21",
        "week_end": "2026-09-27",
        "course_count": 2,
        "conflict_count": 1,
        "conflicts": [
            {
                "date": "2026-09-21",
                "weekday": 1,
                "overlap_start": "09:30",
                "overlap_end": "10:00",
                "courses": [
                    {
                        "title": "指定周课程",
                        "start": "09:00",
                        "end": "10:00",
                        "location": "星轨教学楼 A101",
                    },
                    {
                        "title": "单周课程",
                        "start": "09:30",
                        "end": "10:30",
                        "location": "星图教学楼 B202",
                    },
                ],
            }
        ],
    }

    empty_week_response = client.get(
        "/api/course-calendar/conflicts",
        params={"student_id": "recurring-student", "week": 2},
    )

    assert empty_week_response.status_code == 200
    assert empty_week_response.json()["course_count"] == 0
    assert empty_week_response.json()["conflict_count"] == 0
    assert empty_week_response.json()["conflicts"] == []

    out_of_range_response = client.get(
        "/api/course-calendar/conflicts",
        params={"student_id": "recurring-student", "week": 4},
    )

    assert out_of_range_response.status_code == 422
    assert out_of_range_response.json()["detail"] == "教学周超出当前学期范围。"


def test_course_calendar_conflicts_returns_chinese_404_when_calendar_is_missing(client):
    response = client.get(
        "/api/course-calendar/conflicts", params={"student_id": "no-calendar"}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "该学生尚未设置当前学期课表。"
