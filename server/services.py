"""Structured campus tools and community operations."""

import re
from datetime import UTC, datetime, timedelta

from .models import (
    Booking,
    Classrooms,
    CourseSearch,
    LostClaimCreate,
    LostClaimDecision,
    LostFoundCreate,
    LostFoundSearch,
    LostHandoff,
    LostSearch,
    LostWrite,
    Schedule,
)


class ToolError(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def query_course_schedule(db, args: Schedule):
    rows = db.execute(
        """SELECT s.id, s.title, s.weekday, s.kind, s.date, s.start, s.end,
                  c.building, c.name AS classroom
           FROM schedule s JOIN classrooms c ON c.id = s.classroom_id
           WHERE s.student_id = ? AND (? IS NULL OR s.weekday = ?) AND (? IS NULL OR s.kind = ?)
           ORDER BY s.weekday, s.start, s.id""",
        (args.student_id, args.weekday, args.weekday, args.kind, args.kind),
    )
    return {"items": [dict(row) for row in rows]}


def search_course_schedule(db, args: CourseSearch):
    rows = db.execute(
        """SELECT s.id, s.title, s.weekday, s.kind, s.date, s.start, s.end,
                  c.building, c.name AS classroom,
                  si.instructor_name AS teacher_name
           FROM schedule s
           JOIN classrooms c ON c.id = s.classroom_id
           LEFT JOIN schedule_instructors si ON si.schedule_id = s.id
           WHERE s.student_id = ? AND s.kind = 'course'
           ORDER BY s.weekday, s.start, s.id""",
        (args.student_id,),
    )
    query = args.query.casefold()
    weekday_tokens = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}
    weekday_match = re.search(r"(?:星期|周)([一二三四五六日天])", query)
    query_weekday = weekday_tokens[weekday_match[1]] if weekday_match else None
    time_match = re.search(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?!\d)", query)
    query_time = f"{int(time_match[1]):02d}:{time_match[2]}" if time_match else None
    return {
        "items": [
            dict(row)
            for row in rows
            if row["title"].casefold() in query
            or query in row["title"].casefold()
            or (row["instructor_name"] or "").casefold() in query
            or query in (row["instructor_name"] or "").casefold()
            or (query_weekday is not None and row["weekday"] == query_weekday)
            or (
                query_time is not None
                and row["start"] <= query_time < row["end"]
            )
            or any(
                value and value.casefold() in query
                for value in (row["building"], row["classroom"])
            )
        ]
    }


def find_empty_classrooms(db, args: Classrooms):
    day = args.date.isoformat()
    rows = db.execute(
        """SELECT c.* FROM classrooms c
           WHERE capacity >= ? AND (? IS NULL OR c.building = ?)
           AND NOT EXISTS (
             SELECT 1 FROM schedule s WHERE s.classroom_id = c.id AND s.weekday = ?
             AND (s.date IS NULL OR s.date = ?) AND s.start < ? AND ? < s.end
           )
           AND NOT EXISTS (
             SELECT 1 FROM room_blocks b WHERE b.room_id = c.id AND b.date = ?
             AND b.start < ? AND ? < b.end
           ) ORDER BY c.capacity, c.id""",
        (args.capacity, args.building, args.building, args.date.isoweekday(),
         day, args.end, args.start, day, args.end, args.start),
    )
    return {"items": [dict(row) for row in rows]}


