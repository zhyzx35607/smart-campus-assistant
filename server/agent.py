"""Offline intent router and strictly bounded optional function selection."""

import re
import unicodedata
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import ValidationError

from smart_campus_assistant.course_calendar_export import expand_course_events

from .course_calendar import build_calendar_download, get_course_calendar
from .knowledge import Knowledge
from .models import (
    Booking,
    Classrooms,
    CourseSearch,
    LostSearch,
    LostWrite,
    Policy,
    Schedule,
)
from .provider import ProviderError
from .services import (
    ToolError,
    book_study_room,
    find_empty_classrooms,
    post_lost_item,
    query_course_schedule,
    search_course_schedule,
    search_lost_and_found,
)
from .timetable_conflicts import find_timetable_conflicts

POLICY = "search_campus_policy"
SCHEDULE = "query_course_schedule"
COURSE_SEARCH = "search_course_schedule"
CLASSROOMS = "find_empty_classrooms"
BOOKING = "book_study_room"
LOST_SEARCH = "search_lost_and_found"
LOST_WRITE = "post_lost_item"
COURSE_CALENDAR_EXPORT = "export_course_calendar_ics"
NEXT_CLASS = "query_next_class"
TOOLS = {
    POLICY: (Policy, None, "Search official campus policy articles."),
    SCHEDULE: (Schedule, query_course_schedule, "Read the selected demo student's schedule."),
    COURSE_SEARCH: (
        CourseSearch,
        search_course_schedule,
        "Search the selected student's courses by course title or teacher name.",
    ),
    CLASSROOMS: (Classrooms, find_empty_classrooms, "List free classrooms during a specified interval."),
    BOOKING: (Booking, book_study_room, "Manage study room reservations."),
    LOST_SEARCH: (LostSearch, search_lost_and_found, "Search public lost-and-found entries."),
    LOST_WRITE: (LostWrite, post_lost_item, "Manage lost-and-found entries."),
}
MODEL_TOOLS = {POLICY, SCHEDULE, COURSE_SEARCH, CLASSROOMS, LOST_SEARCH}
DAYS = dict(zip("一二三四五六日", range(1, 8), strict=True))
DAYS["天"] = 7
WEEKDAY_NAMES = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")


