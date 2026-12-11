"""课程课堂笔记的 SQLite 数据模型与读写函数。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime


@dataclass(frozen=True)
class CourseNote:
    id: int
    student_id: str
    course: str
    title: str
    note_date: str
    content: str
    created_at: str
    updated_at: str

    def as_dict(self) -> dict[str, int | str]:
        return asdict(self)


def list_notes(db, student_id: str, course: str | None = None, keyword: str | None = None):
    """按学生查询笔记，可选按课程和标题、正文关键词筛选。"""
    query = "SELECT * FROM course_notes WHERE student_id = ?"
    parameters: list[str] = [student_id]
    if course:
        query += " AND course = ?"
        parameters.append(course.strip())
    query += " ORDER BY note_date DESC, updated_at DESC, id DESC"
    items = [_item(row) for row in db.execute(query, parameters).fetchall()]
    search_term = (keyword or "").strip().casefold()
    if search_term:
        items = [
            item for item in items
            if search_term in f"{item['title']}\n{item['content']}".casefold()
        ]
    return {"items": items}


def create_note(db, student_id: str, course: str, title: str, note_date: date | str, content: str):
    """创建课堂笔记并返回保存后的记录。"""
    normalized_date = _note_date(note_date)
    now = _now()
    cursor = db.execute(
        "INSERT INTO course_notes "
        "(student_id, course, title, note_date, content, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (student_id, course.strip(), title.strip(), normalized_date, content.strip(), now, now),
    )
    return {"item": get_note(db, cursor.lastrowid, student_id)}


def get_note(db, note_id: int, student_id: str):
    """读取学生自己的笔记，笔记不存在时返回 None。"""
    row = db.execute(
        "SELECT * FROM course_notes WHERE id = ? AND student_id = ?", (note_id, student_id)
    ).fetchone()
    return _item(row) if row else None


def update_note(db, note_id: int, student_id: str, **changes):
    """修改学生自己的笔记；返回更新后的记录或 None。"""
    row = db.execute(
        "SELECT * FROM course_notes WHERE id = ? AND student_id = ?", (note_id, student_id)
    ).fetchone()
    if row is None:
        return None
    allowed = {"course", "title", "note_date", "content"}
    unknown = changes.keys() - allowed
    if unknown:
        raise ValueError(f"不支持修改字段：{', '.join(sorted(unknown))}")
    values = {
        "course": row["course"],
        "title": row["title"],
        "note_date": row["note_date"],
        "content": row["content"],
    }
    values.update(changes)
    values["course"] = values["course"].strip()
    values["title"] = values["title"].strip()
    values["note_date"] = _note_date(values["note_date"])
    values["content"] = values["content"].strip()
    now = _now()
    db.execute(
        "UPDATE course_notes SET course = ?, title = ?, note_date = ?, content = ?, "
        "updated_at = ? WHERE id = ? AND student_id = ?",
        (values["course"], values["title"], values["note_date"], values["content"],
         now, note_id, student_id),
    )
    return get_note(db, note_id, student_id)


def delete_note(db, note_id: int, student_id: str) -> bool:
    """删除学生自己的笔记，返回是否成功删除。"""
    cursor = db.execute(
        "DELETE FROM course_notes WHERE id = ? AND student_id = ?", (note_id, student_id)
    )
    return cursor.rowcount > 0


def _item(row) -> dict[str, int | str]:
    return CourseNote(
        id=row["id"],
        student_id=row["student_id"],
        course=row["course"],
        title=row["title"],
        note_date=row["note_date"],
        content=row["content"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    ).as_dict()


def _note_date(value: date | str) -> str:
    if isinstance(value, datetime):
        raise TypeError("笔记日期必须是 date 或 YYYY-MM-DD 字符串。")
    if isinstance(value, date):
        return value.isoformat()
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError("笔记日期请使用有效的 YYYY-MM-DD 日期。") from error
    if parsed.isoformat() != value:
        raise ValueError("笔记日期请使用 YYYY-MM-DD。")
    return parsed.isoformat()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
