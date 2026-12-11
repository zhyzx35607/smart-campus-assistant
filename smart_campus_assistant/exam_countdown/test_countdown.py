from datetime import date

from smart_campus_assistant.exam_countdown import days_until, upcoming_exams


def test_days_until_handles_same_day_and_year_boundary():
    today = date(2026, 12, 31)

    assert days_until("2027-01-01", today) == 1
    assert days_until(date(2026, 12, 31), today) == 0
    assert days_until("2026-12-30", today) == -1


def test_upcoming_exams_filters_past_sorts_by_date_and_start_and_limits():
    items = [
        {"id": "later", "date": "2027-01-12", "start": "08:00"},
        {"id": "today-late", "date": "2027-01-10", "start": "10:00"},
        {"id": "past", "date": "2027-01-09", "start": "09:00"},
        {"id": "today-early", "date": "2027-01-10", "start": "09:00"},
        {"id": "tomorrow", "date": "2027-01-11", "start": "08:00"},
    ]

    result = upcoming_exams(items, date(2027, 1, 10), limit=3)

    assert [item["id"] for item in result] == ["today-early", "today-late", "tomorrow"]


def test_upcoming_exams_treats_today_as_upcoming_and_nonpositive_limit_as_empty():
    today_exam = {"id": "today", "date": "2027-04-05", "start": "09:00"}

    assert upcoming_exams([today_exam], date(2027, 4, 5)) == [today_exam]
    assert upcoming_exams([today_exam], date(2027, 4, 5), limit=0) == []