def book_study_room(db, args: Booking):
    if args.action == "list":
        rooms = db.execute("SELECT * FROM rooms ORDER BY id")
        rows = db.execute(
            """SELECT b.id, b.room_id, b.date, b.start, b.end, b.status, b.version, r.name AS room
               FROM bookings b JOIN rooms r ON r.id = b.room_id
               WHERE b.student_id = ? AND (? IS NULL OR b.date = ?) ORDER BY b.date, b.start, b.id""",
            (args.student_id, args.date, args.date),
        )
        occupied = db.execute(
            """SELECT room_id, date, start, end FROM bookings
               WHERE date = ? AND status = 'booked' ORDER BY start, room_id""",
            (args.date,),
        )
        return {
            "rooms": [dict(room) for room in rooms],
            "items": [dict(row) for row in rows],
            "occupied": [dict(row) for row in occupied],
        }
    if args.action == "book":
        return create_booking(db, args)
    row = db.execute(
        "SELECT * FROM bookings WHERE id = ? AND student_id = ?", (args.booking_id, args.student_id),
    ).fetchone()
    if row is None:
        raise ToolError(404, "没有找到可由此学号取消的预约。")
    if f"{row['date']}T{row['start']}" <= campus_now():
        raise ToolError(409, "开始后无法取消预约。")
    updated = db.execute(
        """UPDATE bookings SET status = 'cancelled', version = version + 1
           WHERE id = ? AND status = 'booked' AND version = ?
           RETURNING *""",
        (args.booking_id, args.version),
    ).fetchone()
    if updated is None:
        raise ToolError(409, "预约状态或版本已变更。")
    return {"item": public_booking(updated)}


def public_booking(row):
    return {key: value for key, value in dict(row).items() if key != "student_id"}


def campus_now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M")


def create_booking(db, args):
    if f"{args.date}T{args.start}" <= campus_now():
        raise ToolError(409, "请选择未来的预约时段。")
    if db.execute("SELECT 1 FROM rooms WHERE id = ?", (args.room_id,)).fetchone() is None:
        raise ToolError(404, "没有找到研讨间。")
    row = db.execute(
        """INSERT INTO bookings (room_id, student_id, date, start, end)
           SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (
               SELECT 1 FROM bookings WHERE (room_id = ? OR student_id = ?) AND date = ?
               AND status = 'booked' AND start < ? AND ? < end
           ) RETURNING *""",
        (args.room_id, args.student_id, args.date, args.start, args.end,
         args.room_id, args.student_id, args.date, args.end, args.start),
    ).fetchone()
    if row is None:
        raise ToolError(409, "该研讨间或预约者在此时段已有预约。")
    return {"item": public_booking(row)}


def public_lost_item(row):
    return {key: value for key, value in dict(row).items() if key not in {
        "student_id", "claimant", "contact_detail", "created_at", "expires_at", "is_expired",
    }}


def search_lost_and_found(db, args: LostSearch):
    rows = db.execute(
        """SELECT * FROM lost_items WHERE is_expired = 0 AND (? IS NULL OR status = ?)
           AND (? IS NULL OR instr(lower(title || ' ' || description || ' ' || location), lower(?)) > 0)
           ORDER BY id DESC LIMIT 50""",
        (args.status, args.status, args.query, args.query),
    )
    return {"items": [public_lost_item(row) for row in rows]}


def recommend(db, item):
    rows = db.execute(
        "SELECT * FROM lost_items WHERE kind <> ? AND status = 'open' AND is_expired = 0 ORDER BY id DESC",
        (item["kind"],),
    )
    scored = []
    for row in rows:
        left, right = item["title"].casefold(), row["title"].casefold()
        left_pairs = {left[i:i + 2] for i in range(len(left) - 1)}
        right_pairs = {right[i:i + 2] for i in range(len(right) - 1)}
        common = len(left_pairs & right_pairs)
        if left in right or right in left or common:
            scored.append((4 * (left == right) + common + (item["location"] == row["location"]), row))
    scored.sort(key=lambda pair: -pair[0])
    return [public_lost_item(row) for _, row in scored[:5]]


