"""运行浏览器课表导入、撞课预览和日历下载冒烟验证。"""

from __future__ import annotations

import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "smart_campus_assistant" / "class_timetable" / "sample_timetable.csv"


def main() -> None:
    sys.path.insert(0, str(ROOT))
    from smart_campus_assistant.class_timetable.timetable import (
        build_ics,
        expand_timetable,
        find_overlaps,
        parse_timetable_csv,
    )

    meetings = parse_timetable_csv(SAMPLE.read_text(encoding="utf-8-sig"))
    events = expand_timetable(meetings, "2026-09-07", "2026-12-18")
    overlaps = find_overlaps(events)
    if len(meetings) != 6 or len(events) != 61:
        raise RuntimeError(f"虚构学期样例预期 6 门课程和 61 个事件，实际为 {len(meetings)} 门、{len(events)} 个。")
    if len(overlaps) != 1 or overlaps[0].first.date != date(2026, 9, 21):
        raise RuntimeError(f"样例应只在 2026-09-21 撞课，实际检测到 {len(overlaps)} 组。")
    if {meeting.week_parity for meeting in meetings} != {None, "odd", "even"}:
        raise RuntimeError("样例必须包含每周、单周和双周课程。")
    calendar = build_ics(events, "Asia/Shanghai")
    reordered_calendar = build_ics(list(reversed(events)), "Asia/Shanghai")
    event_ids = sorted(line for line in calendar.splitlines() if line.startswith("UID:"))
    reordered_ids = sorted(line for line in reordered_calendar.splitlines() if line.startswith("UID:"))
    if len(event_ids) != len(events) or event_ids != reordered_ids:
        raise RuntimeError("ICS 事件编号必须唯一，并且不能随课程导出顺序改变。")
    for expected in ("SUMMARY:程序设计导论", "LOCATION:北楼204", "DESCRIPTION:教师：李老师", "URL:https://courses.nebula.example/cs101"):
        if expected not in calendar:
            raise RuntimeError(f"ICS 缺少课程字段：{expected}")
    print("Python 冒烟检查通过：单双周、学期日期、一次撞课和 ICS 课程详情均符合样例。")
    print("启动 H5 课表页面并验证撞课预览、原课表保留及单门/全部课程下载。")
    subprocess.run(
        ["npm", "run", "test:browser", "--", "e2e/class-timetable.spec.ts"],
        cwd=ROOT / "web-h5",
        check=True,
    )
    print("课表日历冒烟验证通过。")


if __name__ == "__main__":
    main()
