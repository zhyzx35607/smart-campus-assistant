"""Validated request types for HTTP and model-originated calls."""

import re
import unicodedata
from datetime import UTC, datetime
from datetime import date as Date
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

Actor = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32,
                                         pattern=r"^[A-Za-z0-9_-]+$")]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
Time = Annotated[str, StringConstraints(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")]
Positive = Annotated[int, Field(ge=1)]
MODERATION_TERMS = ("代写论文", "博彩引流", "人身攻击", "仇恨辱骂", "垃圾广告", "spam", "scam")
EMAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}")
PHONE = re.compile(r"(?<!\d)(?:[+]?\d[ .()-]*){10,15}(?!\d)")


def moderate(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    compact = "".join(char for char in normalized if char.isalnum())
    if any(term in compact for term in MODERATION_TERMS):
        raise ValueError("内容包含不合规用语。")
    if EMAIL.search(normalized) or PHONE.search(normalized):
        raise ValueError("请移除公开内容中的个人联系方式。")
    return text


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Chat(Request):
    message: Long
    student_id: Actor | None = None


class Policy(Request):
    query: Long


class Schedule(Request):
    student_id: Actor
    weekday: Annotated[int, Field(ge=1, le=7)] | None = None
    kind: Literal["course", "exam"] | None = None


class CourseCalendarSnapshotOptions(Request):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    term_start: Date = Field(alias="termStart")
    term_end: Date = Field(alias="termEnd")
    teaching_weeks: Annotated[int, Field(ge=1, le=52)] = Field(alias="teachingWeeks")
    time_zone: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] = Field(
        alias="timeZone"
    )

    @model_validator(mode="after")
    def valid_term(self):
        if self.term_end < self.term_start:
            raise ValueError("学期结束日期不能早于开始日期。")
        try:
            ZoneInfo(self.time_zone)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError("请选择有效的时区。") from error
        return self


class CourseCalendarSnapshotMeeting(Request):
    id: Short
    course: Short
    weekday: Annotated[int, Field(ge=1, le=7)]
    start: Time
    end: Time
    room: Annotated[str, StringConstraints(max_length=100)] = ""
    weeks: list[Annotated[int, Field(ge=1, le=52)]] | None = None
    parity: Literal["odd", "even"] | None = None

    @model_validator(mode="after")
    def valid_meeting(self):
        if self.start >= self.end:
            raise ValueError("课程结束时间必须晚于开始时间。")
        return self


class CourseCalendarSnapshotExclusion(Request):
    date: Date
    reason: Annotated[str, StringConstraints(max_length=100)] = ""


class CourseCalendarSnapshotAdjustment(Request):
    schedule_id: int | Short | None = None
    action: Literal["cancel", "move", "add"]
    original_date: Date | None = None
    date: Date
    title: Short | None = None
    course: Short | None = None
    start: Time | None = None
    end: Time | None = None
    building: Annotated[str, StringConstraints(max_length=100)] | None = None
    classroom: Annotated[str, StringConstraints(max_length=100)] | None = None
    reason: Annotated[str, StringConstraints(max_length=100)] = ""

    @model_validator(mode="after")
    def valid_adjustment(self):
        if self.action in {"cancel", "move"} and self.original_date is None:
            raise ValueError("停课或调课记录需要填写原上课日期。")
        if self.action == "move" and self.start and self.end and self.start >= self.end:
            raise ValueError("调课结束时间必须晚于开始时间。")
        if self.action == "add" and not (self.title or self.course):
            raise ValueError("补课记录需要填写课程名称。")
        return self


class CourseCalendarSnapshot(Request):
    options: CourseCalendarSnapshotOptions
    meetings: list[CourseCalendarSnapshotMeeting]
    exclusions: list[CourseCalendarSnapshotExclusion] = Field(default_factory=list)
    adjustments: list[CourseCalendarSnapshotAdjustment] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_meeting_weeks(self):
        for meeting in self.meetings:
            if meeting.weeks and max(meeting.weeks) > self.options.teaching_weeks:
                raise ValueError("指定教学周不能超过学期设置的教学周数。")
        return self


class CourseCalendarExport(Request):
    student_id: Actor
    reminder_minutes: Literal[0, 10, 30] = 0
    export_start: Date | None = None
    export_end: Date | None = None
    week_selections: dict[str, Literal["weekly", "odd", "even"] | list[Annotated[int, Field(ge=1, le=52)]]] = Field(default_factory=dict)
    timetable_snapshot: CourseCalendarSnapshot | None = None

    @model_validator(mode="after")
    def valid_export_range(self):
        if self.export_start is not None and self.export_end is not None and self.export_start > self.export_end:
            raise ValueError("导出开始日期不能晚于结束日期。")
        return self


class CalendarCourseworkSnapshot(BaseModel):
    """Deadline fields shared by saved coursework and browser assignment planners."""

    model_config = ConfigDict(extra="ignore")

    id: int | str | None = None
    title: str = ""
    course: str = ""
    due_at: str | None = None
    dueAt: str | None = None
    deadline: str | None = None
    due_date: str | None = None
    description: str | None = None
    notes: str | None = None
    submit_url: str | None = None
    link: str | None = None
    url: str | None = None
    kind: str | None = None
    type: str | None = None
    completed: bool = False


class CalendarExport(CourseCalendarExport):
    kind: Literal["all", "courses", "coursework"] = "all"
    format: Literal["ics", "preview"] = "ics"
    coursework: list[CalendarCourseworkSnapshot] = Field(default_factory=list)


class Classrooms(Request):
    building: Short | None = None
    date: Date
    start: Time
    end: Time
    capacity: Annotated[int, Field(ge=1, le=1000)] = 1

    @model_validator(mode="after")
    def interval(self):
        if self.start >= self.end:
            raise ValueError("结束时间必须晚于开始时间。")
        return self


class RoomFinder(Request):
    student_id: Actor
    date: Date
    start: Time
    end: Time
    campus: Short | None = None
    room_type: Short | None = None
    building: Short | None = None

    @model_validator(mode="after")
    def interval(self):
        if self.start >= self.end:
            raise ValueError("结束时间必须晚于开始时间。")
        return self


class Booking(Request):
    action: Literal["list", "book", "cancel"] = "book"
    student_id: Actor | None = None
    room_id: Short | None = None
    date: Date | None = None
    start: Time | None = None
    end: Time | None = None
    booking_id: Positive | None = None
    version: Positive | None = None

    @model_validator(mode="after")
    def fields_for_action(self):
        if self.action == "list":
            return self
        if self.action == "book":
            if None in (self.student_id, self.room_id, self.date, self.start, self.end):
                raise ValueError("预约需要学号、研讨间、日期及起止时间。")
            duration = datetime.strptime(self.end, "%H:%M") - datetime.strptime(self.start, "%H:%M")
            if not 0 < duration.total_seconds() <= 7200:
                raise ValueError("单次预约须大于零且不超过两小时。")
        if self.action == "cancel" and None in (self.student_id, self.booking_id, self.version):
            raise ValueError("取消需要学号、预约编号和版本。")
        return self


class LostSearch(Request):
    query: Long | None = None
    status: Literal["open", "claimed", "resolved"] | None = None


class LostWrite(Request):
    action: Literal["post", "claim", "resolve"] = "post"
    student_id: Actor
    title: Short | None = None
    description: Long | None = None
    location: Short | None = None
    kind: Literal["lost", "found"] | None = None
    item_id: Positive | None = None
    version: Positive | None = None

    @field_validator("title", "description", "location")
    @classmethod
    def filter_public_fields(cls, text):
        return moderate(text) if text is not None else None

    @model_validator(mode="after")
    def fields_for_action(self):
        if self.action != "post":
            if None in (self.item_id, self.version):
                raise ValueError("状态操作需要物品编号和版本。")
            return self
        if self.action == "post" and None in (self.title, self.description, self.location, self.kind):
            raise ValueError("发布需要标题、描述、地点和分类。")
        if self.action != "post" and None in (self.item_id, self.version):
            raise ValueError("状态操作需要物品编号和版本。")
        return self


class LostFoundSearch(Request):
    student_id: Actor
    query: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    area: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    from_date: Date | None = None
    to_date: Date | None = None
    status: Literal["open", "pending_review", "handoff", "resolved", "expired"] | None = None

    @model_validator(mode="after")
    def date_range(self):
        if self.from_date and self.to_date and self.from_date > self.to_date:
            raise ValueError("开始日期不能晚于结束日期。")
        return self


class LostFoundCreate(Request):
    student_id: Actor
    kind: Literal["lost", "found"]
    category: Short
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    area: Short
    location: Short
    occurred_at: datetime
    photo_data: Annotated[str, StringConstraints(max_length=3_000_000)] | None = None
    contact_preference: Short
    contact_detail: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None

    @field_validator("title", "description", "area", "location", "category", "contact_preference")
    @classmethod
    def filter_public_fields(cls, text):
        return moderate(text)

    @field_validator("photo_data")
    @classmethod
    def validate_photo(cls, photo_data):
        if photo_data is not None and not re.fullmatch(r"data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/=]+", photo_data):
            raise ValueError("照片需要使用 JPEG、PNG 或 WebP 格式。")
        return photo_data


class LostClaimCreate(Request):
    student_id: Actor
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    contact_detail: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None

    @field_validator("question")
    @classmethod
    def filter_question(cls, text):
        return moderate(text)


class LostClaimDecision(Request):
    student_id: Actor
    decision: Literal["approve", "reject"]


class LostHandoff(Request):
    student_id: Actor
    action: Literal["complete"]


class Like(Request):
    student_id: Actor


class Comment(Like):
    body: Long

    filter_body = field_validator("body")(moderate)


class Post(Comment):
    title: Short
    tags: Annotated[list[Tag], Field(min_length=1, max_length=5)]

    filter_title = field_validator("title")(moderate)

    @field_validator("tags")
    @classmethod
    def filter_tags(cls, tags):
        return list(dict.fromkeys(moderate(tag) for tag in tags))


class TextbookListing(Request):
    seller_id: Actor
    title: Short
    course_code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    isbn: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=17)] | None = None
    condition: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    price: Annotated[Decimal, Field(ge=0, le=100000, max_digits=8, decimal_places=2)]
    pickup_area: Short
    cover_image: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2048)] | None = None

    @field_validator("isbn", "cover_image", mode="before")
    @classmethod
    def empty_optional_text(cls, value):
        return None if value == "" else value

    @field_validator("title", "course_code", "condition", "pickup_area")
    @classmethod
    def filter_listing_text(cls, text):
        return moderate(text)

    @field_validator("isbn")
    @classmethod
    def valid_isbn_characters(cls, isbn):
        if isbn is not None and not re.fullmatch(r"[0-9Xx-]+", isbn):
            raise ValueError("ISBN 只能包含数字、连字符或 X。")
        return isbn

    @field_validator("cover_image")
    @classmethod
    def valid_cover_image(cls, image):
        if image is not None and not image.startswith(("https://", "http://")):
            raise ValueError("封面图片请使用 http 或 https 图片地址。")
        return image


