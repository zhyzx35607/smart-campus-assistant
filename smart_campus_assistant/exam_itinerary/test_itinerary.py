from smart_campus_assistant.exam_itinerary import overlap_pairs


def test_overlap_pairs_uses_real_half_open_time_intervals():
    exams = [
        {"id": 1, "date": "2027-01-15", "start": "09:00", "duration_minutes": 60},
        {"id": 2, "date": "2027-01-15", "start": "10:00", "duration_minutes": 45},
        {"id": 3, "date": "2027-01-15", "start": "09:45", "duration_minutes": 30},
        {"id": 4, "date": "2027-01-16", "start": "09:30", "duration_minutes": 30},
    ]

    assert [(left["id"], right["id"]) for left, right in overlap_pairs(exams)] == [(1, 3), (2, 3)]


def test_overlap_pairs_includes_intervals_crossing_midnight():
    exams = [
        {"id": 1, "date": "2027-01-15", "start": "23:30", "duration_minutes": 60},
        {"id": 2, "date": "2027-01-16", "start": "00:15", "duration_minutes": 30},
    ]

    assert len(overlap_pairs(exams)) == 1
