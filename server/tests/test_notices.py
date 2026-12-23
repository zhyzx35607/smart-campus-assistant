from datetime import timedelta

from smart_campus_assistant.notice_digest import load_notices


def test_notice_api_reuses_shared_source_for_keywords_and_dates(client):
    notices = load_notices()
    target_date = next(
        notice.published_at
        for notice in notices
        if notice.title == "关于2026年春季学期期中教学检查工作的通知"
    )

    response = client.get(
        "/api/notices",
        params=[
            ("date", target_date.isoformat()),
            ("keyword", "教学"),
            ("keyword", "热水"),
        ],
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["date"] == target_date.isoformat()
    assert {item["title"] for item in payload["items"]} == {
        "关于2026年春季学期期中教学检查工作的通知",
        "星轨区学生公寓热水系统维护停水通告",
    }

    assert all(item["published_at"] == target_date.isoformat() for item in payload["items"])

    empty_date = target_date - timedelta(days=1)
    empty_date_response = client.get(
        "/api/notices",
        params={"date": empty_date.isoformat(), "keyword": "教学"},
    )
    assert empty_date_response.status_code == 200
    assert empty_date_response.json() == {"date": empty_date.isoformat(), "items": []}


def test_notice_api_returns_empty_result_in_simplified_chinese(client):
    response = client.get("/api/notices", params={"keyword": "不存在的校园通知"})

    assert response.status_code == 200
    assert response.json()["items"] == []
