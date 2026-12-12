"""Pure weighted-grade calculations and per-student local plan storage."""

from __future__ import annotations

import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

GradeStatus = Literal["achieved", "achievable", "unreachable"]
_WEIGHT_TOLERANCE = 1e-7
_STORE_VERSION = 1


@dataclass(frozen=True)
class GradeComponent:
    """One percentage-weighted part of a course grade.

    A ``None`` score means that the result has not been published. A score of
    ``0`` is a recorded zero and contributes zero points to the course grade.
    """

    id: str
    name: str
    weight: float
    score: float | None = None


@dataclass(frozen=True)
class GradeComponentResult:
    id: str
    name: str
    weight: float
    score: float | None
    is_pending: bool
    contribution: float | None
    maximum_contribution: float


@dataclass(frozen=True)
class GradePlanResult:
    target_score: float
    current_weighted_score: float
    known_weight: float
    remaining_weight: float
    needed_average: float | None
    status: GradeStatus
    status_text: str
    items: tuple[GradeComponentResult, ...]


@dataclass(frozen=True)
class SavedGradePlan:
    course_id: str
    components: tuple[GradeComponent, ...]
    target_score: float


@dataclass(frozen=True)
class ListedGradePlan(SavedGradePlan):
    result: GradePlanResult | None


def calculate_grade_plan(
    components: list[GradeComponent] | tuple[GradeComponent, ...],
    target_score: float,
) -> GradePlanResult:
    """Calculate known weighted points and the average needed on pending work.

    Every component weight is a percentage and all weights must total 100.
    The function does not modify its inputs, so callers can recalculate a plan
    after any edit without carrying state forward from a previous result.
    """
    target = _valid_score(target_score, "目标总评")
    normalized = _normalize_components(components)
    total_weight = sum(component.weight for component in normalized)
    if abs(total_weight - 100) > _WEIGHT_TOLERANCE:
        raise ValueError(f"成绩权重合计为 {_format_number(total_weight)}%，请调整至 100%。")

    current_weighted_score = 0.0
    known_weight = 0.0
    remaining_weight = 0.0
    results: list[GradeComponentResult] = []
    for component in normalized:
        is_pending = component.score is None
        contribution = None
        if is_pending:
            remaining_weight += component.weight
        else:
            contribution = component.score * component.weight / 100
            known_weight += component.weight
            current_weighted_score += contribution
        results.append(
            GradeComponentResult(
                id=component.id,
                name=component.name,
                weight=component.weight,
                score=component.score,
                is_pending=is_pending,
                contribution=None if contribution is None else _round_number(contribution),
                maximum_contribution=_round_number(component.weight),
            )
        )

    shortfall = max(0.0, target - current_weighted_score)
    if current_weighted_score >= target - _WEIGHT_TOLERANCE:
        status: GradeStatus = "achieved"
    elif target > current_weighted_score + remaining_weight + _WEIGHT_TOLERANCE:
        status = "unreachable"
    else:
        status = "achievable"

    status_text = {
        "achieved": "已达到",
        "achievable": "仍可达到",
        "unreachable": "无法达到",
    }[status]
    needed_average = None if remaining_weight == 0 else shortfall * 100 / remaining_weight

    return GradePlanResult(
        target_score=_round_number(target),
        current_weighted_score=_round_number(current_weighted_score),
        known_weight=_round_number(known_weight),
        remaining_weight=_round_number(remaining_weight),
        needed_average=None if needed_average is None else _round_number(needed_average),
        status=status,
        status_text=status_text,
        items=tuple(results),
    )


def default_grade_store_path() -> Path:
    """Return the default JSON file used for local course grade plans."""
    configured = os.environ.get("GRADE_PLANNER_FILE")
    if configured:
        return Path(configured).expanduser()
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return data_home / "smart-campus-assistant" / "grade-plans.json"


def save_grade_plan(
    student_id: str,
    course_id: str,
    components: list[GradeComponent] | tuple[GradeComponent, ...],
    target_score: float,
    *,
    path: str | Path | None = None,
) -> SavedGradePlan:
    """Save or replace one student's course plan in a local JSON file.

    Partial weight totals can be saved while a user edits a plan. They become
    calculable once the weights total 100 percent.
    """
    student_key = _valid_identifier(student_id, "学生")
    course_key = _valid_identifier(course_id, "课程")
    plan = SavedGradePlan(
        course_id=course_key,
        components=tuple(_normalize_components(components)),
        target_score=_valid_score(target_score, "目标总评"),
    )
    store = Path(path) if path is not None else default_grade_store_path()
    plans = _read_plans(store)
    plans[(student_key, course_key)] = plan
    _write_plans(store, plans)
    return plan


def load_grade_plan(
    student_id: str,
    course_id: str,
    *,
    path: str | Path | None = None,
) -> SavedGradePlan | None:
    """Restore one student's course plan, if one has been saved."""
    student_key = student_id.strip() if isinstance(student_id, str) else ""
    course_key = course_id.strip() if isinstance(course_id, str) else ""
    if not student_key or not course_key:
        return None
    store = Path(path) if path is not None else default_grade_store_path()
    return _read_plans(store).get((student_key, course_key))


