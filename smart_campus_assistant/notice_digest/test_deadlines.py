import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from smart_campus_assistant.notice_digest import (
    Notice,
    filter_notices,
    format_notices,
    load_notices,
    notice_to_dict,
)
from smart_campus_assistant.notice_digest.deadlines import (
    extract_deadline_tasks,
    format_deadline_tasks,
)


TARGET_DATE = date(2026, 12, 23)
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _assert_original_excerpt(task):
    assert isinstance(task.start, int)
    assert isinstance(task.end, int)
    assert 0 <= task.start < task.end <= len(task.notice.content)
    assert task.excerpt == task.notice.content[task.start : task.end]
    assert task.title.strip()


def _write_notices(path, notices):
    path.write_text(
        json.dumps({"notices": notices}, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def _run_cli(*arguments):
    environment = os.environ.copy()
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "smart_campus_assistant.notice_digest",
            *map(str, arguments),
        ],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("申请截止时间为2027年1月3日17时30分。", "2027-01-03 17:30"),
        ("请于2027年1月3日17:30前提交申请。", "2027-01-03 17:30"),
        ("申请截止时间为2027-01-03 17:30。", "2027-01-03 17:30"),
        ("申请截止时间为2027-01-03T17:30。", "2027-01-03 17:30"),
        ("申请截止日期为2027年1月3日。", "2027-01-03"),
        ("申请截止日期为2027-01-03。", "2027-01-03"),
    ],
)
def test_extract_deadline_normalizes_dates_and_optional_time(content, expected):
    notice = Notice("deadline", "材料申请", content, TARGET_DATE)

    tasks = extract_deadline_tasks([notice])

    assert len(tasks) == 1
    assert tasks[0].notice == notice
    assert tasks[0].deadline == expected
    _assert_original_excerpt(tasks[0])


def test_multiple_independent_deadlines_keep_separate_original_evidence():
    notice = Notice(
        "multiple",
        "学期手续安排",
        "请先核对材料。\n"
        "奖学金申请须于2026年12月25日17:30前提交。\n"
        "宿舍申请截止时间为2026-12-26 18:05。\n"
        "学费缴纳截止日期为2026年12月27日。",
        TARGET_DATE,
    )

    tasks = extract_deadline_tasks([notice])

    assert [task.deadline for task in tasks] == [
        "2026-12-25 17:30",
        "2026-12-26 18:05",
        "2026-12-27",
    ]
    assert len({(task.start, task.end) for task in tasks}) == 3
    for task, marker in zip(
        tasks,
        ("2026年12月25日17:30", "2026-12-26 18:05", "2026年12月27日"),
    ):
        assert task.notice == notice
        assert marker in task.excerpt
        _assert_original_excerpt(task)


def test_excerpt_offsets_count_original_characters_without_stripping_body():
    notice = Notice(
        "unicode-evidence",
        "提交申请",
        "【说明】先阅读通知😊。\n　请于2027年1月3日17时30分前提交材料。  \n请勿重复提交。",
        TARGET_DATE,
    )

    tasks = extract_deadline_tasks([notice])

    assert len(tasks) == 1
    task = tasks[0]
    assert task.deadline == "2027-01-03 17:30"
    assert task.start > 0
    assert "2027年1月3日17时30分" in task.excerpt
    _assert_original_excerpt(task)
    assert task.start == notice.content.index(task.excerpt)


def test_notice_without_a_deadline_is_retained_with_a_confirmation_hint():
    notice = Notice("undated", "材料准备提醒", "请提前准备申请材料并留意后续通知。", TARGET_DATE)

    tasks = extract_deadline_tasks([notice])

    assert len(tasks) == 1
    assert tasks[0].notice == notice
    assert tasks[0].deadline is None
    _assert_original_excerpt(tasks[0])
    rendered = format_deadline_tasks(tasks, TARGET_DATE, source="notices.json")
    assert notice.title in rendered
    assert any(
        hint in rendered
        for hint in ("待确认", "待核实", "人工确认", "未注明", "未明确", "无明确", "无截止")
    )


def test_activity_dates_do_not_become_deadlines():
    notice = Notice(
        "activity",
        "校园开放日",
        "活动于2026年12月24日举行，展览时间为2026年12月25日至2026年12月29日。",
        TARGET_DATE,
    )

    tasks = extract_deadline_tasks([notice])

    assert len(tasks) == 1
    assert tasks[0].deadline is None
    _assert_original_excerpt(tasks[0])


