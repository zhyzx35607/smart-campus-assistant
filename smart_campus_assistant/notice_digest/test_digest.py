import json
from datetime import date

from smart_campus_assistant.notice_digest import Notice, filter_notices, format_notices, load_notices


def test_filter_notices_matches_any_keyword_in_title_or_content(tmp_path):
    source = tmp_path / "notices.json"
    source.write_text(
        json.dumps(
            {
                "notices": [
                    {
                        "id": "n1",
                        "title": "课程调整",
                        "content": "教室变更",
                        "published_at": "2026-12-22",
                    },
                    {
                        "id": "n2",
                        "title": "期末安排",
                        "content": "考试时间已公布",
                        "published_at": "2026-12-22",
                    },
                    {
                        "id": "n3",
                        "title": "课程通知",
                        "content": "考试周安排",
                        "published_at": "2026-12-21",
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    notices = load_notices(source)

    assert [
        notice.id
        for notice in filter_notices(notices, ["课程", "考试"], date(2026, 12, 22))
    ] == ["n1", "n2"]


def test_filter_notices_without_keywords_returns_all_notices_on_date():
    notices = [
        Notice("today", "活动", "报名开始", date(2026, 12, 22)),
        Notice("other-day", "活动", "报名结束", date(2026, 12, 21)),
        Notice("tomorrow", "活动", "报名继续", date(2026, 12, 23)),
    ]

    assert [notice.id for notice in filter_notices(notices, target_date=date(2026, 12, 22))] == ["today"]


def test_format_notices_explains_empty_result_in_simplified_chinese():
    assert format_notices([], date(2026, 12, 22)) == "2026-12-22 没有符合条件的校园通知。"
