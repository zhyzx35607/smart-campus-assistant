import re
from datetime import date

import pytest

from smart_campus_assistant.notice_digest import Notice, format_notices
from smart_campus_assistant.notice_digest.application_guide import (
    extract_application_guide,
    extract_application_guides,
    format_application_guides,
)
from smart_campus_assistant.notice_digest.deadlines import (
    extract_deadline_tasks,
    format_deadline_tasks,
)


TARGET_DATE = date(2026, 12, 23)


@pytest.fixture
def complete_notice():
    return Notice(
        "scholarship-application",
        "奖学金申请办理通知",
        "【说明】申请表请使用本学期版本😊。\r\n"
        "　申请材料：\r\n"
        "  1. 申请表\r\n"
        "  2. 在读证明\r\n"
        "办理步骤：\r\n"
        "  1. 登录申请平台填写信息\r\n"
        "  2. 上传材料并确认提交\r\n"
        "  3. 保存提交回执\r\n"
        "办理入口：https://apply.example.invalid/scholarship?round=1。\r\n"
        "办理地点：学生事务中心201室。\r\n"
        "参考链接：https://example.invalid/reference。\r\n"
        "申请截止时间为2026年12月28日17:30。\r\n"
        "注意事项：\r\n"
        "  1. 逾期事项请咨询受理办公室。",
        TARGET_DATE,
        source="学生事务办公室",
        url="https://example.invalid/notices/scholarship",
    )


def _assert_original_evidence(notice, item):
    assert isinstance(item.start, int)
    assert isinstance(item.end, int)
    assert 0 <= item.start < item.end <= len(notice.content)
    assert item.excerpt == notice.content[item.start : item.end]
    assert item.excerpt.strip()


def test_explicit_materials_and_steps_preserve_their_original_order(complete_notice):
    guide = extract_application_guide(complete_notice)

    assert guide.notice is complete_notice
    assert [item.text for item in guide.materials] == ["申请表", "在读证明"]
    assert [item.text for item in guide.steps] == [
        "登录申请平台填写信息",
        "上传材料并确认提交",
        "保存提交回执",
    ]
    assert guide.statuses == {
        "materials": "已明确说明",
        "steps": "已明确说明",
        "entry": "已明确说明",
    }
    assert [item.start for item in guide.materials] == sorted(
        item.start for item in guide.materials
    )
    assert [item.start for item in guide.steps] == sorted(
        item.start for item in guide.steps
    )
    assert all("逾期事项" not in item.text for item in (*guide.materials, *guide.steps))


def test_source_offsets_use_original_unicode_characters_and_line_endings(complete_notice):
    guide = extract_application_guide(complete_notice)

    for item in (*guide.materials, *guide.steps, *guide.entry_points):
        _assert_original_evidence(complete_notice, item)
    assert guide.materials[0].start > complete_notice.content.index("申请材料")
    assert guide.materials[0].start > complete_notice.content.index("申请表")
    assert all(item.text in item.excerpt for item in (*guide.materials, *guide.steps))


@pytest.mark.parametrize(
    ("materials_heading", "steps_heading", "first_marker", "second_marker"),
    [
        ("申请材料", "办理步骤", "1. ", "2. "),
        ("所需材料", "办理流程", "（一）", "（二）"),
    ],
)
def test_heading_scoped_numbered_lists_support_common_notice_formats(
    materials_heading, steps_heading, first_marker, second_marker
):
    notice = Notice(
        "list-formats",
        "场地申请",
        f"{materials_heading}：\n"
        f"{first_marker}场地申请表\n"
        f"{second_marker}活动方案\n"
        f"{steps_heading}：\n"
        f"{first_marker}提交场地申请\n"
        f"{second_marker}查阅审核结果\n",
        TARGET_DATE,
    )

    guide = extract_application_guide(notice)

    assert [item.text for item in guide.materials] == ["场地申请表", "活动方案"]
    assert [item.text for item in guide.steps] == ["提交场地申请", "查阅审核结果"]
    for item in (*guide.materials, *guide.steps):
        _assert_original_evidence(notice, item)


