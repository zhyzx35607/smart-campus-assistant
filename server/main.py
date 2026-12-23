"""HTTP entry point for the Nebula University campus demonstration."""

import os
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from smart_campus_assistant import study_sessions
from smart_campus_assistant.exam_countdown import upcoming_exams
from smart_campus_assistant.exam_schedule import filter_by_date
from smart_campus_assistant.notice_digest import (
    application_guide_to_dict,
    extract_application_guide,
    filter_notices,
    load_notices,
    notice_to_dict,
)

from . import (
    assignment_focus,
    campus_events,
    coursework_deadlines,
    exam_itinerary,
    exam_study_plans,
    study_gap_plans,
    study_groups,
    textbooks,
)
from .agent import Agent
from .assignment_focus import FocusWrite
from .course_calendar import (
    build_calendar_download,
    get_course_calendar,
    get_snapshot_calendar,
    get_teaching_week_range,
)
from .course_notes_api import CourseNoteCreate, CourseNoteUpdate
from .coursework_deadlines import CourseworkCompletion, CourseworkWrite
from .exam_itinerary import ExamItineraryWrite
from .models import (
    CampusEventFavorite,
    CampusEventSearch,
    Chat,
    Comment,
    CourseCalendarExport,
    ExamStudyPlanCreate,
    ExamStudyPlanReschedule,
    ExamStudyPlanUpdate,
    ExamStudyTaskDate,
    ExamStudyTaskUpdate,
    Like,
    LostClaimCreate,
    LostClaimDecision,
    LostFoundCreate,
    LostFoundSearch,
    LostHandoff,
    Post,
    RoomFinder,
    StudyGapPlanCreate,
    StudyGapPlanUpdate,
    StudySessionCreate,
    StudySessionMember,
    TextbookListing,
    TextbookReservation,
    TextbookSeller,
)
from .provider import Provider
from .room_finder_api import search_room_finder
from .services import (
    ToolError,
    add_comment,
    complete_lost_handoff,
    create_lost_claim,
    create_lost_found_item,
    create_post,
    decide_lost_claim,
    like_post,
    list_posts,
    search_lost_found,
)
from .store import Store
from .timetable_conflicts import analyze_timetable_conflicts, find_timetable_conflicts