class TextbookReservation(Request):
    buyer_id: Actor


class TextbookSeller(Request):
    seller_id: Actor


class StudySessionCreate(Request):
    student_id: Actor
    course: Short
    starts_at: datetime
    location: Short
    capacity: Annotated[int, Field(ge=2, le=30)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None

    @field_validator("course", "location")
    @classmethod
    def filter_session_text(cls, text):
        return moderate(text)

    @field_validator("note")
    @classmethod
    def filter_note(cls, note):
        return moderate(note) if note else note

    @model_validator(mode="after")
    def future_session(self):
        if self.starts_at.tzinfo is None:
            raise ValueError("自习时间须包含时区。")
        if self.starts_at <= datetime.now(UTC):
            raise ValueError("自习时间必须晚于当前时间。")
        return self


class StudySessionMember(Request):
    student_id: Actor


class ExamStudyChapter(Request):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    estimated_minutes: Annotated[int, Field(ge=1, le=10000)]


class ExamStudyPlanCreate(Request):
    student_id: Actor
    course: Short
    exam_date: Date
    weekly_availability: Annotated[list[Annotated[int, Field(ge=0, le=1440)]],
                                  Field(min_length=7, max_length=7)]
    chapters: Annotated[list[ExamStudyChapter], Field(min_length=1, max_length=100)]

    @field_validator("course")
    @classmethod
    def filter_course(cls, course):
        return moderate(course)

    @model_validator(mode="after")
    def future_exam(self):
        if self.exam_date <= Date.today():
            raise ValueError("考试日期必须晚于今天。")
        return self


class ExamStudyPlanUpdate(Request):
    student_id: Actor
    weekly_availability: Annotated[list[Annotated[int, Field(ge=0, le=1440)]],
                                  Field(min_length=7, max_length=7)]

class ExamStudyTaskUpdate(Request):
    student_id: Actor
    completed: bool


class ExamStudyPlanReschedule(Request):
    student_id: Actor


class ExamStudyTaskDate(Request):
    student_id: Actor
    scheduled_date: Date


class StudyGapPlanCreate(Request):
    student_id: Actor
    task: Short
    date: Date
    start: Time
    end: Time

    @model_validator(mode="after")
    def valid_interval(self):
        if self.start >= self.end:
            raise ValueError("自习结束时间必须晚于开始时间。")
        return self


class StudyGapPlanUpdate(Request):
    student_id: Actor
    task: Short | None = None
    date: Date | None = None
    start: Time | None = None
    end: Time | None = None

    @model_validator(mode="after")
    def has_updates(self):
        updates = self.model_fields_set - {"student_id"}
        if not updates:
            raise ValueError("至少需要填写一个要修改的字段。")
        if any(getattr(self, field) is None for field in updates):
            raise ValueError("修改字段不能留空。")
        if self.start and self.end and self.start >= self.end:
            raise ValueError("自习结束时间必须晚于开始时间。")
        return self


class OfficeHourActor(Request):
    student_id: Actor


class OfficeHourSlotCreate(Request):
    instructor_id: Actor
    instructor_name: Short
    course_code: Short
    course_title: Short
    date: Date
    start: Time
    end: Time
    location: Short
    notes: Annotated[str, StringConstraints(max_length=500)] = ""

    @model_validator(mode="after")
    def valid_interval(self):
        if self.start >= self.end:
            raise ValueError("答疑结束时间必须晚于开始时间。")
        return self
