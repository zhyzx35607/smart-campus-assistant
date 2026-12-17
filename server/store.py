"""SQLite schema, seed data and transactional connection lifecycle."""

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .knowledge import POLICY_SCHEMA, seed_policies

SCHEMA = """
CREATE TABLE IF NOT EXISTS classrooms (
    id TEXT PRIMARY KEY, building TEXT NOT NULL, name TEXT NOT NULL, capacity INTEGER NOT NULL,
    campus TEXT NOT NULL DEFAULT '星轨校区', room_type TEXT NOT NULL DEFAULT '普通教室'
);
CREATE TABLE IF NOT EXISTS schedule (
    id INTEGER PRIMARY KEY, student_id TEXT NOT NULL, weekday INTEGER NOT NULL,
    kind TEXT NOT NULL, title TEXT NOT NULL, classroom_id TEXT NOT NULL REFERENCES classrooms(id),
    start TEXT NOT NULL, end TEXT NOT NULL, date TEXT
);
CREATE TABLE IF NOT EXISTS schedule_instructors (
    schedule_id INTEGER PRIMARY KEY REFERENCES schedule(id) ON DELETE CASCADE,
    instructor_name TEXT NOT NULL CHECK(length(trim(instructor_name)) > 0)
);
CREATE TABLE IF NOT EXISTS course_calendar_terms (
    student_id TEXT PRIMARY KEY, semester_name TEXT NOT NULL,
    start_date TEXT NOT NULL, end_date TEXT NOT NULL, time_zone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS course_week_patterns (
    schedule_id INTEGER PRIMARY KEY REFERENCES schedule(id) ON DELETE CASCADE,
    teaching_weeks TEXT NOT NULL DEFAULT '',
    week_parity TEXT CHECK(week_parity IN ('odd','even') OR week_parity IS NULL)
);
CREATE TABLE IF NOT EXISTS course_schedule_adjustments (
    id INTEGER PRIMARY KEY, student_id TEXT NOT NULL,
    schedule_id INTEGER REFERENCES schedule(id) ON DELETE CASCADE,
    action TEXT NOT NULL CHECK(action IN ('cancel','move','add')),
    original_date TEXT, date TEXT, title TEXT, start TEXT, end TEXT,
    building TEXT, classroom TEXT, reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS course_adjustment_student_date
    ON course_schedule_adjustments(student_id, original_date, date);
CREATE TABLE IF NOT EXISTS room_blocks (
    room_id TEXT NOT NULL REFERENCES classrooms(id), date TEXT NOT NULL,
    start TEXT NOT NULL, end TEXT NOT NULL, PRIMARY KEY (room_id, date, start)
);
CREATE TABLE IF NOT EXISTS rooms (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, capacity INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY, room_id TEXT NOT NULL REFERENCES rooms(id), student_id TEXT NOT NULL,
    date TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'booked' CHECK(status IN ('booked','cancelled')),
    version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS booking_slots ON bookings(room_id, date, status, start, end);
CREATE TABLE IF NOT EXISTS lost_items (
    id INTEGER PRIMARY KEY, student_id TEXT NOT NULL, title TEXT NOT NULL,
    description TEXT NOT NULL, location TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('lost','found')),
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','claimed','resolved')),
    claimant TEXT, version INTEGER NOT NULL DEFAULT 1,
    category TEXT NOT NULL DEFAULT '其他', area TEXT NOT NULL DEFAULT '校园其他区域',
    occurred_at TEXT NOT NULL DEFAULT '2026-01-01T00:00:00', photo_data TEXT,
    contact_preference TEXT NOT NULL DEFAULT '应用内沟通', contact_detail TEXT,
    created_at TEXT NOT NULL DEFAULT '', expires_at TEXT NOT NULL DEFAULT '',
    is_expired INTEGER NOT NULL DEFAULT 0 CHECK(is_expired IN (0,1))
);
CREATE TABLE IF NOT EXISTS lost_claims (
    id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES lost_items(id),
    claimant_id TEXT NOT NULL, question TEXT NOT NULL, contact_detail TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected','expired')),
    version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_lost_claim ON lost_claims(item_id)
    WHERE status IN ('pending','approved');
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY, student_id TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS post_tags (
    post_id INTEGER NOT NULL REFERENCES posts(id), tag TEXT NOT NULL, PRIMARY KEY(post_id, tag)
);
CREATE TABLE IF NOT EXISTS likes (
    post_id INTEGER NOT NULL REFERENCES posts(id), student_id TEXT NOT NULL,
    PRIMARY KEY(post_id, student_id)
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY, post_id INTEGER NOT NULL REFERENCES posts(id),
    student_id TEXT NOT NULL, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS textbook_listings (
    id INTEGER PRIMARY KEY, seller_id TEXT NOT NULL, title TEXT NOT NULL, course_code TEXT NOT NULL,
    isbn TEXT, condition TEXT NOT NULL, price NUMERIC NOT NULL CHECK(price >= 0),
    pickup_area TEXT NOT NULL, cover_image TEXT,
    status TEXT NOT NULL DEFAULT 'available' CHECK(status IN ('available','reserved','sold')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS textbook_search ON textbook_listings(status, course_code, title);
CREATE TABLE IF NOT EXISTS textbook_reservations (
    id INTEGER PRIMARY KEY, listing_id INTEGER NOT NULL REFERENCES textbook_listings(id),
    buyer_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','cancelled','released','completed')),
    reserved_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    completed_at TEXT, handover_summary TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_textbook_reservation
    ON textbook_reservations(listing_id) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS textbook_reservation_buyer
    ON textbook_reservations(buyer_id, status, reserved_at);
CREATE TABLE IF NOT EXISTS study_sessions (
    id INTEGER PRIMARY KEY, creator_id TEXT NOT NULL, course TEXT NOT NULL,
    starts_at TEXT NOT NULL, location TEXT NOT NULL, capacity INTEGER NOT NULL CHECK(capacity BETWEEN 2 AND 30),
    note TEXT, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS study_session_search ON study_sessions(starts_at, id);
CREATE TABLE IF NOT EXISTS study_session_members (
    session_id INTEGER NOT NULL REFERENCES study_sessions(id) ON DELETE CASCADE,
    student_id TEXT NOT NULL, joined_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    PRIMARY KEY(session_id, student_id)
);
CREATE INDEX IF NOT EXISTS study_session_member_student ON study_session_members(student_id, session_id);
CREATE TABLE IF NOT EXISTS exam_study_plans (
    id INTEGER PRIMARY KEY, student_id TEXT NOT NULL, course TEXT NOT NULL,
    exam_date TEXT NOT NULL, weekly_availability TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS exam_study_plan_student ON exam_study_plans(student_id, exam_date);
CREATE TABLE IF NOT EXISTS exam_study_tasks (
    id INTEGER PRIMARY KEY, plan_id INTEGER NOT NULL REFERENCES exam_study_plans(id) ON DELETE CASCADE,
    chapter TEXT NOT NULL, sequence INTEGER NOT NULL, part INTEGER NOT NULL, parts INTEGER NOT NULL,
    estimated_minutes INTEGER NOT NULL CHECK(estimated_minutes > 0), scheduled_date TEXT,
    completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1)), completed_at TEXT
);
CREATE INDEX IF NOT EXISTS exam_study_task_plan ON exam_study_tasks(plan_id, sequence, id);
CREATE TABLE IF NOT EXISTS study_gap_plans (
    id INTEGER PRIMARY KEY,
    student_id TEXT NOT NULL,
    task TEXT NOT NULL,
    date TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS study_gap_plan_student_date
    ON study_gap_plans(student_id, date, start, end, id);
CREATE TABLE IF NOT EXISTS course_notes (
    id INTEGER PRIMARY KEY,
    student_id TEXT NOT NULL,
    course TEXT NOT NULL,
    title TEXT NOT NULL,
    note_date TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS course_notes_student_date
    ON course_notes(student_id, course, note_date DESC, updated_at DESC, id DESC);
CREATE TABLE IF NOT EXISTS coursework_deadlines (
    id INTEGER PRIMARY KEY,
    student_id TEXT NOT NULL,
    title TEXT NOT NULL,
    course TEXT NOT NULL,
    due_at TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    submit_url TEXT,
    completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1)),
    priority TEXT NOT NULL DEFAULT 'medium' CHECK(priority IN ('low','medium','high')),
    steps TEXT NOT NULL DEFAULT '[]',
    completed_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS coursework_student_due
    ON coursework_deadlines(student_id, completed, due_at, id);
CREATE TABLE IF NOT EXISTS assignment_focus (
    student_id TEXT NOT NULL,
    coursework_id INTEGER NOT NULL REFERENCES coursework_deadlines(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    PRIMARY KEY (student_id, coursework_id)
);
CREATE INDEX IF NOT EXISTS assignment_focus_student ON assignment_focus(student_id, coursework_id);
CREATE TABLE IF NOT EXISTS exam_itinerary_items (
    id INTEGER PRIMARY KEY,
    student_id TEXT NOT NULL,
    course TEXT,
    title TEXT,
    date TEXT NOT NULL,
    start TEXT NOT NULL,
    duration_minutes INTEGER NOT NULL CHECK(duration_minutes BETWEEN 1 AND 1440),
    location TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    packing_items TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK(course IS NOT NULL OR title IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS exam_itinerary_student_date
    ON exam_itinerary_items(student_id, date, start, id);
CREATE TABLE IF NOT EXISTS study_review_plans (
    id INTEGER PRIMARY KEY,
    student_id TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK(source_type IN ('course','coursework','exam','scheduled_exam')),
    source_id INTEGER NOT NULL,
    source_title TEXT NOT NULL,
    course TEXT NOT NULL,
    due_date TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS study_review_plan_student_due
    ON study_review_plans(student_id, due_date, id);
CREATE TABLE IF NOT EXISTS study_review_tasks (
    id INTEGER PRIMARY KEY,
    plan_id INTEGER NOT NULL REFERENCES study_review_plans(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    scheduled_date TEXT NOT NULL,
    estimated_minutes INTEGER NOT NULL CHECK(estimated_minutes BETWEEN 1 AND 1440),
    completed INTEGER NOT NULL DEFAULT 0 CHECK(completed IN (0,1)),
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS study_review_task_plan_date
    ON study_review_tasks(plan_id, scheduled_date, id);
CREATE INDEX IF NOT EXISTS study_review_task_date_plan
    ON study_review_tasks(scheduled_date, plan_id, completed, id);
CREATE TABLE IF NOT EXISTS office_hour_slots (
    id INTEGER PRIMARY KEY,
    instructor_id TEXT NOT NULL,
    instructor_name TEXT NOT NULL,
    course_code TEXT NOT NULL,
    course_title TEXT NOT NULL,
    date TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT NOT NULL,
    location TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'available' CHECK(status IN ('available','booked'))
);
CREATE INDEX IF NOT EXISTS office_hour_slot_search
    ON office_hour_slots(status, date, start, course_code);
CREATE TABLE IF NOT EXISTS office_hour_appointments (
    id INTEGER PRIMARY KEY,
    slot_id INTEGER NOT NULL REFERENCES office_hour_slots(id),
    student_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'booked' CHECK(status IN ('booked','cancelled')),
    cancelled_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_booked_office_hour_appointment
    ON office_hour_appointments(slot_id) WHERE status = 'booked';
CREATE INDEX IF NOT EXISTS office_hour_appointment_student
    ON office_hour_appointments(student_id, status, slot_id);
CREATE TABLE IF NOT EXISTS campus_events (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    location TEXT NOT NULL,
    registration_info TEXT
);
CREATE INDEX IF NOT EXISTS campus_event_date
    ON campus_events(date, start_time, id);
CREATE TABLE IF NOT EXISTS campus_event_favorites (
    student_id TEXT NOT NULL,
    event_id INTEGER NOT NULL REFERENCES campus_events(id) ON DELETE CASCADE,
    PRIMARY KEY (student_id, event_id)
);
"""

