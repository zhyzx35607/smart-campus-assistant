"""Validated request types for HTTP and model-originated calls."""

import re
import unicodedata
from datetime import date as Date
from datetime import datetime
from typing import Annotated, Literal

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
