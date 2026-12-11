"""课堂笔记 API 的请求校验。"""

from datetime import date as Date
from typing import Annotated

from pydantic import StringConstraints, model_validator

from .models import Actor, Request

Course = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Content = Annotated[str, StringConstraints(max_length=20000)]


class CourseNoteCreate(Request):
    student_id: Actor
    course: Course
    title: Title
    date: Date
    content: Content


class CourseNoteUpdate(Request):
    student_id: Actor
    course: Course | None = None
    title: Title | None = None
    date: Date | None = None
    content: Content | None = None

    @model_validator(mode="after")
    def require_updates(self):
        fields = self.model_fields_set - {"student_id"}
        if not fields:
            raise ValueError("至少需要填写一个要修改的字段。")
        if any(getattr(self, field) is None for field in fields):
            raise ValueError("修改字段不能留空。")
        return self