CLASSROOMS = (
    ("orbit-101", "星轨教学楼", "101", 28, "星轨校区", "普通教室"),
    ("orbit-204", "星轨教学楼", "204", 48, "星轨校区", "阶梯教室"),
    ("light-201", "晨光教学楼", "201", 60, "晨光校区", "普通教室"),
    ("light-302", "晨光教学楼", "302", 36, "晨光校区", "阶梯教室"),
)
ROOMS = (("nova-a", "星图图书馆 · 新星 A", 4), ("nova-b", "星图图书馆 · 新星 B", 8))
SCHEDULE = (
    (1, "demo-001", 1, "course", "数据素养", "orbit-101", "09:00", "10:30", None),
    (2, "demo-001", 3, "course", "星图设计", "orbit-204", "14:00", "15:30", None),
    (3, "demo-001", 5, "course", "协作写作", "light-201", "10:00", "11:30", None),
    (4, "demo-001", 5, "exam", "数据素养期末考", "light-302", "10:00", "11:30", "2027-01-15"),
    (5, "demo-002", 2, "course", "校园生态", "light-201", "13:30", "15:00", None),
    (6, "demo-001", 2, "course", "数字叙事", "light-302", "13:00", "14:30", None),
)
SCHEDULE_INSTRUCTORS = (
    (1, "林知远"),
    (2, "周予安"),
    (3, "陈星澜"),
    (5, "许清和"),
    (6, "沈明川"),
)
COURSE_TERMS = (
    ("demo-001", "2026 秋季学期", "2026-09-07", "2026-12-25", "Asia/Shanghai"),
    ("demo-002", "2026 秋季学期", "2026-09-07", "2026-12-25", "Asia/Shanghai"),
)
COURSE_WEEK_PATTERNS = (
    (1, "1-16", None),
    (2, "", "odd"),
    (3, "", "even"),
    (5, "", None),
    (6, "2,4,6,8,10,12,14,16", None),
)
COURSE_ADJUSTMENTS = (
    (1, "demo-001", 1, "move", "2026-10-05", "2026-10-06", None, None, None,
     None, None, "国庆假期调课"),
    (2, "demo-001", 1, "cancel", "2026-11-02", None, None, None, None,
     None, None, "校级活动停课"),
)