class Agent:
    def __init__(self, store, provider, clock=None):
        self.store = store
        self.provider = provider
        self.knowledge = Knowledge(provider)
        self.clock = clock if clock is not None else (lambda: datetime.now(UTC))

    def dispatch(self, name, arguments):
        if name not in TOOLS:
            raise ToolError(404, "该工具不在允许列表中。")
        model, handler, _ = TOOLS[name]
        args = model.model_validate(arguments)
        write = (name == BOOKING and args.action != "list") or name == LOST_WRITE
        with self.store.connection(write=write) as db:
            if name == POLICY:
                return self.knowledge.search(db, args.query)
            return handler(db, args)

    def decide(self, message, student_id):
        if is_course_calendar_export_request(message):
            return course_calendar_export_route(student_id)
        if is_next_class_request(message):
            return next_class_route(student_id)
        if is_explicit_course_search_request(message):
            return course_search_route(message, student_id)
        if self.provider.chat_model:
            schemas = [
                {"type": "function", "function": {"name": name, "description": description,
                                                "parameters": model.model_json_schema()}}
                for name, (model, _, description) in TOOLS.items() if name in MODEL_TOOLS
            ]
            try:
                selection = self.provider.select_tool(message, schemas)
                if selection:
                    name, arguments = selection
                    if isinstance(name, str) and name in MODEL_TOOLS:
                        if (
                            name == COURSE_SEARCH
                            and not is_explicit_course_search_request(message)
                            and is_schedule_request(message)
                        ):
                            return offline_route(message, student_id)
                        if name == SCHEDULE:
                            arguments["student_id"] = student_id
                        if name == COURSE_SEARCH:
                            return course_search_route(message, student_id)
                        if name == POLICY:
                            arguments = {"query": message}
                        TOOLS[name][0].model_validate(arguments)
                        return name, arguments, None
            except (ProviderError, ValidationError):
                pass
        return offline_route(message, student_id)

    def chat(self, message, student_id):
        name, args, prompt = self.decide(message, student_id)
        if prompt:
            return {"answer": prompt, "citations": [], "tool": name, "data": None}
        if name == NEXT_CLASS:
            with self.store.connection() as db:
                calendar = get_course_calendar(db, args["student_id"])
            return next_class_response(calendar, self.clock())
        if name == COURSE_CALENDAR_EXPORT:
            with self.store.connection() as db:
                calendar = get_course_calendar(db, args["student_id"])
            if calendar is None:
                return {
                    "answer": "当前学期尚未设置个人课表，暂时无法导出日历文件。",
                    "citations": [],
                    "tool": name,
                    "data": None,
                }
            try:
                content = build_calendar_download(calendar, 0)
            except (TypeError, ValueError) as error:
                detail = str(error)
                if detail not in {
                    "当前课表没有课程，暂无可导出的课程。",
                    "课程缺少完整的上课时间，请补充开始时间和结束时间后再导出。",
                    "所选日期范围内没有可导出的课程。",
                }:
                    detail = "当前课表信息不完整，暂时无法生成整学期日历文件。"
                return {
                    "answer": detail,
                    "citations": [],
                    "tool": name,
                    "data": None,
                }
            if "BEGIN:VEVENT" not in content:
                return {
                    "answer": "当前学期没有可导出的实际上课场次，暂时无法生成日历文件。",
                    "citations": [],
                    "tool": name,
                    "data": None,
                }
            filename = f"course-calendar-{calendar['semester']['start']}.ics"
            download_url = f"/api/course-calendar/export?student_id={args['student_id']}"
            return {
                "answer": "已生成个人课表整学期日历文件，请点击下方链接下载。",
                "citations": [],
                "tool": name,
                "data": {"download_url": download_url, "filename": filename},
            }
        data = self.dispatch(name, args)
        if name == POLICY:
            return {**data, "tool": name, "data": None}
        if name == SCHEDULE:
            with self.store.connection() as db:
                calendar = get_course_calendar(db, args["student_id"])
            conflicts = find_timetable_conflicts(calendar)
            if args.get("weekday") is not None:
                conflicts = [
                    conflict for conflict in conflicts if conflict["weekday"] == args["weekday"]
                ]
            answer = format_schedule_answer(data.get("items", []), conflicts, calendar is None)
            return {"answer": answer, "citations": [], "tool": name, "data": data}
        if name == COURSE_SEARCH:
            items = data.get("items", [])
            answer = format_course_search_answer(items, args.get("query", ""))
            return {"answer": answer, "citations": [], "tool": name, "data": data}
        found = len(data.get("items", []))
        answer = {
            CLASSROOMS: f"找到 {found} 间当前时段可用的教室。",
            BOOKING: "请在研讨间列表选择时段，再提交或取消预约。",
            LOST_SEARCH: f"找到 {found} 条失物招领记录。",
        }[name]
        return {"answer": answer, "citations": [], "tool": name, "data": data}


def format_schedule_answer(items, conflicts, calendar_missing):
    lines = []
    if items:
        lines.append("课表安排：")
        by_weekday = {}
        for item in items:
            by_weekday.setdefault(item["weekday"], []).append(item)
        for weekday in sorted(by_weekday):
            weekday_name = WEEKDAY_NAMES[weekday - 1] if 1 <= weekday <= 7 else f"星期{weekday}"
            lines.append(f"{weekday_name}：")
            ordered_items = sorted(
                by_weekday[weekday],
                key=lambda entry: (entry["start"], entry["end"], entry["title"]),
            )
            for item in ordered_items:
                location = " ".join(filter(None, (item.get("building"), item.get("classroom"))))
                details = []
                if item.get("date"):
                    details.append(item["date"])
                if location:
                    details.append(location)
                if item.get("kind") == "exam":
                    details.append("考试")
                suffix = f"（{'，'.join(details)}）" if details else ""
                lines.append(f"- {item['start']}–{item['end']} {item['title']}{suffix}")
    else:
        lines.append("未查询到符合条件的课程或考试安排。")

    if conflicts:
        lines.append(f"发现 {len(conflicts)} 次课程时间重叠：")
        for conflict in conflicts:
            weekday_name = WEEKDAY_NAMES[conflict["weekday"] - 1]
            courses = "；".join(
                f"{course['title']}（{course['start']}–{course['end']}，{course['location']}）"
                for course in conflict["courses"]
            )
            lines.append(
                f"- {conflict['date']}（{weekday_name}）{conflict['overlap_start']}–"
                f"{conflict['overlap_end']} 重叠：{courses}"
            )
    elif calendar_missing:
        lines.append("当前学期尚未设置课程日历，无法检查课程冲突。")
    else:
        lines.append("未发现课表冲突。")
    return "\n".join(lines)


