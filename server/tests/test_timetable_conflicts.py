from server.timetable_conflicts import find_timetable_conflicts


def test_finds_half_open_overlaps_and_sorts_by_date_and_time():
    calendar = {
        "semester": {"start": "2026-09-07", "end": "2026-09-08"},
        "courses": [
            {
                "title": "甲课",
                "date": "2026-09-07",
                "start": "09:00",
                "end": "10:00",
                "location": "一教 101",
            },
            {
                "title": "乙课",
                "date": "2026-09-07",
                "start": "09:30",
                "end": "10:30",
                "location": "二教 202",
            },
            {
                "title": "丙课",
                "date": "2026-09-07",
                "start": "10:00",
                "end": "11:00",
                "location": "三教 303",
            },
            {
                "title": "丁课",
                "date": "2026-09-08",
                "start": "08:00",
                "end": "09:00",
                "location": "四教 404",
            },
            {
                "title": "戊课",
                "date": "2026-09-08",
                "start": "08:30",
                "end": "09:30",
                "location": "五教 505",
            },
        ],
        "adjustments": [],
    }

    assert find_timetable_conflicts(calendar) == [
        {
            "date": "2026-09-07",
            "weekday": 1,
            "overlap_start": "09:30",
            "overlap_end": "10:00",
            "courses": [
                {"title": "甲课", "start": "09:00", "end": "10:00", "location": "一教 101"},
                {"title": "乙课", "start": "09:30", "end": "10:30", "location": "二教 202"},
            ],
        },
        {
            "date": "2026-09-07",
            "weekday": 1,
            "overlap_start": "10:00",
            "overlap_end": "10:30",
            "courses": [
                {"title": "乙课", "start": "09:30", "end": "10:30", "location": "二教 202"},
                {"title": "丙课", "start": "10:00", "end": "11:00", "location": "三教 303"},
            ],
        },
        {
            "date": "2026-09-08",
            "weekday": 2,
            "overlap_start": "08:30",
            "overlap_end": "09:00",
            "courses": [
                {"title": "丁课", "start": "08:00", "end": "09:00", "location": "四教 404"},
                {"title": "戊课", "start": "08:30", "end": "09:30", "location": "五教 505"},
            ],
        },
    ]


def test_uses_expanded_events_after_cancellations_moves_and_additions():
    calendar = {
        "semester": {"start": "2026-09-07", "end": "2026-09-15"},
        "courses": [
            {
                "id": "weekly-a",
                "weekday": 1,
                "title": "基础课",
                "start": "09:00",
                "end": "10:00",
                "room": "原楼 101",
            },
            {
                "id": "weekly-b",
                "weekday": 1,
                "title": "冲突课",
                "start": "09:30",
                "end": "10:30",
                "room": "原楼 202",
            },
        ],
        "adjustments": [
            {
                "schedule_id": "weekly-b",
                "action": "cancel",
                "original_date": "2026-09-07",
                "date": "2026-09-07",
            },
            {
                "schedule_id": "weekly-b",
                "action": "move",
                "original_date": "2026-09-14",
                "date": "2026-09-15",
                "start": "09:30",
                "end": "10:30",
                "building": "新楼",
                "classroom": "201",
            },
            {
                "action": "add",
                "date": "2026-09-15",
                "title": "补课",
                "start": "09:45",
                "end": "10:15",
                "room": "临时教室",
            },
        ],
    }

    assert find_timetable_conflicts(calendar) == [
        {
            "date": "2026-09-15",
            "weekday": 2,
            "overlap_start": "09:45",
            "overlap_end": "10:15",
            "courses": [
                {"title": "冲突课", "start": "09:30", "end": "10:30", "location": "新楼 201"},
                {"title": "补课", "start": "09:45", "end": "10:15", "location": "临时教室"},
            ],
        }
    ]


def test_missing_calendar_has_no_conflicts():
    assert find_timetable_conflicts(None) == []