def test_inline_numbered_sections_keep_distinct_original_spans():
    notice = Notice(
        "inline-list",
        "课程实践申请",
        "申请材料：1、实践申请表；2、在读证明。\n"
        "办理步骤：1、填写表单；2、提交审核。",
        TARGET_DATE,
    )

    guide = extract_application_guide(notice)

    assert [item.text for item in guide.materials] == ["实践申请表", "在读证明"]
    assert [item.text for item in guide.steps] == ["填写表单", "提交审核"]
    for items in (guide.materials, guide.steps):
        for item in items:
            _assert_original_evidence(notice, item)
            assert item.text in item.excerpt
        assert items[0].end <= items[1].start


def test_inline_numbered_sections_continue_on_following_lines():
    notice = Notice(
        "mixed-list",
        "课程实践申请",
        "申请材料：1. 实践申请表\n"
        "2. 在读证明\n"
        "办理步骤：1. 填写表单\n"
        "2. 提交审核。",
        TARGET_DATE,
    )

    guide = extract_application_guide(notice)

    assert [item.text for item in guide.materials] == ["实践申请表", "在读证明"]
    assert [item.text for item in guide.steps] == ["填写表单", "提交审核"]
    for items in (guide.materials, guide.steps):
        for item in items:
            _assert_original_evidence(notice, item)
        assert items[0].end < items[1].start


def test_numbered_qualification_section_ends_the_materials_list():
    notice = Notice(
        "section-boundary",
        "助学金申请",
        "一、申请材料\n"
        "（1）申请表\n"
        "二、资格条件：\n"
        "（1）全日制在校生",
        TARGET_DATE,
    )

    guide = extract_application_guide(notice)

    assert [item.text for item in guide.materials] == ["申请表"]
    _assert_original_evidence(notice, guide.materials[0])


def test_numbered_audience_section_ends_the_materials_list():
    notice = Notice(
        "audience-boundary",
        "助学金申请",
        "申请材料：\n"
        "1. 申请表\n"
        "二、面向对象\n"
        "1. 仅限本科生",
        TARGET_DATE,
    )

    guide = extract_application_guide(notice)

    assert [item.text for item in guide.materials] == ["申请表"]
    assert guide.steps == ()
    assert guide.entry_points == ()
    _assert_original_evidence(notice, guide.materials[0])


def test_numbered_step_named_submit_materials_stays_in_the_steps_list():
    notice = Notice(
        "step-named-submit-materials",
        "奖学金申请",
        "办理步骤：\n1. 提交材料\n2. 等待审核\n3. 领取结果",
        TARGET_DATE,
    )

    guide = extract_application_guide(notice)

    assert [item.text for item in guide.steps] == ["提交材料", "等待审核", "领取结果"]
    assert guide.materials == ()


def test_links_and_locations_keep_original_values_and_separate_source_url(complete_notice):
    guide = extract_application_guide(complete_notice)

    assert [(entry.kind, entry.value) for entry in guide.links] == [
        ("link", "https://apply.example.invalid/scholarship?round=1")
    ]
    assert [(entry.kind, entry.value) for entry in guide.locations] == [
        ("location", "学生事务中心201室")
    ]
    assert list(guide.entry_points) == [*guide.links, *guide.locations]
    assert all(entry.value != complete_notice.url for entry in guide.entry_points)
    for entry in guide.entry_points:
        assert entry.value in entry.excerpt
        _assert_original_evidence(complete_notice, entry)


@pytest.mark.parametrize(
    ("content", "link_values", "location_values"),
    [
        (
            "申请入口：https://apply.example.invalid/forms。",
            ["https://apply.example.invalid/forms"],
            [],
        ),
        (
            "报名链接：https://apply.example.invalid/register。",
            ["https://apply.example.invalid/register"],
            [],
        ),
        ("提交地点：教务服务大厅A区。", [], ["教务服务大厅A区"]),
        (
            "办理地点：学生事务中心201室。注意：请携带学生证。",
            [],
            ["学生事务中心201室"],
        ),
    ],
)
def test_each_kind_of_explicit_entry_is_sufficient(content, link_values, location_values):
    notice = Notice("one-entry", "申请受理安排", content, TARGET_DATE)

    guide = extract_application_guide(notice)

    assert [entry.value for entry in guide.links] == link_values
    assert [entry.value for entry in guide.locations] == location_values
    assert guide.entry_status == "已明确说明"
    assert guide.materials_status == "未明确说明"
    assert guide.steps_status == "未明确说明"