def list_grade_plans(
    student_id: str,
    *,
    path: str | Path | None = None,
) -> tuple[ListedGradePlan, ...]:
    """List saved plans for a student, including results for complete weights."""
    student_key = student_id.strip() if isinstance(student_id, str) else ""
    if not student_key:
        return ()
    store = Path(path) if path is not None else default_grade_store_path()
    plans = _read_plans(store)
    listed: list[ListedGradePlan] = []
    for (saved_student, course_id), plan in sorted(
        plans.items(), key=lambda item: (item[0][1].casefold(), item[0][1])
    ):
        if saved_student != student_key:
            continue
        try:
            result = calculate_grade_plan(plan.components, plan.target_score)
        except ValueError:
            result = None
        listed.append(ListedGradePlan(**plan.__dict__, result=result))
    return tuple(listed)


def _normalize_components(
    components: list[GradeComponent] | tuple[GradeComponent, ...],
) -> list[GradeComponent]:
    if not isinstance(components, (list, tuple)):
        raise TypeError("成绩组成必须是项目列表。")
    if not components:
        raise ValueError("请至少添加一项成绩组成。")
    normalized: list[GradeComponent] = []
    seen_ids: set[str] = set()
    for index, component in enumerate(components, start=1):
        if not isinstance(component, GradeComponent):
            raise TypeError(f"第 {index} 项成绩组成无效。")
        component_id = _valid_identifier(component.id, f"第 {index} 项标识")
        name = _valid_identifier(component.name, f"第 {index} 项名称")
        if component_id in seen_ids:
            raise ValueError(f"第 {index} 项标识重复。")
        weight = _valid_number(component.weight, f"{name} 的权重")
        if not 0 <= weight <= 100:
            raise ValueError(f"{name} 的权重必须在 0 到 100 之间。")
        score = None if component.score is None else _valid_score(component.score, f"{name} 的成绩")
        seen_ids.add(component_id)
        normalized.append(GradeComponent(component_id, name, weight, score))
    return normalized


def _valid_identifier(value: str, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label}不能为空。")
    return value.strip()


def _valid_score(value: float, label: str) -> float:
    score = _valid_number(value, label)
    if not 0 <= score <= 100:
        raise ValueError(f"{label}必须在 0 到 100 之间。")
    return score


def _valid_number(value: float, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{label}必须是有效数字。")
    try:
        number = float(value)
    except (OverflowError, ValueError) as error:
        raise ValueError(f"{label}必须是有效数字。") from error
    if not math.isfinite(number):
        raise ValueError(f"{label}必须是有效数字。")
    return number


def _round_number(value: float) -> float:
    return math.floor(value * 10_000 + 0.5 + 1e-9) / 10_000


def _format_number(value: float) -> str:
    return str(_round_number(value))


def _read_plans(path: Path) -> dict[tuple[str, str], SavedGradePlan]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"无法读取成绩方案文件：{path}") from error
    if not isinstance(data, dict) or data.get("version") != _STORE_VERSION or not isinstance(data.get("plans"), list):
        raise ValueError(f"成绩方案文件格式不受支持：{path}")

    plans: dict[tuple[str, str], SavedGradePlan] = {}
    for record in data["plans"]:
        if not isinstance(record, dict):
            continue
        student_id = record.get("student_id")
        course_id = record.get("course_id")
        raw_components = record.get("components")
        target_score = record.get("target_score")
        if not isinstance(student_id, str) or not isinstance(course_id, str):
            continue
        try:
            student_key = _valid_identifier(student_id, "学生")
            course_key = _valid_identifier(course_id, "课程")
            components = _decode_components(raw_components)
            plan = SavedGradePlan(
                course_id=course_key,
                components=tuple(_normalize_components(components)),
                target_score=_valid_score(target_score, "目标总评"),
            )
        except (TypeError, ValueError):
            continue
        plans[(student_key, course_key)] = plan
    return plans


def _decode_components(value: object) -> list[GradeComponent]:
    if not isinstance(value, list):
        raise TypeError("成绩项目格式无效。")
    components: list[GradeComponent] = []
    for item in value:
        if not isinstance(item, dict):
            raise TypeError("成绩项目格式无效。")
        components.append(
            GradeComponent(
                id=item.get("id"),  # type: ignore[arg-type]
                name=item.get("name"),  # type: ignore[arg-type]
                weight=item.get("weight"),  # type: ignore[arg-type]
                score=item.get("score"),  # type: ignore[arg-type]
            )
        )
    return components


def _write_plans(path: Path, plans: dict[tuple[str, str], SavedGradePlan]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    records = [
        {
            "student_id": student_id,
            "course_id": course_id,
            "components": [
                {
                    "id": component.id,
                    "name": component.name,
                    "weight": component.weight,
                    "score": component.score,
                }
                for component in plan.components
            ],
            "target_score": plan.target_score,
        }
        for (student_id, course_id), plan in sorted(plans.items())
    ]
    payload = json.dumps(
        {"version": _STORE_VERSION, "plans": records},
        ensure_ascii=False,
        indent=2,
        allow_nan=False,
    ) + "\n"
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            temporary_file.write(payload)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
