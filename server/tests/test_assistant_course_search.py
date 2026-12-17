"""真实 /api/chat 课程与教师搜索的回归测试。"""

from server.agent import Agent, COURSE_SEARCH, SCHEDULE, canonical_course_search_query, offline_route


SEARCH_TOOL = "search_course_schedule"
COURSE_STUDENT_ID = "course-search-student"


def test_course_search_query_extracts_keywords_and_preserves_filters():
    assert canonical_course_search_query("帮我搜索数据结构课程的上课时间和地点") == "数据结构"
    assert canonical_course_search_query("请搜索周亦宁老师的课程安排") == "周亦宁"
    assert canonical_course_search_query("查找课程高等数学的课表") == "高等数学"
    assert canonical_course_search_query("查找教师林老师的课表") == "林"
    assert canonical_course_search_query("查找教师姓名：周亦宁") == "周亦宁"
    assert canonical_course_search_query("找李老师的课表") == "李"
    assert canonical_course_search_query("请搜索周三09:00星轨教学楼数据结构课程") == (
        "周三09:00星轨教学楼数据结构"
    )


def test_offline_course_search_route_uses_canonical_keyword():
    assert offline_route("请搜索周亦宁老师的课程安排", COURSE_STUDENT_ID) == (
        COURSE_SEARCH,
        {"student_id": COURSE_STUDENT_ID, "query": "周亦宁"},
        None,
    )

    assert offline_route("找李老师的课表", COURSE_STUDENT_ID) == (
        COURSE_SEARCH,
        {"student_id": COURSE_STUDENT_ID, "query": "李"},
        None,
    )


def test_offline_course_search_route_accepts_long_natural_language():
    message = f"请搜索课程名称为数据结构的课程安排：{'请提供详细时间和地点说明' * 10}"
    name, arguments, prompt = offline_route(message, COURSE_STUDENT_ID)

    assert name == COURSE_SEARCH
    assert arguments["query"] == "数据结构"
    assert prompt is None


def test_model_course_search_route_canonicalizes_and_preserves_week_schedule_intent():
    class StubProvider:
        chat_model = "test-model"

        def select_tool(self, message, schemas):
            return SEARCH_TOOL, {}

    agent = Agent(None, StubProvider())

    assert agent.decide("帮我搜索数据结构课程的上课时间和地点", COURSE_STUDENT_ID) == (
        COURSE_SEARCH,
        {"student_id": COURSE_STUDENT_ID, "query": "数据结构"},
        None,
    )
    assert agent.decide("请查询我的本周课程安排", COURSE_STUDENT_ID) == (
        SCHEDULE,
        {"student_id": COURSE_STUDENT_ID},
        None,
    )


def test_model_schedule_selection_cannot_override_explicit_teacher_search():
    class StubProvider:
        chat_model = "test-model"

        def select_tool(self, message, schemas):
            return SCHEDULE, {"weekday": 3}

    agent = Agent(None, StubProvider())

    assert agent.decide("找李老师的课表", COURSE_STUDENT_ID) == (
        COURSE_SEARCH,
        {"student_id": COURSE_STUDENT_ID, "query": "李"},
        None,
    )


def test_model_policy_selection_cannot_override_explicit_course_search():
    class StubProvider:
        chat_model = "test-model"

        def select_tool(self, message, schemas):
            return "search_campus_policy", {"query": message}

    agent = Agent(None, StubProvider())

    assert agent.decide("找下教师张老师的课程安排", COURSE_STUDENT_ID) == (
        COURSE_SEARCH,
        {"student_id": COURSE_STUDENT_ID, "query": "张"},
        None,
    )


def _insert_course(
    client,
    student_id,
    schedule_id,
    title,
    weekday,
    start,
    end,
    building,
    classroom,
    teacher_name,
):
    room_id = f"course-search-room-{schedule_id}"
    with client.app.state.store.connection(write=True) as db:
        db.execute(
            "INSERT INTO classrooms (id, building, name, capacity) VALUES (?, ?, ?, ?)",
            (room_id, building, classroom, 40),
        )
        db.execute(
            "INSERT INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (schedule_id, student_id, weekday, "course", title, room_id, start, end, None),
        )
        db.execute(
            "INSERT INTO schedule_instructors(schedule_id, instructor_name) VALUES (?, ?)",
            (schedule_id, teacher_name),
        )


def _chat(client, message, student_id=COURSE_STUDENT_ID):
    response = client.post("/api/chat", json={"message": message, "student_id": student_id})
    assert response.status_code == 200
    return response.json()