@pytest.mark.parametrize(
    "content",
    [
        "历史报名链接：https://example.invalid/old。",
        "无需登录 https://example.invalid/unused 办理。",
        "办理地点：尚未确定。",
    ],
)
def test_non_current_or_non_explicit_entry_text_is_not_an_entry_point(content):
    notice = Notice("invalid-entry", "申请受理安排", content, TARGET_DATE)

    guide = extract_application_guide(notice)

    assert guide.links == ()
    assert guide.locations == ()
    assert guide.entry_points == ()
    assert guide.entry_status == "未明确说明"


@pytest.mark.parametrize("missing", ["materials", "steps", "entry"])
def test_missing_sections_are_reported_independently(missing):
    sections = {
        "materials": "申请材料：\n1. 场地申请表\n",
        "steps": "办理步骤：\n1. 提交申请并等待审核\n",
        "entry": "办理地点：教务服务大厅A区。\n",
    }
    notice = Notice(
        f"missing-{missing}",
        "场地申请受理安排",
        "".join(content for name, content in sections.items() if name != missing),
        TARGET_DATE,
    )

    guide = extract_application_guide(notice)

    assert bool(guide.materials) is (missing != "materials")
    assert bool(guide.steps) is (missing != "steps")
    assert bool(guide.entry_points) is (missing != "entry")
    assert guide.statuses == {
        name: "未明确说明" if name == missing else "已明确说明"
        for name in sections
    }
    rendered = format_application_guides([guide], TARGET_DATE, source="notices.json")
    assert "未明确说明" in rendered
    assert notice.title in rendered


@pytest.mark.parametrize(
    "content",
    [
        "校园开放日于2026年12月25日举行，请关注后续通知。",
        "开放安排：\n1. 图书馆照常开放\n2. 体育馆开放时间另行通知\n",
        "请准备申请材料，并按照后续公布的步骤办理，入口另行通知。",
        "申请材料：\n详细材料将另行通知。\n办理步骤：\n请留意后续公告。",
        "申请材料：\n1. 材料清单另行通知。\n办理步骤：\n1. 以后续公告为准。",
        "报名链接：另行通知。\n办理地点：以后续公告为准。",
        "办理地点：无（全程线上）。\n办理地点：见附件。",
        "申请材料：\n- 申请表\n办理步骤：\n- 填写申请表\n",
        "活动地点：图书馆一楼。\n参考链接：https://example.invalid/library。",
        "申请要求参考：https://example.invalid/reference。\n"
        "申请结果公示：https://example.invalid/results。",
        "本年度申请工作已经结束。活动回顾：https://example.invalid/report。\n"
        "学生可申请校内岗位。新闻报道：https://example.invalid/news。",
        "",
    ],
)
def test_ordinary_notices_do_not_invent_materials_steps_or_entry_points(content):
    notice = Notice(
        "ordinary",
        "校园公告",
        content,
        TARGET_DATE,
        source="校务办公室",
        url="https://example.invalid/notices/ordinary",
    )

    guides = extract_application_guides([notice])

    assert len(guides) == 1
    guide = guides[0]
    assert guide.notice is notice
    assert guide.materials == ()
    assert guide.steps == ()
    assert guide.entry_points == ()
    assert guide.statuses == {
        "materials": "未明确说明",
        "steps": "未明确说明",
        "entry": "未明确说明",
    }
    rendered = format_application_guides(guides, TARGET_DATE, source="notices.json")
    assert notice.title in rendered
    assert "未明确说明" in rendered
    assert "None" not in rendered


