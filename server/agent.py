"""Offline intent router and strictly bounded optional function selection."""

import re

from pydantic import ValidationError

from .course_calendar import get_course_calendar
from .knowledge import Knowledge
from .models import Booking, Classrooms, LostSearch, LostWrite, Policy, Schedule
from .provider import ProviderError
from .services import (
    ToolError,
    book_study_room,
    find_empty_classrooms,
    post_lost_item,
    query_course_schedule,
    search_lost_and_found,
)
from .timetable_conflicts import find_timetable_conflicts

POLICY = "search_campus_policy"
SCHEDULE = "query_course_schedule"
CLASSROOMS = "find_empty_classrooms"
BOOKING = "book_study_room"
LOST_SEARCH = "search_lost_and_found"
LOST_WRITE = "post_lost_item"
TOOLS = {
    POLICY: (Policy, None, "Search official campus policy articles."),
    SCHEDULE: (Schedule, query_course_schedule, "Read the selected demo student's schedule."),
    CLASSROOMS: (Classrooms, find_empty_classrooms, "List free classrooms during a specified interval."),
    BOOKING: (Booking, book_study_room, "Manage study room reservations."),
    LOST_SEARCH: (LostSearch, search_lost_and_found, "Search public lost-and-found entries."),
    LOST_WRITE: (LostWrite, post_lost_item, "Manage lost-and-found entries."),
}
MODEL_TOOLS = {POLICY, SCHEDULE, CLASSROOMS, LOST_SEARCH}
DAYS = dict(zip("一二三四五六日", range(1, 8), strict=True))
DAYS["天"] = 7
WEEKDAY_NAMES = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")


class Agent:
    def __init__(self, store, provider):
        self.store = store
        self.provider = provider
        self.knowledge = Knowledge(provider)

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
                        if name == SCHEDULE:
                            arguments["student_id"] = student_id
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


def offline_route(message, student_id):
    lower = message.casefold()
    if any(term in lower for term in ("政策", "规定", "办法", "policy", "rules")):
        return POLICY, {"query": message}, None
    if (
        "课表" in message
        or "课程安排" in message
        or "schedule" in lower
        or any(term in message for term in ("考试安排", "考试时间"))
    ):
        day = re.search(r"(?:星期|周)([一二三四五六日天])", message)
        args = {"student_id": student_id}
        if day:
            args["weekday"] = DAYS[day[1]]
        if "考试" in message or "exam" in lower:
            args["kind"] = "exam"
        prompt = None if student_id else "查询课表或考试安排需要先填写演示学号，例如 demo-001。"
        return SCHEDULE, args, prompt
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