def test_activity_date_before_explicit_deadline_is_not_selected():
    notice = Notice(
        "activity-and-registration",
        "讲座报名",
        "活动于2026年12月28日举行，报名截止时间为2026年12月25日18:00。",
        TARGET_DATE,
    )

    tasks = extract_deadline_tasks([notice])

    assert [task.deadline for task in tasks] == ["2026-12-25 18:00"]
    _assert_original_excerpt(tasks[0])


def test_registration_range_uses_only_the_end_date():
    notice = Notice(
        "registration-window",
        "课程报名",
        "报名时间为2026年12月24日至2026年12月29日。",
        TARGET_DATE,
    )

    tasks = extract_deadline_tasks([notice])

    assert [task.deadline for task in tasks] == ["2026-12-29"]
    _assert_original_excerpt(tasks[0])


def test_missing_year_does_not_guess_a_deadline_across_the_new_year():
    notice = Notice(
        "year-ambiguous",
        "新学期申请",
        "请于1月5日17:00前提交材料，具体年份请以补充通知为准。",
        TARGET_DATE,
    )

    tasks = extract_deadline_tasks([notice])

    assert len(tasks) == 1
    assert tasks[0].deadline in (None, "2026-01-05 17:00")
    _assert_original_excerpt(tasks[0])


@pytest.mark.parametrize(
    "content",
    [
        "请于2026年2月30日17:00前提交材料。",
        "报名截止日期为2026-13-25。",
        "申请截止时间为2026-12-25 25:10。",
    ],
)
def test_invalid_deadline_does_not_crash_or_invent_a_valid_date(content):
    notice = Notice("invalid", "待核实的申请时间", content, TARGET_DATE)

    tasks = extract_deadline_tasks([notice])

    assert len(tasks) == 1
    assert tasks[0].deadline is None
    _assert_original_excerpt(tasks[0])
    rendered = format_deadline_tasks(tasks, TARGET_DATE, source="invalid.json")
    assert notice.title in rendered
    assert any(
        hint in rendered
        for hint in ("待确认", "待核实", "人工确认", "无效", "未明确", "无明确", "无截止")
    )


def test_task_filtering_preserves_publication_date_and_or_keywords():
    notices = [
        Notice("title-match", "课程作业", "请于2026-12-26前提交。", TARGET_DATE),
        Notice("body-match", "学生事务", "奖学金申请截止2026-12-27。", TARGET_DATE),
        Notice("unmatched", "图书馆开放", "请于2026-12-28前归还图书。", TARGET_DATE),
        Notice("old-match", "课程作业", "奖学金申请截止2026-12-26。", date(2026, 12, 22)),
        Notice("new-match", "课程作业", "请于2026-12-26前提交。", date(2026, 12, 24)),
    ]

    selected = filter_notices(notices, [" 课程 ", "奖学金", " "], TARGET_DATE)
    tasks = extract_deadline_tasks(selected)

    assert [notice.id for notice in selected] == ["title-match", "body-match"]
    assert [task.notice.id for task in tasks] == ["title-match", "body-match"]
    assert [task.deadline for task in tasks] == ["2026-12-26", "2026-12-27"]


@pytest.mark.parametrize("markdown", [False, True])
def test_empty_filter_result_has_an_explicit_message(markdown):
    notice = Notice("other", "课程作业", "请于2026-12-26前提交。", date(2026, 12, 22))
    selected = filter_notices([notice], ["课程"], TARGET_DATE)

    tasks = extract_deadline_tasks(selected)
    rendered = format_deadline_tasks(tasks, TARGET_DATE, source="empty.json", markdown=markdown)

    assert tasks == []
    assert TARGET_DATE.isoformat() in rendered
    assert "没有" in rendered or "无符合" in rendered
    assert notice.id not in rendered


@pytest.fixture
def cli_notice_source(tmp_path):
    return _write_notices(
        tmp_path / "campus-notices.json",
        [
            {
                "id": "cli-coursework",
                "title": "课程材料申请",
                "content": "申请截止时间为2026年12月25日17:30。",
                "published_at": TARGET_DATE.isoformat(),
                "source": "教务处",
                "url": "https://example.edu.cn/notices/coursework",
            },
            {
                "id": "cli-scholarship",
                "title": "学生事务通知",
                "content": "奖学金申请截止日期为2026-12-26。",
                "published_at": TARGET_DATE.isoformat(),
            },
            {
                "id": "cli-unmatched",
                "title": "图书馆开放",
                "content": "借阅申请截止日期为2026-12-27。",
                "published_at": TARGET_DATE.isoformat(),
            },
            {
                "id": "cli-other-date",
                "title": "其他日期课程通知",
                "content": "申请截止日期为2026-12-28。",
                "published_at": "2026-12-22",
            },
        ],
    )


