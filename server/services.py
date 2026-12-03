"""Structured campus tools and community operations."""

from datetime import UTC, datetime

from .models import Booking, Classrooms, LostSearch, LostWrite, Schedule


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
    return {
        key: value for key, value in dict(row).items()
        if key not in {"student_id", "claimant"}
    }


def search_lost_and_found(db, args: LostSearch):
    rows = db.execute(
        """SELECT * FROM lost_items WHERE (? IS NULL OR status = ?)
           AND (? IS NULL OR instr(lower(title || ' ' || description || ' ' || location), lower(?)) > 0)
           ORDER BY id DESC LIMIT 50""",
        (args.status, args.status, args.query, args.query),
    )
    return {"items": [public_lost_item(row) for row in rows]}


def recommend(db, item):
    rows = db.execute(
        "SELECT * FROM lost_items WHERE kind <> ? AND status = 'open' ORDER BY id DESC",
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