def create_app(db_path=None, provider=None, clock=None):
    store = Store(db_path or os.getenv("CAMPUS_DB_PATH", ".campus-data/campus.sqlite3"))
    agent = Agent(store, provider or Provider(), clock=clock)

    @asynccontextmanager
    async def lifespan(_):
        store.initialize()
        yield

    application = FastAPI(title="Nebula University Campus Assistant", version="2.0.0", lifespan=lifespan)
    application.state.store = store
    origins = os.getenv("CAMPUS_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    application.add_middleware(
        CORSMiddleware, allow_origins=[value.strip() for value in origins.split(",") if value.strip()],
        allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"],
    )

    @application.exception_handler(ToolError)
    async def tool_error(_: Request, exc: ToolError):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @application.get("/api/health")
    def health():
        with store.connection() as db:
            db.execute("SELECT COUNT(*) FROM policies").fetchone()
        return {"status": "ok"}

    @application.get("/api/notices")
    def notice_list(
        on_date: Annotated[date | None, Query(alias="date")] = None,
        keyword: list[str] | None = Query(default=None),
    ):
        target_date = on_date or date.today()
        selected = filter_notices(load_notices(), keyword or (), target_date)
        return {
            "date": target_date.isoformat(),
            "items": [notice_to_dict(notice) for notice in selected],
        }

    @application.get("/api/notices/{notice_id}/guide")
    def notice_application_guide(notice_id: str):
        notice = next((notice for notice in load_notices() if notice.id == notice_id), None)
        if notice is None:
            raise HTTPException(404, detail="未找到该校园通知。")
        return application_guide_to_dict(extract_application_guide(notice))

    @application.get("/api/campus-events")
    def campus_event_list(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        from_date: str | None = None,
        to_date: str | None = None,
    ):
        try:
            args = CampusEventSearch.model_validate({
                "student_id": student_id,
                "from_date": from_date,
                "to_date": to_date,
            })
        except ValidationError as exc:
            raise HTTPException(422, detail=exc.errors(include_context=False, include_input=False)) from exc
        with store.connection() as db:
            return campus_events.list_events(db, args)

    @application.post("/api/campus-events/{event_id}/favorite")
    def campus_event_favorite(event_id: int, args: CampusEventFavorite):
        with store.connection(write=True) as db:
            return campus_events.add_favorite(db, event_id, args.student_id)

    @application.delete("/api/campus-events/{event_id}/favorite")
    def campus_event_unfavorite(
        event_id: int,
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
    ):
        with store.connection(write=True) as db:
            return campus_events.remove_favorite(db, event_id, student_id)

    @application.post("/api/chat")
    def chat(args: Chat):
        return agent.chat(args.message, args.student_id)

    @application.post("/api/tools/{name}")
    def call_tool(name: str, arguments: dict):
        try:
            return agent.dispatch(name, arguments)
        except ValidationError as exc:
            raise HTTPException(422, detail=exc.errors(include_context=False, include_input=False)) from exc

    @application.get("/api/lost-found/items")
    def lost_found_items(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        query: str | None = Query(default=None, max_length=100),
        area: str | None = Query(default=None, max_length=100),
        from_date: str | None = None,
        to_date: str | None = None,
        status: str | None = Query(default=None),
    ):
        try:
            args = LostFoundSearch.model_validate({
                "student_id": student_id,
                "query": query,
                "area": area,
                "from_date": from_date,
                "to_date": to_date,
                "status": status,
            })
        except ValidationError as exc:
            raise HTTPException(422, detail=exc.errors(include_context=False, include_input=False)) from exc
        with store.connection(write=True) as db:
            return search_lost_found(db, args)

    @application.post("/api/lost-found/items", status_code=201)
    def lost_found_create(args: LostFoundCreate):
        with store.connection(write=True) as db:
            return create_lost_found_item(db, args)

    @application.post("/api/lost-found/items/{item_id}/claims", status_code=201)
    def lost_found_claim(item_id: int, args: LostClaimCreate):
        with store.connection(write=True) as db:
            return create_lost_claim(db, item_id, args)

    @application.post("/api/lost-found/claims/{claim_id}/decision")
    def lost_found_decision(claim_id: int, args: LostClaimDecision):
        with store.connection(write=True) as db:
            return decide_lost_claim(db, claim_id, args)

    @application.post("/api/lost-found/items/{item_id}/handoff")
    def lost_found_handoff(item_id: int, args: LostHandoff):
        with store.connection(write=True) as db:
            return complete_lost_handoff(db, item_id, args)

    @application.get("/api/community/posts")
    def community(tag: str | None = Query(default=None, min_length=1, max_length=20)):
        with store.connection() as db:
            return list_posts(db, tag)

    @application.post("/api/community/posts", status_code=201)
    def publish(args: Post):
        with store.connection(write=True) as db:
            return create_post(db, args)

    @application.post("/api/community/posts/{post_id}/like")
    def like(post_id: int, args: Like):
        with store.connection(write=True) as db:
            return like_post(db, post_id, args)

    @application.post("/api/community/posts/{post_id}/comments", status_code=201)
    def comment(post_id: int, args: Comment):
        with store.connection(write=True) as db:
            return add_comment(db, post_id, args)

    @application.get("/api/exam-study-plans")
    def exam_study_plan_list(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    ):
        with store.connection() as db:
            return exam_study_plans.list_plans(db, student_id)

    @application.get("/api/exam-study-plans/{plan_id}/export")
    def exam_study_plan_export(
        plan_id: int,
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
    ):
        with store.connection() as db:
            content = exam_study_plans.export_plan_ics(db, plan_id, student_id)
        return Response(
            content=content,
            media_type="text/calendar; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="exam-study-plan-{plan_id}.ics"'},
        )

    @application.post("/api/exam-study-plans", status_code=201)
    def exam_study_plan_create(args: ExamStudyPlanCreate):
        with store.connection(write=True) as db:
            return exam_study_plans.create_plan(db, args)

    @application.get("/api/study-sessions/sources")
    def study_session_sources(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    ):
        with store.connection() as db:
            return study_sessions.list_sources(db, student_id)

    @application.get("/api/study-sessions")
    def study_session_tasks(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        on_date: Annotated[date | None, Query(alias="date")] = None,
    ):
        with store.connection() as db:
            return study_sessions.list_tasks(db, student_id, on_date)

    @application.post("/api/study-sessions", status_code=201)
    def study_session_create(args: study_sessions.PlanCreate):
        with store.connection(write=True) as db:
            return study_sessions.create_plan(db, args)

    @application.patch("/api/study-sessions/tasks/{task_id}")
    def study_session_task_completion(task_id: int, args: study_sessions.TaskCompletion):
        with store.connection(write=True) as db:
            return study_sessions.set_task_completion(db, task_id, args)

    @application.patch("/api/study-sessions/tasks/{task_id}/date")
    def study_session_task_date(task_id: int, args: study_sessions.TaskDate):
        with store.connection(write=True) as db:
            return study_sessions.set_task_date(db, task_id, args)

    @application.patch("/api/exam-study-plans/{plan_id}")
    def exam_study_plan_update(plan_id: int, args: ExamStudyPlanUpdate):
        with store.connection(write=True) as db:
            return exam_study_plans.update_availability(db, plan_id, args)

    @application.get("/api/study-gap-plans")
    def study_gap_plan_list(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        start_date: str | None = Query(default=None),
        end_date: str | None = Query(default=None),
    ):
        try:
            first = date.fromisoformat(start_date) if start_date else None
            last = date.fromisoformat(end_date) if end_date else None
        except ValueError as error:
            raise HTTPException(422, "日期格式必须为 YYYY-MM-DD。") from error
        with store.connection() as db:
            return study_gap_plans.list_plans(db, student_id, first, last)

    @application.post("/api/study-gap-plans", status_code=201)
    def study_gap_plan_create(args: StudyGapPlanCreate):
        with store.connection(write=True) as db:
            return study_gap_plans.create_plan(db, args)

    @application.patch("/api/study-gap-plans/{plan_id}")
    def study_gap_plan_update(plan_id: int, args: StudyGapPlanUpdate):
        with store.connection(write=True) as db:
            return study_gap_plans.update_plan(db, plan_id, args)

    @application.delete("/api/study-gap-plans/{plan_id}")
    def study_gap_plan_delete(
        plan_id: int,
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
    ):
        with store.connection(write=True) as db:
            return study_gap_plans.delete_plan(db, plan_id, student_id)

    @application.post("/api/exam-study-plans/{plan_id}/reschedule")
    def exam_study_plan_reschedule(plan_id: int, args: ExamStudyPlanReschedule):
        with store.connection(write=True) as db:
            return exam_study_plans.reschedule_plan(db, plan_id, args.student_id)

    @application.patch("/api/exam-study-plans/{plan_id}/tasks/{task_id}")
    def exam_study_task_update(plan_id: int, task_id: int, args: ExamStudyTaskUpdate):
        with store.connection(write=True) as db:
            return exam_study_plans.update_task_completion(db, plan_id, task_id, args)

    @application.patch("/api/exam-study-plans/{plan_id}/tasks/{task_id}/date")
    def exam_study_task_date(plan_id: int, task_id: int, args: ExamStudyTaskDate):
        with store.connection(write=True) as db:
            return exam_study_plans.update_task_date(db, plan_id, task_id, args)

    @application.get("/api/course-calendar")
    def course_calendar(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    ):
        with store.connection() as db:
            calendar = get_course_calendar(db, student_id)
        if calendar is None:
            raise HTTPException(404, detail="该学生尚未设置当前学期课表。")
        return calendar

    @application.get("/api/course-calendar/conflicts")
    def course_calendar_conflicts(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        week: int | None = Query(default=None, ge=1),
    ):
        with store.connection() as db:
            calendar = get_course_calendar(db, student_id)
        if calendar is None:
            raise HTTPException(404, detail="该学生尚未设置当前学期课表。")
        if week is None:
            conflicts = find_timetable_conflicts(calendar)
            return {
                "semester": calendar["semester"],
                "conflict_count": len(conflicts),
                "conflicts": conflicts,
            }
        try:
            week_start, week_end = get_teaching_week_range(calendar, week)
        except (TypeError, ValueError) as error:
            raise HTTPException(422, detail=str(error)) from error
        course_count, conflicts = analyze_timetable_conflicts(
            calendar,
            start_date=week_start,
            end_date=week_end,
        )
        return {
            "semester": calendar["semester"],
            "week": week,
            "week_start": week_start.isoformat(),
            "week_end": week_end.isoformat(),
            "course_count": course_count,
            "conflict_count": len(conflicts),
            "conflicts": conflicts,
        }

    @application.get("/api/course-calendar/export")
    def course_calendar_week_export(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        week: int | None = Query(default=None, ge=1),
    ):
        with store.connection() as db:
            calendar = get_course_calendar(db, student_id)
        if calendar is None:
            raise HTTPException(404, detail="该学生尚未设置当前学期课表。")
        try:
            if week is None:
                content = build_calendar_download(calendar, 0)
            else:
                week_start, week_end = get_teaching_week_range(calendar, week)
                content = build_calendar_download(calendar, 0, week_start, week_end)
        except (TypeError, ValueError) as error:
            raise HTTPException(422, detail=str(error)) from error
        if week is None:
            filename = f"course-calendar-{calendar['semester']['start']}.ics"
        else:
            filename = f"course-calendar-{calendar['semester']['start']}-week-{week}.ics"
        return Response(
            content=content,
            media_type="text/calendar; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @application.get("/api/course-notes")
    def course_notes_list(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        course: str | None = Query(default=None, min_length=1, max_length=100),
        keyword: str | None = Query(default=None, min_length=1, max_length=100),
    ):
        from smart_campus_assistant.course_notes import list_notes

        with store.connection() as db:
            return list_notes(db, student_id, course, keyword)

    @application.post("/api/course-notes", status_code=201)
    def course_notes_create(args: CourseNoteCreate):
        from smart_campus_assistant.course_notes import create_note

        with store.connection(write=True) as db:
            _require_scheduled_course(db, args.student_id, args.course)
            return create_note(
                db, args.student_id, args.course, args.title, args.date.isoformat(), args.content
            )

    @application.get("/api/course-notes/{note_id}")
    def course_notes_get(
        note_id: int,
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
    ):
        from smart_campus_assistant.course_notes import get_note

        with store.connection() as db:
            item = get_note(db, note_id, student_id)
        if item is None:
            raise HTTPException(404, detail="未找到该课程笔记。")
        return {"item": item}

    @application.patch("/api/course-notes/{note_id}")
    def course_notes_update(note_id: int, args: CourseNoteUpdate):
        from smart_campus_assistant.course_notes import update_note

        changes = args.model_dump(exclude={"student_id", "date"}, exclude_unset=True)
        if "date" in args.model_fields_set:
            changes["note_date"] = args.date.isoformat()
        with store.connection(write=True) as db:
            from smart_campus_assistant.course_notes import get_note

            if get_note(db, note_id, args.student_id) is None:
                raise HTTPException(404, detail="未找到该课程笔记。")
            if "course" in changes:
                _require_scheduled_course(db, args.student_id, changes["course"])
            result = update_note(db, note_id, args.student_id, **changes)
        if result is None:
            raise HTTPException(404, detail="未找到该课程笔记。")
        return {"item": result}

    @application.delete("/api/course-notes/{note_id}")
    def course_notes_delete(
        note_id: int,
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
    ):
        from smart_campus_assistant.course_notes import delete_note

        with store.connection(write=True) as db:
            deleted = delete_note(db, note_id, student_id)
        if not deleted:
            raise HTTPException(404, detail="未找到该课程笔记。")
        return {"deleted": True}

    @application.get("/api/room-finder")
    def room_finder(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        date: str = Query(...),
        start: str = Query(...),
        end: str = Query(...),
        min_capacity: int | None = Query(default=None, ge=1, le=1000),
        campus: str | None = Query(default=None, max_length=100),
        room_type: str | None = Query(default=None, max_length=100),
        building: str | None = Query(default=None, max_length=100),
    ):
        try:
            args = RoomFinder.model_validate({
                "student_id": student_id,
                "date": date,
                "start": start,
                "end": end,
                "min_capacity": min_capacity,
                "campus": campus,
                "room_type": room_type,
                "building": building,
            })
        except ValidationError as exc:
            raise HTTPException(422, detail=exc.errors(include_context=False, include_input=False)) from exc
        with store.connection() as db:
            return search_room_finder(db, args)

    @application.post("/api/course-calendar/export")
    def course_calendar_export(args: CourseCalendarExport):
        if args.timetable_snapshot is not None:
            calendar = get_snapshot_calendar(args.timetable_snapshot)
        else:
            with store.connection() as db:
                calendar = get_course_calendar(db, args.student_id)
            if calendar is None:
                raise HTTPException(404, detail="该学生尚未设置当前学期课表。")
        try:
            courses = {str(course["id"]): course for course in calendar["courses"]}
            invalid_ids = set(args.week_selections) - courses.keys()
            if invalid_ids:
                raise ValueError("周次选择中包含不属于该课表的课程。")
            required_ids = {
                course_id for course_id, course in courses.items() if course.get("weeks_required")
            }
            unnecessary_ids = set(args.week_selections) - required_ids
            if unnecessary_ids:
                raise ValueError("该课程已有周次设置，无需重复选择。")
            missing_ids = required_ids - set(args.week_selections)
            if missing_ids:
                raise ValueError("请为每门缺少周次设置的课程选择每周、单周、双周或指定周次。")
            for course_id, selection in args.week_selections.items():
                course = courses[course_id]
                if isinstance(selection, list):
                    if len(selection) != len(set(selection)):
                        raise ValueError("指定周次不能重复。")
                    course["teaching_weeks"] = ",".join(str(week) for week in selection)
                    course["week_parity"] = None
                elif selection == "weekly":
                    course["teaching_weeks"] = ""
                    course["week_parity"] = None
                else:
                    course["teaching_weeks"] = ""
                    course["week_parity"] = selection
            content = build_calendar_download(
                calendar,
                args.reminder_minutes,
                args.export_start,
                args.export_end,
            )
        except (TypeError, ValueError) as error:
            raise HTTPException(422, detail=str(error)) from error
        filename = f"course-calendar-{calendar['semester']['start']}.ics"
        return Response(
            content=content,
            media_type="text/calendar; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @application.get("/api/coursework")
    def coursework_list(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        course: str | None = Query(default=None, min_length=1, max_length=100),
        time_zone: str = Query(default="Asia/Shanghai", min_length=1, max_length=100),
        due_from: date | None = None,
        due_to: date | None = None,
    ):
        with store.connection() as db:
            return coursework_deadlines.list_coursework(
                db, student_id, course, time_zone, due_from, due_to
            )

    @application.get("/api/assignment-focus")
    def assignment_focus_list(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        time_zone: str = Query(default="Asia/Shanghai", min_length=1, max_length=100),
    ):
        with store.connection() as db:
            return assignment_focus.list_assignment_focus(db, student_id, time_zone)

    @application.post("/api/assignment-focus/{coursework_id}", status_code=201)
    def assignment_focus_add(coursework_id: int, args: FocusWrite):
        with store.connection(write=True) as db:
            return assignment_focus.add_assignment(db, coursework_id, args)

    @application.delete("/api/assignment-focus/{coursework_id}")
    def assignment_focus_remove(
        coursework_id: int,
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
    ):
        with store.connection(write=True) as db:
            return assignment_focus.remove_assignment(db, coursework_id, student_id)

    @application.patch("/api/assignment-focus/{coursework_id}/completion")
    def assignment_focus_completion(coursework_id: int, args: CourseworkCompletion):
        with store.connection(write=True) as db:
            return assignment_focus.set_assignment_completion(db, coursework_id, args)

    @application.post("/api/coursework", status_code=201)
    def coursework_create(args: CourseworkWrite):
        with store.connection(write=True) as db:
            return coursework_deadlines.create_coursework(db, args)

    @application.patch("/api/coursework/{item_id}")
    def coursework_update(item_id: int, args: CourseworkWrite):
        with store.connection(write=True) as db:
            return coursework_deadlines.update_coursework(db, item_id, args)

    @application.patch("/api/coursework/{item_id}/completion")
    def coursework_completion(item_id: int, args: CourseworkCompletion):
        with store.connection(write=True) as db:
            return coursework_deadlines.set_coursework_completion(db, item_id, args)

    @application.delete("/api/coursework/{item_id}")
    def coursework_delete(
        item_id: int,
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
    ):
        with store.connection(write=True) as db:
            return coursework_deadlines.delete_coursework(db, item_id, student_id)

    @application.get("/api/coursework/export")
    def coursework_export(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        course: str | None = Query(default=None, min_length=1, max_length=100),
        include_completed: bool = False,
        reminder_minutes: int = Query(default=60, ge=0, le=10080),
    ):
        with store.connection() as db:
            content = coursework_deadlines.export_coursework_calendar(
                db, student_id, course, include_completed, reminder_minutes
            )
        return Response(
            content=content,
            media_type="text/calendar; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="coursework-deadlines.ics"'},
        )

    @application.get("/api/exam-itinerary")
    def exam_itinerary_list(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        exam_date: Annotated[date | None, Query(alias="date")] = None,
        from_date: date | None = None,
        to_date: date | None = None,
    ):
        if exam_date and (from_date or to_date):
            raise HTTPException(422, "单日筛选不能与日期范围同时使用。")
        if from_date and to_date and from_date > to_date:
            raise HTTPException(422, "开始日期不能晚于结束日期。")
        with store.connection() as db:
            result = exam_itinerary.list_exams(db, student_id)
        result["items"] = filter_by_date(
            result["items"], on=exam_date, from_date=from_date, to_date=to_date
        )
        # Return every date-level candidate so the browser can exclude exams
        # whose start time has already passed today before choosing its top 3.
        result["upcoming"] = upcoming_exams(
            result["items"], limit=len(result["items"])
        )
        return result

    @application.post("/api/exam-itinerary", status_code=201)
    def exam_itinerary_create(args: ExamItineraryWrite):
        with store.connection(write=True) as db:
            return exam_itinerary.create_exam(db, args)

    @application.patch("/api/exam-itinerary/{item_id}")
    def exam_itinerary_update(item_id: int, args: ExamItineraryWrite):
        with store.connection(write=True) as db:
            return exam_itinerary.update_exam(db, item_id, args)

    @application.delete("/api/exam-itinerary/{item_id}")
    def exam_itinerary_delete(
        item_id: int,
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    ):
        with store.connection(write=True) as db:
            return exam_itinerary.delete_exam(db, item_id, student_id)

    @application.delete("/api/exam-study-plans/{plan_id}/tasks/{task_id}")
    def exam_study_task_delete(
        plan_id: int,
        task_id: int,
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
    ):
        with store.connection(write=True) as db:
            return exam_study_plans.delete_task(db, plan_id, task_id, student_id)

    @application.get("/api/textbooks")
    def textbook_search(
        query: str | None = Query(default=None, min_length=1, max_length=100),
        status: Literal["available", "reserved", "sold"] | None = None,
    ):
        with store.connection() as db:
            return textbooks.search_textbooks(db, query, status)

    @application.post("/api/textbooks", status_code=201)
    def textbook_create(args: TextbookListing):
        with store.connection(write=True) as db:
            return textbooks.create_textbook(db, args)

    @application.get("/api/textbooks/mine")
    def textbook_mine(student_id: str = Query(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")):
        with store.connection() as db:
            return textbooks.my_textbooks(db, student_id)

    @application.get("/api/textbooks/reservations")
    def textbook_my_reservations(
        student_id: str = Query(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    ):
        with store.connection() as db:
            return textbooks.my_reservations(db, student_id)

    @application.get("/api/textbooks/{listing_id}")
    def textbook_detail(listing_id: int):
        with store.connection() as db:
            return {"item": textbooks.get_textbook(db, listing_id)}

    @application.post("/api/textbooks/{listing_id}/reservations", status_code=201)
    def textbook_reserve(listing_id: int, args: TextbookReservation):
        with store.connection(write=True) as db:
            return textbooks.reserve_textbook(db, listing_id, args.buyer_id)

    @application.post("/api/textbooks/{listing_id}/reservations/{reservation_id}/cancel")
    def textbook_cancel(listing_id: int, reservation_id: int, args: TextbookReservation):
        with store.connection(write=True) as db:
            return textbooks.cancel_reservation(db, listing_id, reservation_id, args.buyer_id)

    @application.post("/api/textbooks/{listing_id}/reservations/{reservation_id}/release")
    def textbook_release(listing_id: int, reservation_id: int, args: TextbookSeller):
        with store.connection(write=True) as db:
            return textbooks.release_reservation(db, listing_id, reservation_id, args.seller_id)

    @application.post("/api/textbooks/{listing_id}/reservations/{reservation_id}/confirm")
    def textbook_confirm_handover(listing_id: int, reservation_id: int, args: TextbookSeller):
        with store.connection(write=True) as db:
            return textbooks.confirm_handover(db, listing_id, reservation_id, args.seller_id)

    @application.get("/api/study-groups")
    def study_group_search(
        student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
        query: str | None = Query(default=None, max_length=100),
    ):
        with store.connection() as db:
            return study_groups.search_sessions(db, student_id, query)

    @application.post("/api/study-groups", status_code=201)
    def study_group_create(args: StudySessionCreate):
        with store.connection(write=True) as db:
            return study_groups.create_session(db, args)

    @application.post("/api/study-groups/{session_id}/members")
    def study_group_join(session_id: int, args: StudySessionMember):
        with store.connection(write=True) as db:
            return study_groups.join_session(db, session_id, args.student_id)

    @application.post("/api/study-groups/{session_id}/leave")
    def study_group_leave(session_id: int, args: StudySessionMember):
        with store.connection(write=True) as db:
            return study_groups.leave_session(db, session_id, args.student_id)

    return application


def _require_scheduled_course(db, student_id, course):
    exists = db.execute(
        "SELECT 1 FROM schedule WHERE student_id = ? AND kind = 'course' AND title = ? LIMIT 1",
        (student_id, course),
    ).fetchone()
    if not exists:
        raise HTTPException(422, detail="请选择当前课表中的课程。")


app = create_app()
