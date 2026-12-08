"""个人课表按教学周展开和日历序列化。"""

from smart_campus_assistant.course_calendar_export import (
    build_course_calendar_ics,
    expand_course_events,
)


def _courses():
    return [
        {"id": "weekly", "title": "数据素养", "weekday": 1, "start": "09:00", "end": "10:30", "building": "星轨教学楼", "classroom": "101"},
        {"id": "odd", "title": "星图设计", "weekday": 3, "start": "14:00", "end": "15:30", "location": "星图教学楼 204", "week_parity": "odd"},
        {"id": "even", "title": "协作写作", "weekday": 5, "start": "10:00", "end": "11:00", "location": "星图教学楼 101", "week_parity": "even"},
        {"id": "selected", "title": "数字叙事", "weekday": 4, "start": "13:00", "end": "14:00", "location": "晨光教学楼 302", "teaching_weeks": "1,4,6"},
    ]


def test_expands_week_parity_selected_weeks_and_schedule_changes():
    events = expand_course_events(
        _courses(),
        "2026-09-07",
        "2026-10-16",
        [
            {"schedule_id": "weekly", "action": "cancel", "original_date": "2026-10-05"},
            {
                "schedule_id": "weekly",
                "action": "move",
                "original_date": "2026-10-12",
                "date": "2026-10-13",
                "start": "11:30",
                "end": "13:00",
                "building": "晨光教学楼",
                "classroom": "205",
            },
        ],
    )
    dates = {(event.course, event.date.isoformat()): event for event in events}

    assert ("星图设计", "2026-09-09") in dates
    assert ("星图设计", "2026-09-23") in dates
    assert ("星图设计", "2026-10-07") in dates
    assert ("星图设计", "2026-09-16") not in dates
    assert ("协作写作", "2026-09-11") not in dates
    assert ("协作写作", "2026-09-18") in dates
    assert ("协作写作", "2026-10-02") in dates
    assert ("数字叙事", "2026-09-10") in dates
    assert ("数字叙事", "2026-10-01") in dates
    assert ("数字叙事", "2026-10-15") in dates

    assert ("数据素养", "2026-10-05") not in dates
    moved = dates[("数据素养", "2026-10-13")]
    assert (moved.start, moved.end, moved.room) == ("11:30", "13:00", "晨光教学楼 205")
    assert dates[("数据素养", "2026-09-07")].room == "星轨教学楼 101"


def test_calendar_uses_semester_timezone_and_selected_reminder():
    content = build_course_calendar_ics(
        _courses(),
        "2026-09-07",
        "2026-09-07",
        time_zone="Asia/Shanghai",
        alert_minutes=30,
    )

    assert "TZID:Asia/Shanghai\r\n" in content
    assert "DTSTART;TZID=Asia/Shanghai:20260907T090000\r\n" in content
    assert "DTEND;TZID=Asia/Shanghai:20260907T103000\r\n" in content
    assert "LOCATION:星轨教学楼 101\r\n" in content
    assert "TRIGGER:-PT30M\r\n" in content
