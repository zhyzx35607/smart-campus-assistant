"""Persistent study-session creation, search, and membership operations."""

from datetime import UTC, datetime

from .models import StudySessionCreate
from .services import ToolError


def search_sessions(db, student_id, query):
    rows = db.execute(
        """SELECT s.* FROM study_sessions s
           WHERE datetime(s.starts_at) > datetime('now')
             AND (? IS NULL OR instr(lower(s.course || ' ' || s.location || ' ' || coalesce(s.note, '')), lower(?)) > 0)
           ORDER BY s.starts_at, s.id DESC LIMIT 100""",
        (query, query),
    )
    return {"items": [_session(db, row, student_id) for row in rows]}


def create_session(db, args: StudySessionCreate):
    starts_at_text = args.starts_at.astimezone(UTC).isoformat(timespec="seconds")
    row = db.execute(
        """INSERT INTO study_sessions (creator_id, course, starts_at, location, capacity, note)
           VALUES (?, ?, ?, ?, ?, ?) RETURNING *""",
        (args.student_id, args.course, starts_at_text, args.location, args.capacity, args.note or None),
    ).fetchone()
    db.execute(
        "INSERT INTO study_session_members (session_id, student_id) VALUES (?, ?)",
        (row["id"], args.student_id),
    )
    return {"item": _session(db, row, args.student_id)}


def join_session(db, session_id, student_id):
    row = _get_session(db, session_id)
    if datetime.fromisoformat(row["starts_at"]) <= datetime.now(UTC):
        raise ToolError(409, "这个自习小组已开始，无法加入。")
    is_member = db.execute(
        "SELECT 1 FROM study_session_members WHERE session_id = ? AND student_id = ?",
        (session_id, student_id),
    ).fetchone()
    if not is_member:
        member_count = db.execute(
            "SELECT COUNT(*) FROM study_session_members WHERE session_id = ?", (session_id,)
        ).fetchone()[0]
        if member_count >= row["capacity"]:
            raise ToolError(409, "这个自习小组已满员。")
        db.execute(
            "INSERT INTO study_session_members (session_id, student_id) VALUES (?, ?)",
            (session_id, student_id),
        )
    return {"item": _session(db, row, student_id)}


def leave_session(db, session_id, student_id):
    row = _get_session(db, session_id)
    db.execute(
        "DELETE FROM study_session_members WHERE session_id = ? AND student_id = ?",
        (session_id, student_id),
    )
    return {"item": _session(db, row, student_id)}


def _get_session(db, session_id):
    row = db.execute("SELECT * FROM study_sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        raise ToolError(404, "没有找到这个自习小组。")
    return row


def _session(db, row, student_id):
    membership = db.execute(
        """SELECT COUNT(*) AS participant_count,
                  EXISTS(SELECT 1 FROM study_session_members WHERE session_id = ? AND student_id = ?) AS joined_by_me
           FROM study_session_members WHERE session_id = ?""",
        (row["id"], student_id, row["id"]),
    ).fetchone()
    return {
        "id": row["id"],
        "student_id": row["creator_id"],
        "course": row["course"],
        "starts_at": row["starts_at"],
        "location": row["location"],
        "capacity": row["capacity"],
        "note": row["note"],
        "participant_count": membership["participant_count"],
        "joined_by_me": bool(membership["joined_by_me"]),
        "status": "full" if membership["participant_count"] >= row["capacity"] else "open",
    }