def format_course_search_answer(items, query):
    if not items:
        return f"没有找到与“{query}”匹配的课程或教师信息，请尝试课程名称或教师姓名关键词。"

    lines = [f"找到 {len(items)} 条课程或教师匹配结果："]
    for item in items:
        weekday = item.get("weekday")
        if isinstance(weekday, int) and 1 <= weekday <= 7:
            weekday = WEEKDAY_NAMES[weekday - 1]
        elif weekday and not str(weekday).startswith(("星期", "周")):
            weekday = f"星期{weekday}"
        weekday = weekday or "未提供"
        location = " ".join(filter(None, (item.get("building"), item.get("classroom")))) or "未提供"
        teacher = item.get("teacher_name") or "未提供"
        date = f"；日期：{item['date']}" if item.get("date") else ""
        lines.append(
            f"- 课程：{item.get('title') or '未命名课程'}；教师：{teacher}；"
            f"星期：{weekday}；时间：{item.get('start', '未提供')}–{item.get('end', '未提供')}；"
            f"地点：{location}{date}"
        )
    return "\n".join(lines)


def offline_route(message, student_id):
    lower = message.casefold()
    if is_course_calendar_export_request(message):
        return course_calendar_export_route(student_id)
    if is_next_class_request(message):
        return next_class_route(student_id)
    if is_explicit_course_search_request(message):
        return course_search_route(message, student_id)
    if any(term in lower for term in ("政策", "规定", "办法", "policy", "rules")):
        return POLICY, {"query": message}, None
    if is_schedule_request(message):
        day = re.search(r"(?:星期|周)([一二三四五六日天])", message)
        args = {"student_id": student_id}
        if day:
            args["weekday"] = DAYS[day[1]]
        if "考试" in message or "exam" in lower:
            args["kind"] = "exam"
        prompt = None if student_id else "查询课表或考试安排需要先填写演示学号，例如 demo-001。"
        return SCHEDULE, args, prompt
    if is_course_search_request(message):
        args = {"student_id": student_id, "query": canonical_course_search_query(message)}
        prompt = None if student_id else "课程或教师查询需要先填写学号，例如 demo-001。"
        return COURSE_SEARCH, args, prompt
    if any(term in lower for term in ("空教室", "空闲教室", "empty classroom")):
        dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", message)
        times = re.findall(r"\b\d{2}:\d{2}\b", message)
        if dates and len(times) >= 2:
            capacity = re.search(r"(\d+)\s*人", message)
            building = next((value for value in ("星轨教学楼", "晨光教学楼") if value in message), None)
            args = {"date": dates[0], "start": times[0], "end": times[1],
                    "capacity": int(capacity[1]) if capacity else 1, "building": building}
            try:
                Classrooms.model_validate(args)
                return CLASSROOMS, args, None
            except ValidationError:
                pass
        return CLASSROOMS, {}, "请提供日期和起止时间，例如 2027-03-01 09:00 至 10:00。"
    if ("研讨间" in message and "预约" in message
            and not any(word in message for word in ("怎么", "如何", "多久", "最多"))):
        return BOOKING, {"action": "list", "student_id": student_id}, None
    if any(term in lower for term in ("失物招领", "lost and found")) and "如何" not in message:
        query = re.sub(r"^(?:查询|搜索|查找)?\s*(?:失物招领|lost and found)\s*[:：]?\s*", "", message, flags=re.IGNORECASE)
        return LOST_SEARCH, {"query": query or None}, None
    return POLICY, {"query": message}, None


def is_course_search_request(message):
    if any(term in message for term in ("课程", "教师", "老师", "查课", "找课", "搜课")):
        return True
    has_weekday = re.search(r"(?:星期|周)[一二三四五六日天]", message)
    has_class_reference = any(term in message for term in ("课", "课程", "教师", "老师"))
    if has_weekday and has_class_reference:
        return True
    has_time_or_place = any(
        term in message for term in ("上午", "下午", "晚上", "几点", "时间", "地点", "教学楼", "教室")
    )
    return bool(has_time_or_place and has_class_reference)


def is_explicit_course_search_request(message):
    has_search_action = any(
        term in message
        for term in ("搜索", "搜寻", "查找", "查一查", "找一下", "找一找", "找出", "搜一下", "找")
    )
    has_course_reference = any(
        term in message for term in ("课程", "课程", "教师", "老师", "查课", "找课", "搜课")
    )
    return has_search_action and has_course_reference


