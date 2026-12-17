"""真实 /api/chat 课表答复的回归测试。"""

from server.agent import SCHEDULE, offline_route

STUDENT_ID = "assistant-timetable"


def test_offline_router_recognizes_course_schedule_phrasing():
    for message in ("请查询课程安排", "请查询我的本周课程安排"):
        assert offline_route(message, "demo-001") == (
            SCHEDULE,
            {"student_id": "demo-001"},
            None,
        )


def _insert_timetable(client, student_id, courses, semester_end="2026-09-13", time_zone="Asia/Shanghai"):
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            (student_id, "助手课表测试学期", "2026-09-07", semester_end, time_zone),
        )
        for course in courses:
            course_id, title, weekday, start, end = course[:5]
            building, classroom = course[5] if len(course) > 5 else (
                "星轨教学楼",
                f"{course_id}室",
            )
            room_id = f"assistant-room-{course_id}"
            db.execute(
                "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
                (room_id, building, classroom, 40),
            )
            db.execute(
                "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (course_id, student_id, weekday, "course", title, room_id, start, end, None),
            )


def _chat(client, message, student_id=STUDENT_ID):
    response = client.post("/api/chat", json={"message": message, "student_id": student_id})
    assert response.status_code == 200
    return response.json()


def test_chat_presents_chinese_weekly_schedule_by_weekday_and_start_time(client):
    _insert_timetable(client, STUDENT_ID, [
        (981, "星期三设计课", 3, "14:00", "15:00"),
        (982, "星期一第二课", 1, "11:00", "12:00"),
        (983, "星期一第一课", 1, "09:00", "10:00"),
        (984, "星期五写作课", 5, "10:00", "11:00"),
    ])

    result = _chat(client, "请查看我的本周课表")

    assert result["tool"] == "query_course_schedule"
    assert [item["title"] for item in result["data"]["items"]] == [
        "星期一第一课", "星期一第二课", "星期三设计课", "星期五写作课",
    ]
    answer = result["answer"]
    for weekday in ("星期一", "星期三", "星期五"):
        assert weekday in answer or weekday.replace("星期", "周") in answer
    course_positions = [answer.index(title) for title in (
        "星期一第一课", "星期一第二课", "星期三设计课", "星期五写作课",
    )]
    assert course_positions == sorted(course_positions)
    assert answer.index("09:00") < answer.index("11:00")


def test_chat_explains_overlapping_courses_and_overlap_interval(client):
    student_id = "assistant-overlap"
    _insert_timetable(client, student_id, [
        (991, "算法基础", 1, "09:00", "10:30"),
        (992, "概率统计", 1, "10:00", "11:00"),
    ])

    result = _chat(client, "请检查我的课表有没有时间冲突", student_id)

    answer = result["answer"]
    assert "算法基础" in answer
    assert "概率统计" in answer
    assert "2026-09-07（星期一）10:00–10:30 重叠" in answer


def test_chat_limits_conflicts_to_the_requested_weekday(client):
    student_id = "assistant-weekday-conflicts"
    _insert_timetable(client, student_id, [
        (993, "周一算法", 1, "09:00", "10:30"),
        (994, "周一统计", 1, "10:00", "11:00"),
        (995, "周二设计", 2, "13:00", "14:30"),
        (996, "周二写作", 2, "14:00", "15:00"),
    ])

    result = _chat(client, "请查看我的周一课表有没有时间冲突", student_id)

    assert {item["weekday"] for item in result["data"]["items"]} == {1}
    assert "周一算法" in result["answer"]
    assert "周一统计" in result["answer"]
    assert "周二设计" not in result["answer"]
    assert "周二写作" not in result["answer"]


def test_chat_clearly_reports_an_empty_weekly_schedule(client):
    result = _chat(client, "请查询我的本周课表", "assistant-empty")

    assert result["data"]["items"] == []
    answer = result["answer"]
    assert any(phrase in answer for phrase in (
        "没有课程", "暂无课程", "尚无课程", "课表为空", "未查询到符合条件",
    ))
    assert "找到 0 条" not in answer


def test_chat_clearly_reports_no_timetable_conflicts(client):
    student_id = "assistant-no-conflict"
    _insert_timetable(client, student_id, [
        (1001, "上午课程甲", 1, "09:00", "10:00"),
        (1002, "上午课程乙", 1, "10:00", "11:00"),
    ])

    result = _chat(client, "请检查我的课表有没有时间冲突", student_id)

    answer = result["answer"]
    assert any(phrase in answer for phrase in (
        "没有冲突", "未发现冲突", "未发现课表冲突", "无冲突", "没有重叠",
    ))


def test_chat_exports_personal_course_calendar_ics(client):
    _insert_timetable(client, STUDENT_ID, [
        (1011, "个人课表 ICS 测试课程", 1, "09:00", "10:30"),
    ])

    result = _chat(client, "请导出我的个人课表为 ICS")

    assert result["tool"] == "export_course_calendar_ics"
    download_url = result["data"]["download_url"]
    assert download_url == f"/api/course-calendar/export?student_id={STUDENT_ID}"

    response = client.get(download_url)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    assert "SUMMARY:个人课表 ICS 测试课程\r\n" in response.text
    assert "DTSTART;TZID=Asia/Shanghai:20260907T090000\r\n" in response.text
    assert "DTEND;TZID=Asia/Shanghai:20260907T103000\r\n" in response.text
    assert "LOCATION:星轨教学楼 1011室\r\n" in response.text