def seed_campus_events(db):
    if db.execute("SELECT 1 FROM campus_events LIMIT 1").fetchone():
        return
    initialized_on = datetime.now(UTC).date()
    samples = (
        (1, "星图社团体验市集", "认识校园社团，体验手作、桌游与公益活动。", 1,
         "16:00", "19:00", "星图广场", "无需报名，现场参与。"),
        (2, "校园夜空观测会", "跟随天文社认识当晚星座，并体验望远镜观测。", 3,
         "19:00", "21:00", "星轨天文台", "请通过校园活动中心提前报名。"),
        (3, "旧物创意工作坊", "带一件闲置小物，和同学一起改造再利用。", 6,
         "14:00", "16:00", "晨光教学楼 204", None),
    )
    db.executemany(
        """INSERT INTO campus_events
           (id, title, description, date, start_time, end_time, location, registration_info)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            (event_id, title, description, (initialized_on + timedelta(days=offset)).isoformat(),
             start_time, end_time, location, registration_info)
            for event_id, title, description, offset, start_time, end_time, location, registration_info
            in samples
        ),
    )


class Store:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connection(self, *, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA + POLICY_SCHEMA)
        with self.connection(write=True) as db:
            migrate_lost_items(db)
            migrate_classrooms(db)
            migrate_coursework_deadlines(db)
            seed_campus_events(db)
            db.executemany(
                """INSERT OR IGNORE INTO classrooms
                   (id,building,name,capacity,campus,room_type) VALUES (?,?,?,?,?,?)""",
                CLASSROOMS,
            )
            db.executemany(
                "UPDATE classrooms SET campus = ?, room_type = ? WHERE id = ?",
                ((campus, room_type, room_id) for room_id, _, _, _, campus, room_type in CLASSROOMS),
            )
            db.executemany("INSERT OR IGNORE INTO rooms VALUES (?, ?, ?)", ROOMS)
            db.executemany("INSERT OR IGNORE INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", SCHEDULE)
            db.executemany(
                "INSERT OR IGNORE INTO schedule_instructors (schedule_id,instructor_name) VALUES (?,?)",
                SCHEDULE_INSTRUCTORS,
            )
            db.executemany(
                "INSERT OR IGNORE INTO course_calendar_terms VALUES (?, ?, ?, ?, ?)", COURSE_TERMS
            )
            db.executemany(
                "INSERT OR IGNORE INTO course_week_patterns VALUES (?, ?, ?)", COURSE_WEEK_PATTERNS
            )
            db.executemany(
                """INSERT OR IGNORE INTO course_schedule_adjustments
                   (id,student_id,schedule_id,action,original_date,date,title,start,end,
                    building,classroom,reason) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                COURSE_ADJUSTMENTS,
            )
            seed_policies(db)
            created_at = datetime.now(UTC)
            expires_at = created_at + timedelta(days=30)
            db.execute(
                """INSERT OR IGNORE INTO lost_items
                   (id,student_id,title,description,location,kind,category,area,occurred_at,
                    contact_preference,created_at,expires_at) VALUES
                   (1,'demo-002','蓝色笔记本','封面有星形贴纸','星图图书馆','found','书籍',
                    '图书馆','2026-12-02T13:30:00','通过校园平台联系',?,?),
                   (2,'demo-002','银色水杯','杯套带深蓝色挂绳','星轨教学楼','lost','水杯',
                    '星轨教学楼','2026-12-01T10:00:00','校内公共地点交接',?,?)""",
                (created_at.isoformat(timespec="seconds"), expires_at.isoformat(timespec="seconds"),
                 created_at.isoformat(timespec="seconds"), expires_at.isoformat(timespec="seconds")),
            )
            db.execute(
                "INSERT OR IGNORE INTO posts VALUES "
                "(1,'demo-002','欢迎来到星云大学广场','一起分享学习计划与校园活动。')"
            )
            db.execute("INSERT OR IGNORE INTO post_tags VALUES (1,'校园生活')")


