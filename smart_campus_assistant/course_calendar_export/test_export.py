"""个人课表按教学周展开和日历序列化。"""

import pytest

from smart_campus_assistant.class_timetable.timetable import (
    ClassMeeting,
    build_ics,
    expand_timetable,
)
from smart_campus_assistant.course_calendar_export import (
    build_course_calendar_ics,
    expand_course_events,
    expand_course_events_with_skips,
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


def test_event_uid_stays_stable_when_an_earlier_event_is_added():
    original_events = expand_timetable(
        [ClassMeeting("数据素养", 1, "09:00", "10:30")],
        "2026-09-07",
        "2026-09-07",
    )
    original = build_ics(original_events, "Asia/Shanghai")
    with_earlier_class = build_ics(
        expand_timetable(
            [
                ClassMeeting("数据素养", 1, "09:00", "10:30"),
                ClassMeeting("新加课程", 1, "08:00", "08:45"),
            ],
            "2026-09-07",
            "2026-09-07",
        ),
        "Asia/Shanghai",
    )

    def course_uid(content, title):
        event = next(
            block
            for block in content.split("BEGIN:VEVENT\r\n")[1:]
            if f"SUMMARY:{title}\r\n" in block
        )
        return next(line[4:] for line in event.split("\r\n") if line.startswith("UID:"))

    assert course_uid(original, "数据素养") == course_uid(with_earlier_class, "数据素养")


def test_adjustments_need_an_original_date():
    with pytest.raises(ValueError, match="原上课日期"):
        expand_course_events(
            _courses(),
            "2026-09-07",
            "2026-10-16",
            [{"schedule_id": "weekly", "action": "cancel"}],
        )


def test_identical_moved_event_is_deduplicated_but_other_time_is_kept():
    events = expand_course_events(
        [_courses()[0]],
        "2026-09-07",
        "2026-10-19",
        [
            {"schedule_id": "weekly", "action": "move", "original_date": "2026-10-05", "date": "2026-10-12"},
            {
                "schedule_id": "weekly",
                "action": "move",
                "original_date": "2026-10-19",
                "date": "2026-10-12",
                "start": "11:00",
                "end": "12:00",
            },
        ],
    )
    same_day = [event for event in events if event.date.isoformat() == "2026-10-12"]

    assert [(event.start, event.end) for event in same_day] == [
        ("09:00", "10:30"),
        ("11:00", "12:00"),
    ]


def test_incomplete_makeup_is_skipped_with_its_saved_reason():
    events, skipped = expand_course_events_with_skips(
        [],
        "2026-09-07",
        "2026-09-25",
        [{
            "action": "add",
            "date": "2026-09-15",
            "title": "临时补课",
            "reason": "时间待确认",
        }],
    )

    assert events == []
    assert skipped == [{
        "course": "临时补课",
        "reason": "调课记录不完整，已跳过：补课记录需要填写开始和结束时间。（记录说明：时间待确认）",
    }]


def test_missing_semester_dates_skip_courses_and_makeups_without_guessing_dates():
    events, skipped = expand_course_events_with_skips(
        [{"title": "每周课", "weekday": 1, "start": "09:00", "end": "10:00"}],
        None,
        "2026-09-25",
        [{"action": "add", "date": "2026-09-15", "title": "临时补课", "start": "13:00", "end": "14:00"}],
    )

    assert events == []
    assert skipped == [
        {"course": "每周课", "reason": "缺少学期开始或结束日期，无法确定课程日期。"},
        {"course": "临时补课", "reason": "缺少学期开始或结束日期，无法确定补课日期。"},
    ]


def test_move_without_time_overrides_inherits_course_times():
    events, skipped = expand_course_events_with_skips(
        [_courses()[0]],
        "2026-09-07",
        "2026-09-14",
        [{
            "schedule_id": "weekly",
            "action": "move",
            "original_date": "2026-09-07",
            "date": "2026-09-08",
            "reason": "原教室临时关闭",
        }],
    )

    assert skipped == []
    moved = next(event for event in events if event.date.isoformat() == "2026-09-08")
    assert (moved.start, moved.end) == ("09:00", "10:30")