def is_course_calendar_export_request(message):
    normalized = unicodedata.normalize("NFKC", message).casefold()
    has_export_action = any(term in normalized for term in ("导出", "下载", "export"))
    has_schedule_reference = any(term in normalized for term in ("课表", "课程表", "课程安排"))
    has_calendar_file_reference = "日历文件" in normalized or "ics" in normalized
    return has_export_action and (has_schedule_reference or has_calendar_file_reference)


def course_calendar_export_route(student_id):
    prompt = None if student_id else "导出个人课表需要先填写学号，例如 demo-001。"
    return COURSE_CALENDAR_EXPORT, {"student_id": student_id}, prompt


def is_next_class_request(message):
    normalized = unicodedata.normalize("NFKC", message).casefold()
    return any(
        phrase in normalized
        for phrase in (
            "下一节什么课",
            "下一节是什么课",
            "下一节课",
            "下节课",
            "下一堂课",
            "下堂课",
            "下一门课",
            "接下来上什么课",
            "接下来有什么课",
            "现在在上什么课",
            "next class",
            "next course",
            "upcoming class",
        )
    )


def next_class_route(student_id):
    prompt = None if student_id else "查询下一节课需要先填写学号，例如 demo-001。"
    return NEXT_CLASS, {"student_id": student_id}, prompt


def next_class_response(calendar, now):
    if calendar is None:
        return {
            "answer": "当前学期尚未设置个人课表，暂时无法查询下一节课。",
            "citations": [],
            "tool": NEXT_CLASS,
            "data": None,
        }

    semester = calendar["semester"]
    time_zone = semester["time_zone"]
    try:
        zone = ZoneInfo(time_zone)
    except (TypeError, ValueError, ZoneInfoNotFoundError):
        return {
            "answer": "当前课表的时区未设置或无效，暂时无法判断下一节课时间。",
            "citations": [],
            "tool": NEXT_CLASS,
            "data": {"time_zone": time_zone, "ongoing": [], "upcoming": []},
        }
    local_now = now.replace(tzinfo=zone) if now.tzinfo is None else now.astimezone(zone)
    events = expand_course_events(
        calendar["courses"],
        semester["start"],
        semester["end"],
        calendar.get("adjustments", []),
    )
    if not events:
        return {
            "answer": "当前课表没有课程，暂无下一节课安排。",
            "citations": [],
            "tool": NEXT_CLASS,
            "data": {"time_zone": time_zone, "ongoing": [], "upcoming": []},
        }

    event_times = [
        (
            event,
            datetime.combine(event.date, time.fromisoformat(event.start), tzinfo=zone),
            datetime.combine(event.date, time.fromisoformat(event.end), tzinfo=zone),
        )
        for event in events
    ]
    ongoing_events = [item for item in event_times if item[1] <= local_now < item[2]]
    future_events = [item for item in event_times if item[1] > local_now]
    conflicts = find_timetable_conflicts(calendar)
    if ongoing_events:
        ongoing_events = sorted(ongoing_events, key=lambda item: (item[1], item[2], item[0].course))
    earliest_event = min(future_events, key=lambda item: (item[1], item[2], item[0].course), default=None)
    upcoming_events = [] if earliest_event is None else conflicting_next_class_events(
        earliest_event, future_events, conflicts
    )
    ongoing = [format_next_class_item(item[0]) for item in ongoing_events]
    upcoming = [format_next_class_item(item[0]) for item in upcoming_events]

    answer_lines = []
    if ongoing:
        answer_lines.append("正在进行：")
        answer_lines.extend(format_next_class_line(item) for item in ongoing)
        if has_timetable_conflict(ongoing_events, conflicts):
            answer_lines.append("提醒：以上课程存在时间冲突，请核对课表。")
    if upcoming:
        answer_lines.append("下一节课：")
        answer_lines.extend(format_next_class_line(item) for item in upcoming)
        if has_timetable_conflict(upcoming_events, conflicts):
            answer_lines.append("提醒：以上课程存在时间冲突，请核对课表。")
    else:
        answer_lines.append("本学期没有后续课程安排。")

    return {
        "answer": "\n".join(answer_lines),
        "citations": [],
        "tool": NEXT_CLASS,
        "data": {"time_zone": time_zone, "ongoing": ongoing, "upcoming": upcoming},
    }


def format_next_class_item(event):
    weekday = WEEKDAY_NAMES[event.date.isoweekday() - 1]
    return {
        "title": event.course,
        "date": event.date.isoformat(),
        "weekday": weekday,
        "start": event.start,
        "end": event.end,
        "location": event.room or "地点未提供",
    }