def post_lost_item(db, args: LostWrite):
    if args.action == "post":
        row = db.execute(
            "INSERT INTO lost_items (student_id,title,description,location,kind) VALUES (?,?,?,?,?) RETURNING *",
            (args.student_id, args.title, args.description, args.location, args.kind),
        ).fetchone()
        return {"item": public_lost_item(row), "recommendations": recommend(db, row)}
    row = db.execute("SELECT * FROM lost_items WHERE id = ?", (args.item_id,)).fetchone()
    if row is None:
        raise ToolError(404, "没有找到物品。")
    if args.action == "claim":
        if row["student_id"] == args.student_id:
            raise ToolError(403, "发布者不能认领自己的物品登记。")
        before, after, claimant = "open", "claimed", args.student_id
    else:
        if row["student_id"] != args.student_id:
            raise ToolError(403, "只有发布者可以核销。")
        before, after, claimant = "claimed", "resolved", row["claimant"]
    updated = db.execute(
        """UPDATE lost_items SET status = ?, claimant = ?, version = version + 1
           WHERE id = ? AND status = ? AND version = ? RETURNING *""",
        (after, claimant, args.item_id, before, args.version),
    ).fetchone()
    if updated is None:
        raise ToolError(409, "物品状态或版本已变更。")
    return {"item": public_lost_item(updated)}


def lost_found_now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def expire_lost_items(db):
    now = lost_found_now()
    expired = db.execute(
        """SELECT id FROM lost_items
           WHERE is_expired = 0 AND status IN ('open','claimed') AND expires_at <= ?
             AND NOT EXISTS (
                 SELECT 1 FROM lost_claims c WHERE c.item_id = lost_items.id AND c.status = 'approved'
             )""",
        (now,),
    ).fetchall()
    for item in expired:
        db.execute(
            "UPDATE lost_claims SET status = 'expired', version = version + 1 "
            "WHERE item_id = ? AND status = 'pending'", (item["id"],),
        )
        db.execute(
            """UPDATE lost_items SET is_expired = 1, status = 'open', claimant = NULL, version = version + 1
               WHERE id = ? AND is_expired = 0""",
            (item["id"],),
        )


def lost_found_status(db, row):
    if row["status"] == "resolved":
        return "resolved"
    if row["is_expired"]:
        return "expired"
    if row["status"] == "open":
        return "open"
    active = db.execute(
        "SELECT status FROM lost_claims WHERE item_id = ? AND status IN ('pending','approved')",
        (row["id"],),
    ).fetchone()
    if active and active["status"] == "pending":
        return "pending_review"
    return "handoff"


def lost_found_item(db, row, viewer_id):
    is_owner = row["student_id"] == viewer_id
    active_claim = db.execute(
        "SELECT * FROM lost_claims WHERE item_id = ? AND status IN ('pending','approved')",
        (row["id"],),
    ).fetchone()
    own_claim = None
    if not is_owner:
        own_claim = db.execute(
            "SELECT * FROM lost_claims WHERE item_id = ? AND claimant_id = ? ORDER BY id DESC LIMIT 1",
            (row["id"], viewer_id),
        ).fetchone()

    item = {
        "id": row["id"],
        "kind": row["kind"],
        "category": row["category"],
        "title": row["title"],
        "description": row["description"],
        "area": row["area"],
        "location": row["location"],
        "occurred_at": row["occurred_at"],
        "photo_data": row["photo_data"],
        "contact_preference": row["contact_preference"],
        "created_at": row["created_at"],
        "status": lost_found_status(db, row),
        "version": row["version"],
        "is_owner": is_owner,
        "claim_requests": [],
        "my_claim": None,
    }
    if is_owner:
        requests = db.execute(
            """SELECT id, claimant_id, question, status, contact_detail, version
               FROM lost_claims WHERE item_id = ? AND status IN ('pending','approved') ORDER BY id""",
            (row["id"],),
        ).fetchall()
        item["claim_requests"] = [
            {
                "id": request["id"],
                "question": request["question"],
                "status": request["status"],
                "version": request["version"],
                **({"claimant_id": request["claimant_id"], "contact_detail": request["contact_detail"]}
                   if request["status"] == "approved" else {}),
            }
            for request in requests
        ]
    elif own_claim:
        item["my_claim"] = {
            "id": own_claim["id"],
            "question": own_claim["question"],
            "status": own_claim["status"],
            "contact_detail": own_claim["contact_detail"],
        }

    if active_claim and active_claim["status"] == "approved" and (
        is_owner or active_claim["claimant_id"] == viewer_id
    ):
        item["contact_exchange"] = {
            "owner": row["contact_detail"],
            "claimant": active_claim["contact_detail"],
        }
    return item


