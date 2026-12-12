"""Tests for weighted grade calculations and their local JSON store."""

import json

import pytest

from smart_campus_assistant.grade_planner import (
    GradeComponent,
    calculate_grade_plan,
    list_grade_plans,
    load_grade_plan,
    save_grade_plan,
)


def sample_components() -> tuple[GradeComponent, ...]:
    return (
        GradeComponent("coursework", "平时分", 40, 80),
        GradeComponent("final", "期末考试", 60, None),
    )


def test_calculates_contributions_and_needed_average_and_distinguishes_zero():
    result = calculate_grade_plan(sample_components(), 86)

    assert result.current_weighted_score == 32
    assert result.known_weight == 40
    assert result.remaining_weight == 60
    assert result.needed_average == 90
    assert result.status == "achievable"
    assert result.status_text == "仍可达到"
    assert result.items[0].contribution == 32
    assert result.items[0].is_pending is False
    assert result.items[1].contribution is None
    assert result.items[1].is_pending is True

    recorded_zero = (
        GradeComponent("coursework", "平时分", 40, 0),
        sample_components()[1],
    )
    zero_result = calculate_grade_plan(recorded_zero, 86)
    assert zero_result.items[0].score == 0
    assert zero_result.items[0].is_pending is False
    assert zero_result.items[0].contribution == 0
    assert zero_result.needed_average == pytest.approx(86 / 0.6)


def test_classifies_achieved_achievable_and_unreachable_targets():
    components = sample_components()

    assert calculate_grade_plan(components, 32).status == "achieved"
    assert calculate_grade_plan(components, 92).status == "achievable"
    assert calculate_grade_plan(components, 92).needed_average == 100
    assert calculate_grade_plan(components, 92.01).status == "unreachable"

    all_scored = (
        GradeComponent("coursework", "平时分", 40, 80),
        GradeComponent("final", "期末考试", 60, 90),
    )
    completed_result = calculate_grade_plan(all_scored, 86)
    assert completed_result.status == "achieved"
    assert completed_result.remaining_weight == 0
    assert completed_result.needed_average is None

    below_target = calculate_grade_plan(
        (GradeComponent("coursework", "平时分", 40, 80), GradeComponent("final", "期末考试", 60, 0)),
        86,
    )
    assert below_target.status == "unreachable"
    assert below_target.needed_average is None


@pytest.mark.parametrize(
    ("components", "target", "message"),
    [
        ((GradeComponent("a", "作业", 40, 80),), 80, "权重合计"),
        ((GradeComponent("a", "作业", 101, 80), GradeComponent("b", "考试", 0, 0)), 80, "权重"),
        ((GradeComponent("a", "作业", 40, 101), GradeComponent("b", "考试", 60, None)), 80, "成绩"),
        ((GradeComponent("a", "作业", 40, 80), GradeComponent("a", "考试", 60, None)), 80, "重复"),
        ((GradeComponent("a", "作业", 40, 80), GradeComponent("b", "考试", 60, None)), float("nan"), "有效数字"),
    ],
)
def test_rejects_invalid_grade_inputs(components, target, message):
    with pytest.raises(ValueError, match=message):
        calculate_grade_plan(components, target)


def test_saves_and_restores_plans_per_student_and_course(tmp_path):
    store_path = tmp_path / "nested" / "grades.json"
    components = sample_components()

    saved = save_grade_plan(" student-1 ", "课程一", components, 86, path=store_path)
    save_grade_plan("student-1", "课程一", components, 90, path=store_path)
    save_grade_plan("student-2", "课程一", components, 80, path=store_path)
    save_grade_plan(
        "student-1",
        "课程二",
        (GradeComponent("lab", "实验", 100, None),),
        75,
        path=store_path,
    )

    assert saved.course_id == "课程一"
    assert load_grade_plan("student-1", "课程一", path=store_path) == type(saved)(
        course_id="课程一", components=components, target_score=90
    )
    assert load_grade_plan("student-2", "课程一", path=store_path).target_score == 80
    assert load_grade_plan("student-1", "课程三", path=store_path) is None
    assert [plan.course_id for plan in list_grade_plans("student-1", path=store_path)] == ["课程一", "课程二"]
    assert list_grade_plans("student-1", path=store_path)[0].result.needed_average == pytest.approx(96.6667)
    assert list_grade_plans("student-1", path=store_path)[1].result is not None


def test_partial_weight_plan_can_be_saved_and_listed_without_a_calculation(tmp_path):
    store_path = tmp_path / "grades.json"
    save_grade_plan(
        "student-1",
        "课程一",
        (GradeComponent("coursework", "平时分", 40, None),),
        86,
        path=store_path,
    )

    listed = list_grade_plans("student-1", path=store_path)
    assert len(listed) == 1
    assert listed[0].result is None
    assert load_grade_plan("student-1", "课程一", path=store_path).components[0].score is None


def test_store_is_valid_json_and_can_be_reloaded_in_a_new_call(tmp_path):
    store_path = tmp_path / "grades.json"
    save_grade_plan("student-1", "课程一", sample_components(), 86, path=store_path)

    store = json.loads(store_path.read_text(encoding="utf-8"))
    assert store["version"] == 1
    assert len(store["plans"]) == 1
    assert load_grade_plan("student-1", "课程一", path=store_path) is not None
