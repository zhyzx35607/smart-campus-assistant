"""SQLite schema, seed data and transactional connection lifecycle."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .knowledge import POLICY_SCHEMA, seed_policies

SCHEMA = """
CREATE TABLE IF NOT EXISTS classrooms (
    id TEXT PRIMARY KEY, building TEXT NOT NULL, name TEXT NOT NULL, capacity INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS schedule (
    id INTEGER PRIMARY KEY, student_id TEXT NOT NULL, weekday INTEGER NOT NULL,
    kind TEXT NOT NULL, title TEXT NOT NULL, classroom_id TEXT NOT NULL REFERENCES classrooms(id),
    start TEXT NOT NULL, end TEXT NOT NULL, date TEXT
);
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
    claimant TEXT, version INTEGER NOT NULL DEFAULT 1
);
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
"""

CLASSROOMS = (
    ("orbit-101", "星轨教学楼", "101", 28),
    ("orbit-204", "星轨教学楼", "204", 48),
    ("light-201", "晨光教学楼", "201", 60),
    ("light-302", "晨光教学楼", "302", 36),
)
ROOMS = (("nova-a", "星图图书馆 · 新星 A", 4), ("nova-b", "星图图书馆 · 新星 B", 8))
SCHEDULE = (
    (1, "demo-001", 1, "course", "数据素养", "orbit-101", "09:00", "10:30", None),
    (2, "demo-001", 3, "course", "星图设计", "orbit-204", "14:00", "15:30", None),
    (3, "demo-001", 5, "course", "协作写作", "light-201", "10:00", "11:30", None),
    (4, "demo-001", 5, "exam", "数据素养期末考", "light-302", "10:00", "11:30", "2027-01-15"),
    (5, "demo-002", 2, "course", "校园生态", "light-201", "13:30", "15:00", None),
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
            db.executemany("INSERT OR IGNORE INTO classrooms VALUES (?, ?, ?, ?)", CLASSROOMS)
            db.executemany("INSERT OR IGNORE INTO rooms VALUES (?, ?, ?)", ROOMS)
            db.executemany("INSERT OR IGNORE INTO schedule VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", SCHEDULE)
            seed_policies(db)
            db.execute(
                "INSERT OR IGNORE INTO lost_items (id,student_id,title,description,location,kind) VALUES "
                "(1,'demo-002','蓝色笔记本','封面有星形贴纸','星图图书馆','found'),"
                "(2,'demo-002','银色水杯','杯套带深蓝色挂绳','星轨教学楼','lost')"
            )
            db.execute(
                "INSERT OR IGNORE INTO posts VALUES "
                "(1,'demo-002','欢迎来到星云大学广场','一起分享学习计划与校园活动。')"
            )
            db.execute("INSERT OR IGNORE INTO post_tags VALUES (1,'校园生活')")
            db.execute(
                """INSERT OR IGNORE INTO textbook_listings
                   (id,seller_id,title,course_code,isbn,condition,price,pickup_area,status) VALUES
                   (1,'demo-002','大学英语（第三版）','ENG101','9787040553912','good',18,'星图图书馆','available'),
                   (2,'demo-001','高等数学上册','MATH101','9787040396633','fair',12,'星轨教学楼','reserved'),
                   (3,'demo-002','计算机科学导论','CS100',NULL,'like_new',25,'晨光教学楼','sold')"""
            )
            db.execute(
                """INSERT OR IGNORE INTO textbook_reservations
                   (id,listing_id,buyer_id,status,completed_at,handover_summary) VALUES
                   (1,2,'demo-002','active',NULL,NULL),
                   (2,3,'demo-001','completed',strftime('%Y-%m-%dT%H:%M:%fZ','now'),
                    '买家 demo-001 已在晨光教学楼与卖家 demo-002 完成交接。')"""
            )