def search_lost_found(db, args: LostFoundSearch):
    expire_lost_items(db)
    rows = db.execute(
        """SELECT * FROM lost_items
           WHERE (? IS NULL OR instr(lower(title || ' ' || description || ' ' || category || ' ' || area || ' ' || location), lower(?)) > 0)
             AND (? IS NULL OR instr(lower(area), lower(?)) > 0)
             AND (? IS NULL OR substr(occurred_at, 1, 10) >= ?)
             AND (? IS NULL OR substr(occurred_at, 1, 10) <= ?)
           ORDER BY occurred_at DESC, id DESC LIMIT 1000""",
        (args.query, args.query, args.area, args.area,
         args.from_date.isoformat() if args.from_date else None,
         args.from_date.isoformat() if args.from_date else None,
         args.to_date.isoformat() if args.to_date else None,
         args.to_date.isoformat() if args.to_date else None),
    ).fetchall()
    items = [lost_found_item(db, row, args.student_id) for row in rows]
    if args.status:
        items = [item for item in items if item["status"] == args.status]
    return {"items": items[:50]}


def create_lost_found_item(db, args: LostFoundCreate):
    now = datetime.now(UTC)
    row = db.execute(
        """INSERT INTO lost_items
           (student_id,title,description,location,kind,category,area,occurred_at,photo_data,
            contact_preference,contact_detail,created_at,expires_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING *""",
        (args.student_id, args.title, args.description, args.location, args.kind, args.category,
         args.area, args.occurred_at.isoformat(timespec="minutes"), args.photo_data,
         args.contact_preference, args.contact_detail, now.isoformat(timespec="seconds"),
         (now + timedelta(days=30)).isoformat(timespec="seconds")),
    ).fetchone()
    return {"item": lost_found_item(db, row, args.student_id)}


