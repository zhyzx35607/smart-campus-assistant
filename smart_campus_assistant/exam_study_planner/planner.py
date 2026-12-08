"""考试复习计划的日期分配逻辑。"""

from datetime import date, timedelta


def allocate_tasks(tasks, weekly_availability, start_date, exam_date, reserved_minutes=None):
    """按任务顺序填入每日可用时间，拆分跨日章节并返回未安排缺口。"""
    reserved_minutes = reserved_minutes or {}
    slots = []
    current = start_date
    while current < exam_date:
        capacity = weekly_availability[current.weekday()]
        remaining = max(0, capacity - reserved_minutes.get(current.isoformat(), 0))
        if remaining:
            slots.append([current, remaining])
        current += timedelta(days=1)

    segments = []
    for task in tasks:
        remaining = task["estimated_minutes"]
        while remaining and slots:
            day, capacity = slots[0]
            minutes = min(remaining, capacity)
            segments.append({
                "chapter": task["chapter"],
                "estimated_minutes": minutes,
                "scheduled_date": day.isoformat(),
                "sequence": task["sequence"],
            })
            remaining -= minutes
            slots[0][1] -= minutes
            if slots[0][1] == 0:
                slots.pop(0)
        if remaining:
            segments.append({
                "chapter": task["chapter"],
                "estimated_minutes": remaining,
                "scheduled_date": None,
                "sequence": task["sequence"],
            })

    part_counts = {}
    for segment in segments:
        sequence = segment["sequence"]
        part_counts[sequence] = part_counts.get(sequence, 0) + 1
    part_numbers = {}
    for segment in segments:
        sequence = segment["sequence"]
        part_numbers[sequence] = part_numbers.get(sequence, 0) + 1
        segment["part"] = part_numbers[sequence]
        segment["parts"] = part_counts[sequence]
    return segments


def available_minutes(weekly_availability, value):
    """返回某个日期对应的周可用分钟数。"""
    day = date.fromisoformat(value) if isinstance(value, str) else value
    return weekly_availability[day.weekday()]