def test_chat_explains_personal_course_calendar_export_when_schedule_is_empty(client):
    student_id = "assistant-empty-export"
    _insert_timetable(client, student_id, [])

    result = _chat(client, "请导出我的个人课表为 ICS", student_id)

    assert result["tool"] == "export_course_calendar_ics"
    assert any(phrase in result["answer"] for phrase in (
        "没有课程", "暂无可导出的课程", "没有可导出的课程", "课表为空",
    ))
    assert not (result["data"] or {}).get("download_url")


def test_chat_explains_missing_course_time_when_exporting_personal_calendar(client):
    student_id = "assistant-missing-time-export"
    _insert_timetable(client, student_id, [
        (1012, "缺少时间的课表课程", 1, "", "10:00"),
    ])

    result = _chat(client, "请导出我的个人课表为 ICS", student_id)

    assert result["tool"] == "export_course_calendar_ics"
    assert "课程" in result["answer"]
    assert "开始时间" in result["answer"]
    assert "结束时间" in result["answer"]
    assert not (result["data"] or {}).get("download_url")


def _freeze_assistant_time(monkeypatch, value):
    from datetime import datetime

    import server.agent as assistant_agent

    fixed = datetime.fromisoformat(value)

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return fixed.replace(tzinfo=None)
            return fixed.astimezone(tz)

    monkeypatch.setattr(assistant_agent, "datetime", FrozenDateTime)


def _next_class_chat(client, student_id):
    result = _chat(client, "我下一节什么课？", student_id)
    assert result["tool"] == "query_next_class"
    return result