def test_load_notices_retains_optional_source_and_url(cli_notice_source):
    notices = load_notices(cli_notice_source)

    assert notices[0].source == "教务处"
    assert notices[0].url == "https://example.edu.cn/notices/coursework"
    assert not notices[1].source
    assert not notices[1].url


def test_legacy_notice_schema_and_serialization_stay_unchanged(tmp_path):
    legacy = {
        "id": "legacy",
        "title": "旧通知",
        "content": "请查阅原通知。",
        "published_at": TARGET_DATE.isoformat(),
        "tag": "教务",
    }
    source = _write_notices(tmp_path / "legacy.json", [legacy])

    notices = load_notices(source)

    assert notices == [Notice("legacy", "旧通知", "请查阅原通知。", TARGET_DATE, "教务")]
    assert notices[0].source == ""
    assert notices[0].url == ""
    assert notice_to_dict(notices[0]) == legacy


def test_blank_optional_sources_do_not_invent_a_publisher_or_url(tmp_path):
    source = _write_notices(
        tmp_path / "blank-source.json",
        [
            {
                "id": "blank-source",
                "title": "普通活动通知",
                "content": "校园开放日于2026年12月25日举行。",
                "published_at": TARGET_DATE.isoformat(),
                "source": "  \t",
                "url": "\n  ",
            }
        ],
    )

    notice = load_notices(source)[0]
    tasks = extract_deadline_tasks([notice])
    rendered = format_deadline_tasks(tasks, TARGET_DATE, source=str(source))

    assert notice.source == ""
    assert notice.url == ""
    assert "source" not in notice_to_dict(notice)
    assert "url" not in notice_to_dict(notice)
    assert len(tasks) == 1
    assert tasks[0].deadline is None
    assert source.name in rendered
    assert "None" not in rendered
    assert "http://" not in rendered
    assert "https://" not in rendered


@pytest.mark.parametrize("field", ["source", "url"])
@pytest.mark.parametrize("value", [None, 42, False, [], {}])
def test_optional_source_fields_reject_non_strings(tmp_path, field, value):
    item = {
        "id": "invalid-source",
        "title": "来源格式错误",
        "content": "请查阅通知。",
        "published_at": TARGET_DATE.isoformat(),
        field: value,
    }
    source = _write_notices(tmp_path / "invalid-source.json", [item])

    with pytest.raises(ValueError, match=field):
        load_notices(source)


@pytest.mark.parametrize("output_format", ["terminal", "markdown"])
def test_real_cli_tasks_filter_keywords_and_locate_original_source(cli_notice_source, output_format):
    output = _run_cli(
        "--tasks",
        "--format",
        output_format,
        "--file",
        cli_notice_source,
        "--date",
        TARGET_DATE.isoformat(),
        "--keyword",
        "课程",
        "--keyword",
        "奖学金",
    )

    assert "2026-12-25 17:30" in output
    assert "2026-12-26" in output
    assert "cli-coursework" in output
    assert "cli-scholarship" in output
    assert "cli-unmatched" not in output
    assert "cli-other-date" not in output
    assert "图书馆开放" not in output
    assert "其他日期课程通知" not in output
    assert cli_notice_source.name in output
    assert "教务处" in output
    assert "https://example.edu.cn/notices/coursework" in output
    assert "申请截止时间为2026年12月25日17:30" in output
    if output_format == "markdown":
        assert re.search(r"(?m)^(?:#{1,6}\s|\|.*\|$|- \[[ x]\]\s)", output)


def test_real_cli_tasks_default_to_terminal_format(cli_notice_source):
    arguments = ["--tasks", "--file", cli_notice_source, "--date", TARGET_DATE.isoformat()]

    assert _run_cli(*arguments) == _run_cli(*arguments, "--format", "terminal")


def test_real_cli_without_tasks_preserves_existing_digest(cli_notice_source):
    output = _run_cli(
        "--file",
        cli_notice_source,
        "--date",
        TARGET_DATE.isoformat(),
        "--keyword",
        "课程",
        "--keyword",
        "奖学金",
    )
    selected = filter_notices(load_notices(cli_notice_source), ["课程", "奖学金"], TARGET_DATE)

    assert output == format_notices(selected, TARGET_DATE) + "\n"


def test_real_cli_empty_task_filter_explains_the_result(cli_notice_source):
    output = _run_cli(
        "--tasks",
        "--file",
        cli_notice_source,
        "--date",
        TARGET_DATE.isoformat(),
        "--keyword",
        "不可能命中的关键词",
    )

    assert TARGET_DATE.isoformat() in output
    assert "没有" in output or "无符合" in output
    assert "cli-coursework" not in output