def format_next_class_line(item):
    return (
        f"- {item['title']}（{item['date']} {item['weekday']} {item['start']}–{item['end']}；"
        f"地点：{item['location']}）"
    )


def conflicting_next_class_events(anchor, future_events, conflicts):
    anchor_event = anchor[0]
    anchor_signature = next_class_event_signature(anchor_event)
    candidate_signatures = {anchor_signature}
    for conflict in conflicts:
        if conflict["date"] != anchor_event.date.isoformat():
            continue
        conflict_signatures = {
            (
                course["title"],
                course["start"],
                course["end"],
                course["location"] or "",
            )
            for course in conflict["courses"]
        }
        if anchor_signature in conflict_signatures:
            candidate_signatures.update(conflict_signatures)

    return [
        item
        for item in future_events
        if item[0].date == anchor_event.date
        and next_class_event_signature(item[0]) in candidate_signatures
    ]


def has_timetable_conflict(events, conflicts):
    candidate_signatures = {next_class_event_signature(item[0]) for item in events}
    dates = {item[0].date.isoformat() for item in events}
    return any(
        conflict["date"] in dates
        and len(
            candidate_signatures
            & {
                (
                    course["title"],
                    course["start"],
                    course["end"],
                    course["location"] or "",
                )
                for course in conflict["courses"]
            }
        )
        >= 2
        for conflict in conflicts
    )


def next_class_event_signature(event):
    return event.course, event.start, event.end, event.room or ""


def is_schedule_request(message):
    lower = message.casefold()
    return (
        "课表" in message
        or "课程安排" in message
        or "schedule" in lower
        or any(term in message for term in ("考试安排", "考试时间"))
    )


def course_search_route(message, student_id):
    args = {"student_id": student_id, "query": canonical_course_search_query(message)}
    prompt = None if student_id else "课程或教师查询需要先填写学号，例如 demo-001。"
    return COURSE_SEARCH, args, prompt


def canonical_course_search_query(message):
    query = unicodedata.normalize("NFKC", message).casefold().strip()
    prefixes = (
        "麻烦帮我", "能不能帮我", "请帮我", "请帮忙", "帮我", "帮忙", "麻烦你", "麻烦",
        "请问", "我想要", "我想", "能不能", "可以", "请",
    )
    actions = (
        "搜寻", "查一查", "找一下", "找一找", "找下", "搜一下", "搜一搜", "搜下", "查一下", "搜索", "查找",
        "查看", "查询", "查", "找", "搜",
    )
    entity_prefix_pattern = re.compile(
        r"^(?:课程名称|课程名|课程|科目|任课教师(?:姓名|名字)?|授课教师(?:姓名|名字)?|"
        r"教师(?:姓名|名字)?|老师(?:姓名|名字)?|教师|老师)\s*[:：]?\s*"
    )
    course_name_pattern = re.compile(r"^(?:课程名称|课程名|科目)\s*(?:是|为|叫做|叫|[:：])\s*")
    suffix_pattern = re.compile(
        r"(?:的)?(?:上课)?(?:时间和地点|时间地点|时间|地点|课程安排|课程表|课表|课程|课)"
        r"(?:信息|详情|情况)?"
    )
    teacher_suffix_pattern = re.compile(r"(?:老师|教師|教师|教授|先生)(?:的)?$")

    changed = True
    while changed:
        changed = False
        for prefix in prefixes:
            if query.startswith(prefix):
                query = query[len(prefix):].strip()
                changed = True
                break
        for action in actions:
            if query.startswith(action):
                query = query[len(action):].strip()
                changed = True
                break
        course_name = course_name_pattern.match(query)
        if course_name:
            query = query[course_name.end():].strip()
            suffix = suffix_pattern.search(query)
            if suffix:
                query = query[:suffix.start()].strip()
            changed = True
            continue
        cleaned = entity_prefix_pattern.sub("", query).strip()
        if cleaned != query:
            query = cleaned
            changed = True
        cleaned = suffix_pattern.sub("", query).strip()
        if cleaned != query:
            query = cleaned
            changed = True
        cleaned = teacher_suffix_pattern.sub("", query).strip()
        if cleaned != query:
            query = cleaned
            changed = True

    query = re.sub(r"^[\s，,。.!！?？:：、]+|[\s，,。.!！?？:：、]+$", "", query)
    return query or unicodedata.normalize("NFKC", message).strip()
