from datetime import date

from smart_campus_assistant.notice_digest import Notice


def test_notice_application_guide_returns_provenance_and_reconstructible_excerpts(
    client, monkeypatch
):
    notice = Notice(
        id="guide-api",
        title="学生资助申请安排",
        content=(
            "申请材料：\n"
            "1. 申请表\n"
            "2. 在读证明\n"
            "办理步骤：\n"
            "1. 登录平台填写申请表\n"
            "2. 上传材料并提交申请\n"
            "办理入口：https://example.invalid/apply。\n"
            "办理地点：学生服务大厅资助窗口。\n"
            "网上申请截止时间为2026年12月28日17:00。\n"
            "纸质材料提交截止日期为2026年12月29日。"
        ),
        published_at=date(2026, 12, 20),
        tag="学生资助",
        source="学生资助事务办公室",
        url="https://example.invalid/notices/guide-api",
    )
    monkeypatch.setattr("server.main.load_notices", lambda: [notice])

    response = client.get(f"/api/notices/{notice.id}/guide")

    assert response.status_code == 200
    payload = response.json()
    assert payload["notice"] == {
        "id": notice.id,
        "title": notice.title,
        "content": notice.content,
        "published_at": notice.published_at.isoformat(),
        "tag": notice.tag,
        "source": notice.source,
        "url": notice.url,
    }
    assert payload["statuses"] == {
        "materials": "已明确说明",
        "steps": "已明确说明",
        "entry": "已明确说明",
    }
    assert [item["text"] for item in payload["materials"]] == ["申请表", "在读证明"]
    assert [item["text"] for item in payload["steps"]] == [
        "登录平台填写申请表",
        "上传材料并提交申请",
    ]
    assert [(item["kind"], item["value"]) for item in payload["entry_points"]] == [
        ("link", "https://example.invalid/apply"),
        ("location", "学生服务大厅资助窗口"),
    ]

    assert [task["deadline"] for task in payload["deadline_tasks"]] == [
        "2026-12-28 17:00",
        "2026-12-29",
    ]
    for section in ("materials", "steps", "entry_points", "deadline_tasks"):
        for item in payload[section]:
            assert 0 <= item["start"] < item["end"] <= len(notice.content)
            assert item["excerpt"] == notice.content[item["start"] : item["end"]]


def test_notice_application_guide_reports_missing_sections_without_notice_metadata(
    client, monkeypatch
):
    notice = Notice(
        id="guide-sparse",
        title="阅览室开放公告",
        content="东区阅览室将于2026年12月26日恢复开放。",
        published_at=date(2026, 12, 20),
    )
    monkeypatch.setattr("server.main.load_notices", lambda: [notice])

    response = client.get(f"/api/notices/{notice.id}/guide")

    assert response.status_code == 200
    payload = response.json()
    assert payload["notice"] == {
        "id": notice.id,
        "title": notice.title,
        "content": notice.content,
        "published_at": notice.published_at.isoformat(),
    }
    assert payload["materials"] == payload["steps"] == payload["entry_points"] == []
    assert [task["deadline"] for task in payload["deadline_tasks"]] == [None]
    assert payload["statuses"] == {
        "materials": "未明确说明",
        "steps": "未明确说明",
        "entry": "未明确说明",
    }


def test_notice_application_guide_returns_chinese_not_found_error(client):
    response = client.get("/api/notices/does-not-exist/guide")

    assert response.status_code == 404
    assert response.json() == {"detail": "未找到该校园通知。"}
