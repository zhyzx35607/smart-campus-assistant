"""Campus event discovery and per-student favorites."""

from fastapi import HTTPException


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
    }