def migrate_classrooms(db):
    columns = {row[1] for row in db.execute("PRAGMA table_info(classrooms)")}
    if "campus" not in columns:
        db.execute("ALTER TABLE classrooms ADD COLUMN campus TEXT NOT NULL DEFAULT '星轨校区'")
    if "room_type" not in columns:
        db.execute("ALTER TABLE classrooms ADD COLUMN room_type TEXT NOT NULL DEFAULT '普通教室'")


def migrate_coursework_deadlines(db):
    """Add assignment-board fields to databases created by older app versions."""
    columns = {row[1] for row in db.execute("PRAGMA table_info(coursework_deadlines)")}
    if "priority" not in columns:
        db.execute(
            "ALTER TABLE coursework_deadlines ADD COLUMN priority "
            "TEXT NOT NULL DEFAULT 'medium' CHECK(priority IN ('low','medium','high'))"
        )
    if "steps" not in columns:
        db.execute("ALTER TABLE coursework_deadlines ADD COLUMN steps TEXT NOT NULL DEFAULT '[]'")


def migrate_lost_items(db):
    columns = {row[1] for row in db.execute("PRAGMA table_info(lost_items)")}
    additions = {
        "category": "TEXT NOT NULL DEFAULT '其他'",
        "area": "TEXT NOT NULL DEFAULT '校园其他区域'",
        "occurred_at": "TEXT NOT NULL DEFAULT '2026-01-01T00:00:00'",
        "photo_data": "TEXT",
        "contact_preference": "TEXT NOT NULL DEFAULT '应用内沟通'",
        "contact_detail": "TEXT",
        "created_at": "TEXT NOT NULL DEFAULT ''",
        "expires_at": "TEXT NOT NULL DEFAULT ''",
        "is_expired": "INTEGER NOT NULL DEFAULT 0 CHECK(is_expired IN (0,1))",
    }
    for name, definition in additions.items():
        if name not in columns:
            db.execute(f"ALTER TABLE lost_items ADD COLUMN {name} {definition}")

    created_at = datetime.now(UTC)
    expires_at = created_at + timedelta(days=30)
    db.execute(
        "UPDATE lost_items SET created_at = ?, expires_at = ? WHERE created_at = '' OR expires_at = ''",
        (created_at.isoformat(timespec="seconds"), expires_at.isoformat(timespec="seconds")),
    )
    db.execute(
        "UPDATE lost_items SET category = '书籍', area = '图书馆' WHERE id = 1 AND title = '蓝色笔记本'"
    )
    db.execute(
        "UPDATE lost_items SET category = '水杯', area = '星轨教学楼' WHERE id = 2 AND title = '银色水杯'"
    )
