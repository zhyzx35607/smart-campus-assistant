"""按课程安排自习空闲时段与计划。"""

from .planner import (
    FreeSlot,
    ScheduleConflict,
    StudyPlan,
    check_conflicts,
    find_free_slots,
)

__all__ = [
    "FreeSlot",
    "ScheduleConflict",
    "StudyPlan",
    "check_conflicts",
    "find_free_slots",
]