def _assert_course_item(item, *, title, weekday, start, end, building, classroom, teacher_name):
    assert {
        "title": item["title"],
        "weekday": item["weekday"],
        "start": item["start"],
        "end": item["end"],
        "building": item["building"],
        "classroom": item["classroom"],
        "teacher_name": item["teacher_name"],
    } == {
        "title": title,
        "weekday": weekday,
        "start": start,
        "end": end,
        "building": building,
        "classroom": classroom,
        "teacher_name": teacher_name,
    }


def _assert_answer_shows_schedule(result, *, weekday, start, end, building, classroom):
    answer = result["answer"]
    weekday_names = {
        1: ("星期一", "周一"),
        2: ("星期二", "周二"),
        3: ("星期三", "周三"),
        4: ("星期四", "周四"),
        5: ("星期五", "周五"),
        6: ("星期六", "周六"),
        7: ("星期日", "周日", "星期天", "周天"),
    }
    assert any(name in answer for name in weekday_names[weekday])
    assert start in answer
    assert end in answer
    assert building in answer
    assert classroom in answer


def test_chat_searches_course_by_name_and_displays_time_and_location(client):
    _insert_course(
        client,
        COURSE_STUDENT_ID,
        2101,
        "数据结构",
        2,
        "09:00",
        "10:30",
        "星轨教学楼",
        "A201",
        "林知远",
    )

    result = _chat(client, "帮我搜索数据结构课程的上课时间和地点")

    assert result["tool"] == SEARCH_TOOL
    assert len(result["data"]["items"]) == 1
    _assert_course_item(
        result["data"]["items"][0],
        title="数据结构",
        weekday=2,
        start="09:00",
        end="10:30",
        building="星轨教学楼",
        classroom="A201",
        teacher_name="林知远",
    )
    _assert_answer_shows_schedule(
        result,
        weekday=2,
        start="09:00",
        end="10:30",
        building="星轨教学楼",
        classroom="A201",
    )


def test_chat_searches_courses_by_teacher_name(client):
    _insert_course(
        client,
        COURSE_STUDENT_ID,
        2102,
        "数据库系统",
        4,
        "13:30",
        "15:00",
        "晨光教学楼",
        "B304",
        "周亦宁",
    )

    result = _chat(client, "请搜索周亦宁老师的课程安排")

    assert result["tool"] == SEARCH_TOOL
    assert len(result["data"]["items"]) == 1
    _assert_course_item(
        result["data"]["items"][0],
        title="数据库系统",
        weekday=4,
        start="13:30",
        end="15:00",
        building="晨光教学楼",
        classroom="B304",
        teacher_name="周亦宁",
    )
    assert "周亦宁" in result["answer"]
    _assert_answer_shows_schedule(
        result,
        weekday=4,
        start="13:30",
        end="15:00",
        building="晨光教学楼",
        classroom="B304",
    )


def test_chat_explains_when_course_search_has_no_matches_in_chinese(client):
    result = _chat(client, "请搜索不存在的量子考古学课程")

    assert result["tool"] == SEARCH_TOOL
    assert result["data"]["items"] == []
    assert any(phrase in result["answer"] for phrase in (
        "没有找到", "未找到", "没有匹配", "暂无符合", "没有符合条件", "未查询到",
    ))


def test_chat_course_search_is_isolated_by_student_id(client):
    _insert_course(
        client,
        "course-search-owner",
        2103,
        "操作系统",
        1,
        "10:00",
        "11:30",
        "星轨教学楼",
        "C101",
        "赵一帆",
    )
    _insert_course(
        client,
        "course-search-other",
        2104,
        "操作系统",
        5,
        "15:00",
        "16:30",
        "晨光教学楼",
        "C505",
        "孙明月",
    )

    owner_result = _chat(client, "请搜索操作系统课程安排", "course-search-owner")
    other_result = _chat(client, "请搜索操作系统课程安排", "course-search-other")

    assert owner_result["tool"] == other_result["tool"] == SEARCH_TOOL
    assert len(owner_result["data"]["items"]) == 1
    assert len(other_result["data"]["items"]) == 1
    assert owner_result["data"]["items"][0]["teacher_name"] == "赵一帆"
    assert owner_result["data"]["items"][0]["classroom"] == "C101"
    assert other_result["data"]["items"][0]["teacher_name"] == "孙明月"
    assert other_result["data"]["items"][0]["classroom"] == "C505"
