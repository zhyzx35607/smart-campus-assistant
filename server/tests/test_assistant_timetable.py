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


def _insert_timetable(client, student_id, courses):
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)",
            (student_id, "助手课表测试学期", "2026-09-07", "2026-09-13", "Asia/Shanghai"),
        )
        for course_id, title, weekday, start, end in courses:
            room_id = f"assistant-room-{course_id}"
            db.execute(
                "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
                (room_id, "星轨教学楼", f"{course_id}室", 40),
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