def create_lost_claim(db, item_id, args: LostClaimCreate):
    expire_lost_items(db)
    row = db.execute("SELECT * FROM lost_items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise ToolError(404, "没有找到物品。")
    if row["student_id"] == args.student_id:
        raise ToolError(403, "发布者不能认领自己的物品登记。")
    if row["status"] != "open" or row["is_expired"]:
        raise ToolError(409, "该物品当前不接受认领申请。")
    now = lost_found_now()
    claim = db.execute(
        """INSERT INTO lost_claims (item_id,claimant_id,question,contact_detail,created_at)
           VALUES (?,?,?,?,?) RETURNING *""",
        (item_id, args.student_id, args.question, args.contact_detail, now),
    ).fetchone()
    updated = db.execute(
        """UPDATE lost_items SET status = 'claimed', claimant = ?, version = version + 1
           WHERE id = ? AND status = 'open' AND is_expired = 0 AND version = ? RETURNING *""",
        (args.student_id, item_id, row["version"]),
    ).fetchone()
    if updated is None:
        raise ToolError(409, "物品状态或版本已变更。")
    return {"item": lost_found_item(db, updated, args.student_id), "claim": dict(claim)}


def decide_lost_claim(db, claim_id, args: LostClaimDecision):
    expire_lost_items(db)
    claim = db.execute(
        """SELECT c.*, i.student_id AS owner_id, i.status AS item_status,
                  i.is_expired, i.version AS item_version
           FROM lost_claims c JOIN lost_items i ON i.id = c.item_id WHERE c.id = ?""",
        (claim_id,),
    ).fetchone()
    if claim is None:
        raise ToolError(404, "没有找到认领申请。")
    if claim["owner_id"] != args.student_id:
        raise ToolError(403, "只有发布者可以审核认领申请。")
    if claim["status"] != "pending" or claim["item_status"] != "claimed" or claim["is_expired"]:
        raise ToolError(409, "认领申请状态已变更。")
    next_status = "approved" if args.decision == "approve" else "rejected"
    updated_claim = db.execute(
        """UPDATE lost_claims SET status = ?, version = version + 1
           WHERE id = ? AND status = 'pending' AND version = ? RETURNING *""",
        (next_status, claim_id, claim["version"]),
    ).fetchone()
    if updated_claim is None:
        raise ToolError(409, "认领申请状态已变更。")
    if args.decision == "reject":
        updated_item = db.execute(
            """UPDATE lost_items SET status = 'open', claimant = NULL, version = version + 1
               WHERE id = ? AND status = 'claimed' AND version = ? RETURNING *""",
            (claim["item_id"], claim["item_version"]),
        ).fetchone()
    else:
        updated_item = db.execute("SELECT * FROM lost_items WHERE id = ?", (claim["item_id"],)).fetchone()
    if updated_item is None:
        raise ToolError(409, "物品状态或版本已变更。")
    return {
        "item": lost_found_item(db, updated_item, args.student_id),
        "claim": {
            "id": updated_claim["id"],
            "question": updated_claim["question"],
            "status": updated_claim["status"],
            "contact_detail": updated_claim["contact_detail"] if args.decision == "approve" else None,
        },
    }


def complete_lost_handoff(db, item_id, args: LostHandoff):
    row = db.execute("SELECT * FROM lost_items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise ToolError(404, "没有找到物品。")
    claim = db.execute(
        "SELECT * FROM lost_claims WHERE item_id = ? AND status = 'approved'", (item_id,),
    ).fetchone()
    if claim is None or row["status"] != "claimed":
        raise ToolError(409, "物品尚未获批交接。")
    if args.student_id not in (row["student_id"], claim["claimant_id"]):
        raise ToolError(403, "只有发布者或已获批的认领者可以完成交接。")
    updated = db.execute(
        """UPDATE lost_items SET status = 'resolved', version = version + 1
           WHERE id = ? AND status = 'claimed' AND version = ? RETURNING *""",
        (item_id, row["version"]),
    ).fetchone()
    if updated is None:
        raise ToolError(409, "物品状态或版本已变更。")
    return {"item": lost_found_item(db, updated, args.student_id)}


def get_post(db, post_id):
    post = db.execute("SELECT id, title, body FROM posts WHERE id = ?", (post_id,)).fetchone()
    if post is None:
        raise ToolError(404, "没有找到帖子。")
    tags = db.execute("SELECT tag FROM post_tags WHERE post_id = ? ORDER BY tag", (post_id,))
    likes = db.execute("SELECT COUNT(*) FROM likes WHERE post_id = ?", (post_id,)).fetchone()[0]
    comments = db.execute("SELECT id, body FROM comments WHERE post_id = ? ORDER BY id", (post_id,))
    return {**dict(post), "tags": [row["tag"] for row in tags],
            "likes": likes, "comments": [dict(row) for row in comments]}


def list_posts(db, tag):
    ids = db.execute(
        """SELECT id FROM posts WHERE ? IS NULL OR EXISTS (
             SELECT 1 FROM post_tags WHERE post_id = posts.id AND tag = ?
           ) ORDER BY id DESC LIMIT 50""",
        (tag, tag),
    )
    return {"items": [get_post(db, row["id"]) for row in ids]}


def create_post(db, args):
    cursor = db.execute(
        "INSERT INTO posts (student_id,title,body) VALUES (?,?,?)",
        (args.student_id, args.title, args.body),
    )
    db.executemany("INSERT INTO post_tags VALUES (?,?)", [(cursor.lastrowid, tag) for tag in args.tags])
    return {"item": get_post(db, cursor.lastrowid)}


def like_post(db, post_id, args):
    get_post(db, post_id)
    db.execute("INSERT OR IGNORE INTO likes VALUES (?,?)", (post_id, args.student_id))
    return {"item": get_post(db, post_id)}


def add_comment(db, post_id, args):
    get_post(db, post_id)
    db.execute(
        "INSERT INTO comments (post_id,student_id,body) VALUES (?,?,?)",
        (post_id, args.student_id, args.body),
    )
    return {"item": get_post(db, post_id)}
