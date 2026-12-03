import sqlite3

from fastapi.testclient import TestClient

from server.main import create_app


def report(client):
    response = client.post("/api/lost-found/items", json={
        "student_id": "demo-001",
        "kind": "found",
        "category": "钥匙",
        "title": "绿色钥匙串",
        "description": "带有一枚银色小星星",
        "area": "星轨教学楼",
        "location": "二楼大厅长椅附近",
        "occurred_at": "2026-12-02T13:30:00",
        "photo_data": None,
        "contact_preference": "通过校园平台联系",
        "contact_detail": "owner-contact@example.invalid",
    })
    assert response.status_code == 201
    return response.json()["item"]


def test_report_search_claim_approval_and_handoff(client):
    created = report(client)
    assert created["status"] == "open"
    assert created["is_owner"] is True
    assert "contact_detail" not in created

    found = client.get("/api/lost-found/items", params={
        "student_id": "demo-002", "query": "钥匙串", "area": "星轨",
        "from_date": "2026-12-02", "to_date": "2026-12-02",
    }).json()["items"]
    assert len(found) == 1
    assert found[0]["id"] == created["id"]
    assert found[0]["status"] == "open"
    assert "contact_exchange" not in found[0]

    claim_response = client.post(f"/api/lost-found/items/{created['id']}/claims", json={
        "student_id": "demo-002",
        "question": "钥匙上有几把钥匙？",
        "contact_detail": "claimant-contact@example.invalid",
    })
    assert claim_response.status_code == 201
    claim = claim_response.json()["claim"]
    assert claim["status"] == "pending"

    owner_view = client.get("/api/lost-found/items", params={"student_id": "demo-001"}).json()["items"]
    item = next(item for item in owner_view if item["id"] == created["id"])
    assert item["status"] == "pending_review"
    assert item["claim_requests"][0]["question"] == "钥匙上有几把钥匙？"
    assert "contact_detail" not in item["claim_requests"][0]

    denied = client.post(f"/api/lost-found/claims/{claim['id']}/decision", json={
        "student_id": "demo-003", "decision": "approve",
    })
    assert denied.status_code == 403
    approved = client.post(f"/api/lost-found/claims/{claim['id']}/decision", json={
        "student_id": "demo-001", "decision": "approve",
    })
    assert approved.status_code == 200
    assert approved.json()["item"]["status"] == "handoff"
    assert approved.json()["item"]["contact_exchange"] == {
        "owner": "owner-contact@example.invalid",
        "claimant": "claimant-contact@example.invalid",
    }

    claimant_view = client.get("/api/lost-found/items", params={"student_id": "demo-002"}).json()["items"]
    claimant_item = next(item for item in claimant_view if item["id"] == created["id"])
    assert claimant_item["contact_exchange"]["owner"] == "owner-contact@example.invalid"
    stranger_view = client.get("/api/lost-found/items", params={"student_id": "demo-003"}).json()["items"]
    stranger_item = next(item for item in stranger_view if item["id"] == created["id"])
    assert "contact_exchange" not in stranger_item

    complete = client.post(f"/api/lost-found/items/{created['id']}/handoff", json={
        "student_id": "demo-002", "action": "complete",
    })
    assert complete.status_code == 200
    assert complete.json()["item"]["status"] == "resolved"


def test_expired_report_cannot_be_claimed(client):
    created = report(client)
    store = client.app.state.store
    with store.connection(write=True) as db:
        db.execute("UPDATE lost_items SET expires_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (created["id"],))

    listed = client.get("/api/lost-found/items", params={"student_id": "demo-002"}).json()["items"]
    expired = next(item for item in listed if item["id"] == created["id"])
    assert expired["status"] == "expired"
    claim = client.post(f"/api/lost-found/items/{created['id']}/claims", json={
        "student_id": "demo-002", "question": "我可以认领吗？",
    })
    assert claim.status_code == 409


def test_existing_database_lost_items_migrate(tmp_path):
    db_path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(db_path) as db:
        db.execute("""CREATE TABLE lost_items (
            id INTEGER PRIMARY KEY, student_id TEXT NOT NULL, title TEXT NOT NULL,
            description TEXT NOT NULL, location TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('lost','found')),
            status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','claimed','resolved')),
            claimant TEXT, version INTEGER NOT NULL DEFAULT 1
        )""")
        db.execute(
            "INSERT INTO lost_items (id,student_id,title,description,location,kind) "
            "VALUES (10,'demo-001','遗失的校卡','银色校卡套','教学楼','lost')"
        )

    with TestClient(create_app(db_path)) as client:
        items = client.get("/api/lost-found/items", params={"student_id": "demo-002"}).json()["items"]
        migrated = next(item for item in items if item["id"] == 10)
        assert migrated["category"] == "其他"
        assert migrated["area"] == "校园其他区域"
        assert migrated["status"] == "open"
