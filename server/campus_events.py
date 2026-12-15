"""Campus event discovery and per-student favorites."""

import re
from datetime import date, time, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException

from smart_campus_assistant.class_timetable.timetable import CalendarEvent, build_ics


def list_events(db, args):
    rows = db.execute(
        """SELECT e.*,
                  EXISTS(SELECT 1 FROM campus_event_favorites f
                         WHERE f.event_id = e.id AND f.student_id = ?) AS is_favorite
           FROM campus_events e
           WHERE (? IS NULL OR e.date >= ?)
             AND (? IS NULL OR e.date <= ?)
           ORDER BY e.date, e.start_time, e.id""",
        (args.student_id, args.from_date.isoformat() if args.from_date else None,
         args.from_date.isoformat() if args.from_date else None,
         args.to_date.isoformat() if args.to_date else None,
         args.to_date.isoformat() if args.to_date else None),
    ).fetchall()
    return {"items": [_event(row) for row in rows]}


def export_favorites_ics(db, student_id, time_zone="Asia/Shanghai", event_ids=None):
    try:
        ZoneInfo(time_zone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise HTTPException(422, "请选择有效的时区。") from error

    query = """SELECT e.* FROM campus_events e
               JOIN campus_event_favorites f ON f.event_id = e.id
               WHERE f.student_id = ?"""
    parameters = [student_id]
    selected_ids = None
    if event_ids is not None:
        if any(event_id < 1 for event_id in event_ids):
            raise HTTPException(422, "活动 ID 必须是正整数。")
        selected_ids = list(dict.fromkeys(event_ids))
        if selected_ids:
            placeholders = ", ".join("?" for _ in selected_ids)
            query += f" AND e.id IN ({placeholders})"
            parameters.extend(selected_ids)
        else:
            return build_ics([], time_zone, "收藏的校园活动"), 0
    query += " ORDER BY e.date, e.start_time, e.id"
    rows = db.execute(query, parameters).fetchall()
    if selected_ids is not None and len(rows) != len(selected_ids):
        raise HTTPException(404, "所选校园活动不存在或已不在收藏中。")
    events = []
    for row in rows:
        event_date = date.fromisoformat(row["date"])
        start, end = _valid_time_range(row["start_time"], row["end_time"])
        time_undetermined = start is None
        description = [row["description"]]
        if row["registration_info"]:
            description.append(f"报名信息：{row['registration_info']}")
        if time_undetermined:
            description.append("活动时间尚未确定，请关注校园活动通知。")
        events.append(CalendarEvent(
            date=event_date,
            start=start or "",
            end=end or "",
            course=row["title"],
            room=row["location"],
            uid=f"campus-event-{row['id']}@nebula-campus",
            description="\n".join(description),
            url=_registration_url(row["registration_info"]),
            all_day=time_undetermined,
            end_date=event_date + timedelta(days=1) if start and end and start > end else None,
        ))
    return build_ics(events, time_zone, "收藏的校园活动"), len(events)


def add_favorite(db, event_id, student_id):
    _require_event(db, event_id)
    db.execute(
        "INSERT OR IGNORE INTO campus_event_favorites (student_id, event_id) VALUES (?, ?)",
        (student_id, event_id),
    )
    return {"item": get_event(db, event_id, student_id)}


def remove_favorite(db, event_id, student_id):
    _require_event(db, event_id)
    db.execute(
        "DELETE FROM campus_event_favorites WHERE student_id = ? AND event_id = ?",
        (student_id, event_id),
    )
    return {"item": get_event(db, event_id, student_id)}


def get_event(db, event_id, student_id):
    row = db.execute(
        """SELECT e.*,
                  EXISTS(SELECT 1 FROM campus_event_favorites f
                         WHERE f.event_id = e.id AND f.student_id = ?) AS is_favorite
           FROM campus_events e WHERE e.id = ?""",
        (student_id, event_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "没有找到这个校园活动。")
    return _event(row)


def _require_event(db, event_id):
    if db.execute("SELECT 1 FROM campus_events WHERE id = ?", (event_id,)).fetchone() is None:
        raise HTTPException(404, "没有找到这个校园活动。")


def _event(row):
    time_undetermined = _valid_time_range(row["start_time"], row["end_time"])[0] is None
    return {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "date": row["date"],
        "start_time": row["start_time"],
        "end_time": row["end_time"],
        "location": row["location"],
        "registration_info": row["registration_info"],
        "is_favorite": bool(row["is_favorite"]),
        "time_undetermined": time_undetermined,
    }


def _valid_time_range(start_value, end_value):
    time_format = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    if not isinstance(start_value, str) or not isinstance(end_value, str):
        return None, None
    if not time_format.fullmatch(start_value) or not time_format.fullmatch(end_value):
        return None, None
    try:
        start = time.fromisoformat(start_value)
        end = time.fromisoformat(end_value)
    except (TypeError, ValueError):
        return None, None
    if start == end:
        return None, None
    return start_value, end_value


def _registration_url(registration_info):
    if not registration_info:
        return ""
    match = re.search(r"https?://[^\s<>]+", registration_info, re.IGNORECASE)
    if match is None:
        return ""
    value = match.group(0).rstrip(".,;，。！？、）》】'”")
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
    except ValueError:
        return ""
    if parsed.scheme.lower() not in {"http", "https"} or not hostname:
        return ""
    return value