def test_chat_returns_next_personal_class_with_local_date_time_and_location(client, monkeypatch):
    student_id = "assistant-next-future"
    _insert_timetable(client, student_id, [
        (1101, "下一节数据课", 1, "09:00", "10:00"),
        (1102, "稍后设计课", 1, "11:00", "12:00"),
        (1103, "次日写作课", 2, "13:00", "14:00"),
    ])
    _freeze_assistant_time(monkeypatch, "2026-09-07T08:30:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "下一节数据课" in result["answer"]
    assert "2026-09-07" in result["answer"]
    assert "星期一" in result["answer"] or "周一" in result["answer"]
    assert "09:00" in result["answer"]
    assert "10:00" in result["answer"]
    assert "星轨教学楼" in result["answer"]
    assert "1101室" in result["answer"]
    assert "稍后设计课" not in result["answer"]
    assert "次日写作课" not in result["answer"]


def test_chat_treats_an_ongoing_class_as_the_current_next_class(client, monkeypatch):
    student_id = "assistant-next-ongoing"
    _insert_timetable(client, student_id, [
        (1111, "正在进行的课程", 1, "09:00", "10:00"),
        (1112, "下一时段课程", 1, "10:30", "11:30"),
    ])
    _freeze_assistant_time(monkeypatch, "2026-09-07T09:30:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "正在进行的课程" in result["answer"]
    assert "09:00" in result["answer"]
    assert "10:00" in result["answer"]
    assert "下一时段课程" in result["answer"]
    assert result["answer"].index("正在进行：") < result["answer"].index("下一节课：")
    assert [item["title"] for item in result["data"]["ongoing"]] == ["正在进行的课程"]
    assert [item["title"] for item in result["data"]["upcoming"]] == ["下一时段课程"]


def test_chat_explains_no_later_class_when_a_class_is_already_ongoing(client, monkeypatch):
    student_id = "assistant-next-ongoing-last"
    _insert_timetable(client, student_id, [
        (1113, "正在进行的最后一节课", 1, "09:00", "10:00"),
    ])
    _freeze_assistant_time(monkeypatch, "2026-09-07T09:30:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "正在进行的最后一节课" in result["answer"]
    assert "本学期没有后续课程安排" in result["answer"]
    assert result["data"]["upcoming"] == []


def test_chat_reports_all_courses_tied_for_the_next_overlapping_slot(client, monkeypatch):
    student_id = "assistant-next-overlap"
    _insert_timetable(client, student_id, [
        (1121, "重叠课程甲", 1, "09:00", "10:30"),
        (1122, "重叠课程乙", 1, "09:30", "11:00"),
        (1123, "稍后课程丙", 1, "11:30", "12:30"),
    ])
    _freeze_assistant_time(monkeypatch, "2026-09-07T08:00:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "重叠课程甲" in result["answer"]
    assert "重叠课程乙" in result["answer"]
    assert "稍后课程丙" not in result["answer"]
    assert "时间冲突" in result["answer"]
    assert {item["title"] for item in result["data"]["upcoming"]} == {"重叠课程甲", "重叠课程乙"}


def test_chat_scopes_next_class_to_the_requested_student(client, monkeypatch):
    student_id = "assistant-next-owner"
    _insert_timetable(client, student_id, [
        (1131, "本人的下一节课", 1, "10:00", "11:00"),
    ])
    _insert_timetable(client, "assistant-next-other", [
        (1132, "其他学生的更早课程", 1, "09:00", "10:00"),
    ])
    _freeze_assistant_time(monkeypatch, "2026-09-07T08:00:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "本人的下一节课" in result["answer"]
    assert "其他学生的更早课程" not in result["answer"]


def test_chat_reports_next_class_without_inventing_a_room(client, monkeypatch):
    student_id = "assistant-next-no-room"
    _insert_timetable(client, student_id, [
        (1141, "未安排教室的课程", 1, "09:00", "10:00", ("", "")),
    ])
    _freeze_assistant_time(monkeypatch, "2026-09-07T08:00:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "未安排教室的课程" in result["answer"]
    assert "09:00" in result["answer"]
    assert "None" not in result["answer"]
    assert "星轨教学楼" not in result["answer"]


def test_chat_clearly_reports_when_no_future_class_event_exists(client, monkeypatch):
    student_id = "assistant-next-empty"
    _insert_timetable(client, student_id, [])
    _freeze_assistant_time(monkeypatch, "2026-09-07T08:00:00+08:00")

    result = _next_class_chat(client, student_id)

    assert any(phrase in result["answer"] for phrase in (
        "没有后续课程", "没有即将开始的课程", "暂无后续课程", "暂无即将开始的课程",
        "没有下一节课", "暂无下一节课",
    ))


def test_chat_finds_next_alternating_week_occurrence(client, monkeypatch):
    student_id = "assistant-next-alternating"
    _insert_timetable(
        client,
        student_id,
        [(1151, "隔周课程", 1, "09:00", "10:00")],
        semester_end="2026-09-21",
    )
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_week_patterns (schedule_id, teaching_weeks, week_parity) VALUES (?, ?, ?)",
            (1151, "", "even"),
        )
    _freeze_assistant_time(monkeypatch, "2026-09-07T08:00:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "隔周课程" in result["answer"]
    assert "2026-09-14" in result["answer"]
    assert result["data"]["upcoming"][0]["date"] == "2026-09-14"


def test_chat_falls_forward_to_a_course_on_the_next_day(client, monkeypatch):
    student_id = "assistant-next-day"
    _insert_timetable(client, student_id, [
        (1161, "次日课程", 2, "08:30", "09:30"),
    ])
    _freeze_assistant_time(monkeypatch, "2026-09-07T17:00:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "次日课程" in result["answer"]
    assert "2026-09-08" in result["answer"]
    assert result["data"]["upcoming"][0]["date"] == "2026-09-08"


def test_chat_reports_no_remaining_events_after_the_semester_last_class(client, monkeypatch):
    student_id = "assistant-next-no-remaining"
    _insert_timetable(client, student_id, [
        (1171, "本学期最后一节课", 1, "09:00", "10:00"),
    ])
    _freeze_assistant_time(monkeypatch, "2026-09-07T10:00:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "本学期最后一节课" not in result["answer"]
    assert result["data"]["upcoming"] == []
    assert any(phrase in result["answer"] for phrase in ("没有后续课程", "暂无后续课程"))


def test_chat_reports_when_no_personal_calendar_is_configured(client):
    result = _next_class_chat(client, "assistant-no-calendar")

    assert result["data"] is None
    assert "尚未设置个人课表" in result["answer"]


def test_chat_reports_an_invalid_calendar_time_zone(client, monkeypatch):
    student_id = "assistant-next-invalid-time-zone"
    _insert_timetable(
        client,
        student_id,
        [(1181, "时区无效课程", 1, "09:00", "10:00")],
        time_zone="Not/A_Real_Zone",
    )
    _freeze_assistant_time(monkeypatch, "2026-09-07T08:00:00+08:00")

    result = _next_class_chat(client, student_id)

    assert "时区未设置或无效" in result["answer"]
    assert result["data"]["time_zone"] == "Not/A_Real_Zone"
    assert result["data"]["upcoming"] == []


def test_api_chat_accepts_exact_next_class_and_location_phrases_with_injected_clock(tmp_path):
    from datetime import datetime

    from fastapi.testclient import TestClient

    from server.main import create_app

    student_id = "assistant-next-clock-injected"
    app = create_app(
        tmp_path / "next-class.sqlite3",
        clock=lambda: datetime.fromisoformat("2026-09-07T08:00:00+08:00"),
    )
    with TestClient(app) as client:
        _insert_timetable(
            client,
            student_id,
            [(1182, "时钟注入课程", 1, "09:00", "10:00")],
        )

        next_class = _chat(client, "下一节什么课", student_id)
        location = _chat(client, "下节课在哪", student_id)

    assert next_class["tool"] == "query_next_class"
    assert "时钟注入课程" in next_class["answer"]
    assert "09:00" in next_class["answer"]
    assert "星轨教学楼" in location["answer"]
