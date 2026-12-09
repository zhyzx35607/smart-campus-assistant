"""按课程安排自习空闲时段与计划。"""

from .planner import (
    FreeSlot,
    ScheduleConflict,
    StudyPlan,
    StudyPlanSaveResult,
    check_conflicts,
    find_free_slots,
    load_plans,
    save_plan,
)

__all__ = [
    "FreeSlot",
    "ScheduleConflict",
    "StudyPlan",
    "StudyPlanSaveResult",
    "check_conflicts",
    "find_free_slots",
    "load_plans",
    "save_plan",
]
