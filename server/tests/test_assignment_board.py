import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from server.main import create_app


def _due_at(days: int) -> str:
    due = datetime.now(ZoneInfo("Asia/Shanghai")) + timedelta(days=days)
    return due.replace(hour=23, minute=59, second=0, microsecond=0).isoformat()


def test_coursework_board_shares_steps_and_due_date_filter_with_home(client):
    due_at = _due_at(2)
    created = client.post(
        "/api/coursework",
        json={
            "student_id": "demo-001",
            "title": "数据分析报告",
            "course": "数据素养",
            "due_at": due_at,
            "notes": "完成初稿后检查",
            "submit_url": None,
            "priority": "high",
            "steps": [
                {"id": "collect", "text": "整理数据", "completed": False},
                {"id": "draft", "text": "撰写初稿", "completed": False},
            ],
        },
    )
    assert created.status_code == 201
    item = created.json()["item"]
    outside = client.post(
        "/api/coursework",
        json={
            "student_id": "demo-001",
            "title": "下周阅读",
            "course": "数据素养",
            "due_at": _due_at(5),
            "notes": "",
            "submit_url": None,
        },
    )
    assert outside.status_code == 201

    updated = client.patch(
        f"/api/coursework/{item['id']}",
        json={
            "student_id": "demo-001",
            "title": item["title"],
            "course": item["course"],
            "due_at": due_at,
            "notes": item["notes"],
            "submit_url": None,
            "priority": "high",
            "steps": [
                {"id": "collect", "text": "整理数据", "completed": True},
                {"id": "draft", "text": "撰写初稿", "completed": False},
            ],
        },
    )
    assert updated.status_code == 200
    assert updated.json()["item"]["steps"][0]["completed"] is True
    assert updated.json()["item"]["progress"] == 50
    retained = client.patch(
        f"/api/coursework/{item['id']}",
        json={
            "student_id": "demo-001",
            "title": item["title"],
            "course": item["course"],
            "due_at": due_at,
            "notes": item["notes"],
            "submit_url": None,
        },
    )
    assert retained.json()["item"]["priority"] == "high"
    assert retained.json()["item"]["steps"] == updated.json()["item"]["steps"]

    lower = (datetime.now(ZoneInfo("Asia/Shanghai")).date() + timedelta(days=1)).isoformat()
    upper = (datetime.now(ZoneInfo("Asia/Shanghai")).date() + timedelta(days=3)).isoformat()
    board_items = client.get(
        "/api/coursework",
        params={"student_id": "demo-001", "due_from": lower, "due_to": upper},
    ).json()["items"]
    assert [row["id"] for row in board_items] == [item["id"]]
    board_item = next(row for row in board_items if row["id"] == item["id"])
    assert board_item["priority"] == "high"
    assert board_item["steps"] == updated.json()["item"]["steps"]

    home_items = client.get(
        "/api/assignment-focus", params={"student_id": "demo-001"}
    ).json()["recent_items"]
    home_item = next(row for row in home_items if row["id"] == item["id"])
    assert home_item["priority"] == board_item["priority"]
    assert home_item["steps"] == board_item["steps"]
    assert home_item["progress"] == board_item["progress"]


def test_existing_coursework_database_gets_board_defaults(tmp_path):
    db_path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(db_path) as db:
        db.execute(
            """CREATE TABLE coursework_deadlines (
                id INTEGER PRIMARY KEY, student_id TEXT NOT NULL, title TEXT NOT NULL,
                course TEXT NOT NULL, due_at TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
                submit_url TEXT, completed INTEGER NOT NULL DEFAULT 0, completed_at TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )"""
        )
        db.execute(
            "INSERT INTO coursework_deadlines VALUES (1, 'demo-001', '已有报告', '数据素养', "
            "'2099-06-01T12:00:00Z', '', NULL, 0, NULL, '2026-01-01T00:00:00Z', "
            "'2026-01-01T00:00:00Z')"
        )

    with TestClient(create_app(db_path=db_path)) as legacy_client:
        response = legacy_client.get("/api/coursework", params={"student_id": "demo-001"})

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["title"] == "已有报告"
    assert item["priority"] == "medium"
    assert item["steps"] == []
    assert item["progress"] == 0