def test_guide_reuses_all_existing_deadline_tasks_without_changing_them():
    notice = Notice(
        "multiple-deadlines",
        "工作坊报名和缴费",
        "报名截止时间为2026年12月25日17:00；"
        "缴费截止日期为2026年12月26日。\n"
        "申请材料：\n1. 申请表\n"
        "办理步骤：\n1. 提交申请表\n",
        TARGET_DATE,
    )
    tasks = extract_deadline_tasks([notice])
    original_tasks_output = format_deadline_tasks(tasks, TARGET_DATE, source="notices.json")
    original_digest_output = format_notices([notice], TARGET_DATE)

    guide = extract_application_guide(notice, deadline_tasks=tasks)
    rendered = format_application_guides([guide], TARGET_DATE, source="notices.json")

    assert [task.deadline for task in tasks] == ["2026-12-25 17:00", "2026-12-26"]
    assert len(guide.deadline_tasks) == len(tasks)
    assert all(actual is expected for actual, expected in zip(guide.deadline_tasks, tasks))
    assert "2026-12-25 17:00" in rendered
    assert "2026-12-26" in rendered
    assert format_deadline_tasks(tasks, TARGET_DATE, source="notices.json") == original_tasks_output
    assert format_notices([notice], TARGET_DATE) == original_digest_output


def test_plural_extraction_associates_supplied_tasks_and_preserves_notice_order():
    first = Notice("first", "课程申请", "申请截止2026-12-25。", TARGET_DATE)
    second = Notice("second", "住宿申请", "申请截止2026-12-26。", TARGET_DATE)
    unrelated = Notice("unrelated", "图书归还", "请于2026-12-27前归还图书。", TARGET_DATE)
    tasks = extract_deadline_tasks([second, unrelated, first])

    guides = extract_application_guides([first, second], deadline_tasks=iter(tasks))

    assert [guide.notice for guide in guides] == [first, second]
    assert len(guides[0].deadline_tasks) == 1
    assert len(guides[1].deadline_tasks) == 1
    assert guides[0].deadline_tasks[0] is tasks[2]
    assert guides[1].deadline_tasks[0] is tasks[0]


def test_default_deadline_extraction_retains_existing_missing_date_semantics():
    notice = Notice(
        "relative-deadline",
        "报名提醒",
        "请于明天前提交报名申请，具体日期以补充通知为准。",
        TARGET_DATE,
    )
    existing_tasks = extract_deadline_tasks([notice])

    guide = extract_application_guide(notice)

    assert guide.deadline_tasks == tuple(existing_tasks)
    assert len(guide.deadline_tasks) == 1
    assert guide.deadline_tasks[0].deadline is None


@pytest.mark.parametrize("markdown", [False, True])
def test_formatted_guide_includes_source_and_original_character_locations(complete_notice, markdown):
    guide = extract_application_guide(complete_notice)

    rendered = format_application_guides(
        [guide], TARGET_DATE, source="campus-notices.json", markdown=markdown
    )

    assert complete_notice.title in rendered
    assert complete_notice.id in rendered
    assert complete_notice.source in rendered
    assert complete_notice.url in rendered
    assert "2026-12-28 17:30" in rendered
    assert "字符" in rendered
    for item in (*guide.materials, *guide.steps, *guide.entry_points):
        assert f"{item.start + 1}-{item.end}" in rendered
    for item in (*guide.materials, *guide.steps):
        assert item.text in rendered
    if markdown:
        assert re.search(r"(?m)^(?:#{1,6}\s|- \[[ x]\]\s)", rendered)


def test_formatted_guide_falls_back_to_input_source_and_notice_id():
    notice = Notice("local-source", "本地材料申请", "申请材料：\n1. 申请表\n", TARGET_DATE)

    rendered = format_application_guides(
        [extract_application_guide(notice)], TARGET_DATE, source="local-notices.json"
    )

    assert "local-notices.json" in rendered
    assert notice.id in rendered
    assert "http://" not in rendered
    assert "https://" not in rendered


@pytest.mark.parametrize("markdown", [False, True])
def test_empty_input_has_an_explicit_chinese_message(markdown):
    guides = extract_application_guides([])

    rendered = format_application_guides(
        guides, TARGET_DATE, source="notices.json", markdown=markdown
    )

    assert guides == []
    assert rendered == "2026-12-23 没有符合条件的校园通知。"
