"""Extract and render explicit application guidance from campus notices.

The extractor is deliberately conservative.  Materials and steps are read only
from numbered lists under their corresponding headings, while entry points are
read from explicit application or processing labels.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from .deadlines import DeadlineTask, _markdown_text, extract_deadline_tasks
from .digest import Notice, notice_to_dict


@dataclass(frozen=True)
class GuideItem:
    text: str
    excerpt: str
    start: int
    end: int


@dataclass(frozen=True)
class EntryPoint:
    kind: str
    value: str
    excerpt: str
    start: int
    end: int


@dataclass(frozen=True)
class ApplicationGuide:
    notice: Notice
    deadline_tasks: tuple[DeadlineTask, ...]
    materials: tuple[GuideItem, ...]
    steps: tuple[GuideItem, ...]
    entry_points: tuple[EntryPoint, ...]

    @property
    def links(self) -> tuple[EntryPoint, ...]:
        return tuple(item for item in self.entry_points if item.kind == "link")

    @property
    def locations(self) -> tuple[EntryPoint, ...]:
        return tuple(item for item in self.entry_points if item.kind == "location")

    @property
    def materials_status(self) -> str:
        return "已明确说明" if self.materials else "未明确说明"

    @property
    def steps_status(self) -> str:
        return "已明确说明" if self.steps else "未明确说明"

    @property
    def entry_status(self) -> str:
        return "已明确说明" if self.entry_points else "未明确说明"

    @property
    def statuses(self) -> dict[str, str]:
        return {
            "materials": self.materials_status,
            "steps": self.steps_status,
            "entry": self.entry_status,
        }


_MATERIAL_HEADINGS = (
    "申请材料",
    "所需材料",
    "申请材料清单",
    "提交材料",
    "申报材料",
    "报送材料",
    "材料清单",
)
_STEP_HEADINGS = (
    "办理步骤",
    "办理流程",
    "办理程序",
    "申请步骤",
    "申请流程",
    "申请程序",
    "申报流程",
    "报名步骤",
    "报名流程",
)
_CATEGORY_NAMES = tuple(
    sorted(_MATERIAL_HEADINGS + _STEP_HEADINGS, key=len, reverse=True)
)
_CATEGORY_PATTERN = "|".join(re.escape(name) for name in _CATEGORY_NAMES)
_HEADING_RE = re.compile(
    rf"^\s*(?:#{{1,6}}\s*)?(?:(?:[一二三四五六七八九十百]+[、.．]\s*)|"
    rf"(?:\d{{1,3}}[.)、．]\s*(?=(?:{_CATEGORY_PATTERN})\s*[：:])))?"
    rf"(?P<name>{_CATEGORY_PATTERN})(?=\s*(?:[：:]|$))"
    rf"(?:\s*[：:])?(?P<rest>.*)$"
)
_INLINE_CATEGORY_RE = re.compile(rf"(?P<name>{_CATEGORY_PATTERN})\s*[：:]")
_GENERIC_HEADING_WORDS = re.compile(
    r"(?:注意事项|资格条件|申请条件|报名条件|受理条件|面向对象|申请对象|报名对象|申请要求|办理要求|工作安排|"
    r"收费标准|咨询方式|联系方式|附件|其他说明|结果公示|公示|报名须知|申请须知)"
)

_MARKER = r"(?:\d{1,3}\s*[.．、)）]|[（(]\s*\d{1,3}\s*[）)]|[一二三四五六七八九十百]+\s*[、.]|[（(]\s*[一二三四五六七八九十百]+\s*[）)])"
_MARKER_RE = re.compile(rf"(?P<marker>{_MARKER})")
_TRAILING_PUNCT = " \t\r\n。，,；;、：:！!？?。．"


def _line_records(content: str) -> list[tuple[int, int, str]]:
    records: list[tuple[int, int, str]] = []
    offset = 0
    for line in content.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        records.append((offset, offset + len(body), body))
        offset += len(line)
    if not records and content:
        records.append((0, len(content), content))
    return records


def _trim_bounds(content: str, start: int, end: int) -> tuple[int, int]:
    while start < end and content[start].isspace():
        start += 1
    while end > start and content[end - 1].isspace():
        end -= 1
    return start, end


def _item_text(raw: str, marker_end: int) -> str:
    value = raw[marker_end:]
    value = value.strip()
    value = value.rstrip(_TRAILING_PUNCT).rstrip()
    return value


def _numbered_items(content: str, start: int, text: str) -> list[GuideItem]:
    if not text.strip():
        return []
    matches = list(_MARKER_RE.finditer(text))
    if not matches or matches[0].start() > len(text) - len(text.lstrip()):
        return []
    accepted = [matches[0]]
    for match in matches[1:]:
        prefix = text[accepted[-1].end() : match.start()]
        if prefix.strip(" \t") and not re.search(r"[；;。.!！?？、,，]\s*$", prefix):
            continue
        accepted.append(match)

    items: list[GuideItem] = []
    for index, marker in enumerate(accepted):
        local_start = marker.start()
        local_end = accepted[index + 1].start() if index + 1 < len(accepted) else len(text)
        abs_start, abs_end = _trim_bounds(content, start + local_start, start + local_end)
        marker_end = start + marker.end()
        item_text = _item_text(content[abs_start:abs_end], marker_end - abs_start)
        if not item_text or _DEFERRED_ITEM.search(item_text):
            continue
        items.append(GuideItem(item_text, content[abs_start:abs_end], abs_start, abs_end))
    return items


_DEFERRED_ITEM = re.compile(
    r"(?:另行通知|详见(?:官网|官方网站|附件|后续)|以后续(?:公告|通知)为准|"
    r"待定|未定|尚未确定|尚未开放|未开放|无(?:（.*）|\(.*\))?$|见附件)",
)


def _generic_heading(line: str) -> bool:
    value = line.strip().lstrip("#").strip()
    numbered = re.match(
        r"^(?:[一二三四五六七八九十百]+[、.．]\s*|[（(][一二三四五六七八九十百]+[）)]\s*)",
        value,
    )
    if numbered:
        value = value[numbered.end() :].strip()
        if value.endswith(("：", ":")):
            return True
    value = value.rstrip("：:").strip()
    return bool(_GENERIC_HEADING_WORDS.fullmatch(value))


def _extract_sections(notice: Notice) -> tuple[tuple[GuideItem, ...], tuple[GuideItem, ...]]:
    content = notice.content
    records = _line_records(content)
    materials: list[GuideItem] = []
    steps: list[GuideItem] = []
    active: list[GuideItem] | None = None
    for line_start, line_end, line in records:
        heading = _HEADING_RE.match(line)
        if heading:
            segments: list[tuple[str, int, int]] = [
                (heading.group("name"), heading.start("rest"), line_end)
            ]
            inline = [
                match
                for match in _INLINE_CATEGORY_RE.finditer(line)
                if match.start() > heading.start("name")
                and line[match.start() - 1] in " \t；;。.!！?？"
            ]
            if inline:
                segments = []
                starts = [(heading.group("name"), heading.start("rest"))]
                starts.extend((match.group("name"), match.end()) for match in inline)
                for segment_index, (name, rest_start) in enumerate(starts):
                    rest_end = (
                        line_start + inline[segment_index].start()
                        if segment_index < len(inline)
                        else line_end
                    )
                    segments.append((name, rest_start, rest_end))
            active = None
            for name, rest_start, rest_end in segments:
                target = materials if name in _MATERIAL_HEADINGS else steps
                rest = content[line_start + rest_start : rest_end]
                active = target if not rest.strip() or _MARKER_RE.match(rest.lstrip()) else None
                target.extend(_numbered_items(content, line_start + rest_start, rest))
            continue
        if active is None:
            continue
        if not line.strip():
            continue
        if _generic_heading(line):
            active = None
            continue
        leading = len(line) - len(line.lstrip())
        numbered = line[leading:]
        if not _MARKER_RE.match(numbered):
            active = None
            continue
        active.extend(_numbered_items(content, line_start + leading, numbered))
    return tuple(materials), tuple(steps)


_ENTRY_LABEL_RE = re.compile(
    r"(?P<label>办理入口|申请入口|报名链接|提交地点|办理地点|受理地点)\s*[：:]"
)
_ENTRY_PREFIX_EXCLUSION = re.compile(
    r"(?:历史|往年|原有|原|旧|无需|无须|不用|不必|不需要)\s*(?:的\s*)?$"
)
_URL_RE = re.compile(r"https?://[^\s,，。；;！!？\)）\]】>]+", re.IGNORECASE)
_DEFERRED = re.compile(
    r"(?:另行通知|详见(?:官网|官方网站|附件|后续)|以后续(?:公告|通知)为准|"
    r"待定|未定|尚未确定|尚未开放|未开放|无(?:（.*）|\(.*\))?$|见附件|暂无)"
)
_INACTIVE = re.compile(r"(?:旧入口|已停用|已关闭|已失效|失效|不可用|停止使用)")
_PUBLICITY = re.compile(
    r"(?:学校)?官网|官方网站|参考|来源|附件|资源|咨询|回顾|新闻|报道|公示|结果|原文|活动"
)
_ENTRY_SENTENCE_END = "。；;！!？"


def _entry_excerpt_bounds(content: str, start: int, end: int) -> tuple[int, int]:
    start, end = _trim_bounds(content, start, end)
    while end > start and content[end - 1] in "。，,；;：:！!？?":
        end -= 1
    return start, end


def _entry_value_end(line: str, start: int, end: int) -> int:
    segment = line[start:end]
    positions = [segment.find(mark) for mark in _ENTRY_SENTENCE_END]
    positions = [position for position in positions if position >= 0]
    if positions:
        end = start + min(positions)
    comma = re.search(r"[，,]\s*(?:请|需|须|务必|携带|提交|前往|到)", line[start:end])
    if comma:
        end = min(end, start + comma.start())
    return end


def _url_sentence_bounds(content: str, start: int, end: int) -> tuple[int, int]:
    left = start
    while left > 0 and content[left - 1] not in "\n\r。；;！!？?":
        left -= 1
    right = end
    while right < len(content) and content[right] not in "\n\r。；;！!？?":
        right += 1
    return left, right


def _is_application_url_context(sentence: str, value: str) -> bool:
    context = sentence.replace(value, "<URL>", 1)
    if _PUBLICITY.search(context):
        return False
    patterns = (
        r"(?:申请|报名|申报|办理|提交|注册|填报)\s*(?:请|须|需|应)?\s*"
        r"(?:访问|登录|进入|打开|点击|前往)\s*<URL>",
        r"(?<![无不])(?:^|[，,:：]\s*|请|须|需|应)(?:访问|登录|进入|打开|点击|前往|通过)"
        r"[^，,。；;！？!?]{0,20}<URL>[^。；;！？!?]{0,24}"
        r"(?:申请|报名|申报|办理|提交|注册|填报)",
        r"(?<![无不])(?:请|须|需|应)在\s*<URL>[^。；;！？!?]{0,24}(?:申请|报名|申报|提交|注册|填报)",
    )
    return any(re.search(pattern, context) for pattern in patterns)


def _extract_entries(notice: Notice) -> tuple[EntryPoint, ...]:
    content = notice.content
    entries: list[EntryPoint] = []
    records = _line_records(content)
    for line_start, line_end, line in records:
        labels = list(_ENTRY_LABEL_RE.finditer(line))
        for label_index, label in enumerate(labels):
            if _ENTRY_PREFIX_EXCLUSION.search(line[:label.start()]):
                continue
            value_start = label.end()
            value_end = labels[label_index + 1].start() if label_index + 1 < len(labels) else len(line)
            value_end = _entry_value_end(line, value_start, value_end)
            raw = line[value_start:value_end].strip()
            if not raw:
                continue
            kind = "link" if label.group("label") in {"办理入口", "申请入口", "报名链接"} else "location"
            if _DEFERRED.search(raw) or (kind == "link" and _INACTIVE.search(raw)):
                continue
            if kind == "link":
                match = _URL_RE.search(raw)
                if not match:
                    continue
                value = match.group(0).rstrip("。，,；;：:！!？?）)]>")
                if not value:
                    continue
            else:
                value = raw.strip().rstrip("。，,；;：:！!？?")
                if not value or _DEFERRED.search(value):
                    continue
            excerpt_start, excerpt_end = _entry_excerpt_bounds(
                content, line_start + label.start(), line_start + value_end
            )
            excerpt = content[excerpt_start:excerpt_end]
            if value not in excerpt:
                continue
            entries.append(EntryPoint(kind, value, excerpt, excerpt_start, excerpt_end))

    for match in _URL_RE.finditer(content):
        if any(entry.value == match.group(0).rstrip("。，,；;：:！!？?）)]>") for entry in entries):
            continue
        line_start, line_end = _url_sentence_bounds(content, match.start(), match.end())
        sentence = content[line_start:line_end]
        value = match.group(0).rstrip("。，,；;：:！!？?）)]>")
        if _DEFERRED.search(sentence) or _INACTIVE.search(sentence):
            continue
        if not _is_application_url_context(sentence, value):
            continue
        excerpt_start, excerpt_end = _entry_excerpt_bounds(content, line_start, line_end)
        excerpt = content[excerpt_start:excerpt_end]
        if value in excerpt:
            entries.append(EntryPoint("link", value, excerpt, excerpt_start, excerpt_end))

    entries.sort(key=lambda item: (item.start, item.end))
    return tuple(entries)


def extract_application_guide(
    notice: Notice, deadline_tasks: Iterable[DeadlineTask] | None = None
) -> ApplicationGuide:
    tasks = tuple(extract_deadline_tasks([notice]) if deadline_tasks is None else (
        task for task in deadline_tasks if task.notice == notice
    ))
    materials, steps = _extract_sections(notice)
    entries = _extract_entries(notice)
    return ApplicationGuide(notice, tasks, materials, steps, entries)


def extract_application_guides(
    notices: Iterable[Notice], deadline_tasks: Iterable[DeadlineTask] | None = None
) -> list[ApplicationGuide]:
    selected_notices = list(notices)
    if deadline_tasks is None:
        extracted_tasks = extract_deadline_tasks(selected_notices)
    else:
        extracted_tasks = list(deadline_tasks)
    return [
        extract_application_guide(
            notice,
            (task for task in extracted_tasks if task.notice == notice),
        )
        for notice in selected_notices
    ]


def application_guide_to_dict(guide: ApplicationGuide) -> dict:
    def evidence(item: GuideItem | EntryPoint) -> dict:
        if isinstance(item, GuideItem):
            return {"text": item.text, "excerpt": item.excerpt, "start": item.start, "end": item.end}
        return {
            "kind": item.kind,
            "value": item.value,
            "excerpt": item.excerpt,
            "start": item.start,
            "end": item.end,
        }

    return {
        "notice": notice_to_dict(guide.notice),
        "deadline_tasks": [
            {
                "title": task.title,
                "deadline": task.deadline,
                "excerpt": task.excerpt,
                "start": task.start,
                "end": task.end,
            }
            for task in guide.deadline_tasks
        ],
        "materials": [evidence(item) for item in guide.materials],
        "steps": [evidence(item) for item in guide.steps],
        "entry_points": [evidence(item) for item in guide.entry_points],
        "statuses": guide.statuses,
    }


def _location(item: GuideItem | EntryPoint, notice: Notice) -> str:
    if item.end > item.start:
        return f"通知 ID：{notice.id}；正文第 {item.start + 1}-{item.end} 个字符（从 1 开始，含首尾）"
    return f"通知 ID：{notice.id}；正文为空，无字符范围"


def _provenance(notice: Notice, source: str) -> str:
    value = "；".join(part for part in (notice.source, notice.url) if part)
    return value or f"{source}（通知 ID：{notice.id}）"


def _render_item_terminal(item: GuideItem | EntryPoint, notice: Notice, index: int) -> list[str]:
    label = item.text if isinstance(item, GuideItem) else item.value
    return [
        f"  {index}. {label}",
        f"     原文片段：{item.excerpt or '（正文为空）'}",
        f"     定位：{_location(item, notice)}",
    ]


def _render_item_markdown(item: GuideItem | EntryPoint, notice: Notice) -> list[str]:
    label = item.text if isinstance(item, GuideItem) else item.value
    return [
        f"- [ ] {_markdown_text(label)}",
        f"  - 原文片段：{_markdown_text(item.excerpt or '（正文为空）')}",
        f"  - 定位：{_markdown_text(_location(item, notice))}",
    ]


def format_application_guides(
    guides: Iterable[ApplicationGuide],
    target_date: date,
    *,
    source: str = "",
    markdown: bool = False,
) -> str:
    selected = list(guides)
    if not selected:
        return f"{target_date.isoformat()} 没有符合条件的校园通知。"
    sections: list[str] = []
    for guide_index, guide in enumerate(selected, start=1):
        notice = guide.notice
        if markdown:
            sections.append(f"## {_markdown_text(notice.title)}")
            sections.append(f"- 通知 ID：{_markdown_text(notice.id)}")
            sections.append(f"- 来源：{_markdown_text(_provenance(notice, source))}")
            for heading, items, status in (
                ("申请材料", guide.materials, guide.materials_status),
                ("办理步骤", guide.steps, guide.steps_status),
                ("办理入口", guide.entry_points, guide.entry_status),
            ):
                sections.append(f"### {heading}")
                if not items:
                    sections.append(f"{heading}：{status}")
                    continue
                for item_index, item in enumerate(items, start=1):
                    sections.extend(_render_item_markdown(item, notice))
            sections.append("### 截止事项")
            if not any(task.deadline for task in guide.deadline_tasks):
                sections.append("截止事项：未明确说明")
            for task in guide.deadline_tasks:
                if task.deadline is None:
                    sections.append("截止时间：待确认（未识别到明确截止日期，请查看原文）")
                    sections.append(f"原文片段：{_markdown_text(task.excerpt or '（正文为空）')}")
                    sections.append(f"定位：{_markdown_text(_location(task, notice))}")
                    continue
                deadline = task.deadline
                if len(deadline) == 10:
                    deadline += "（未注明具体时间）"
                sections.append(f"- [ ] {_markdown_text(task.title)}")
                sections.append(f"  - 截止时间：{_markdown_text(deadline)}")
                sections.append(f"  - 原文片段：{_markdown_text(task.excerpt or '（正文为空）')}")
                sections.append(f"  - 定位：{_markdown_text(_location(task, notice))}")
        else:
            sections.append(f"{guide_index}. {notice.title}")
            sections.append(f"   通知 ID：{notice.id}")
            sections.append(f"   来源：{_provenance(notice, source)}")
            if notice.url:
                sections.append(f"   通知网址：{notice.url}")
            for heading, items, status in (
                ("申请材料", guide.materials, guide.materials_status),
                ("办理步骤", guide.steps, guide.steps_status),
                ("办理入口", guide.entry_points, guide.entry_status),
            ):
                sections.append(heading)
                if not items:
                    sections.append(f"  {heading}：{status}")
                    continue
                for item_index, item in enumerate(items, start=1):
                    sections.extend(_render_item_terminal(item, notice, item_index))
            sections.append("截止事项")
            if not any(task.deadline for task in guide.deadline_tasks):
                sections.append("  截止事项：未明确说明")
            task_index = 0
            for task in guide.deadline_tasks:
                if task.deadline is None:
                    sections.append("  截止时间：待确认（未识别到明确截止日期，请查看原文）")
                    sections.append(f"  原文片段：{task.excerpt or '（正文为空）'}")
                    sections.append(f"  定位：{_location(task, notice)}")
                    continue
                task_index += 1
                deadline = task.deadline
                if len(deadline) == 10:
                    deadline += "（未注明具体时间）"
                sections.append(f"  {task_index}. {task.title}")
                sections.append(f"     截止时间：{deadline}")
                sections.append(f"     原文片段：{task.excerpt or '（正文为空）'}")
                sections.append(f"     定位：{_location(task, notice)}")
        sections.append("")
    sections.append("最终办理要求以官方通知为准。")
    return "\n".join(sections).rstrip()


__all__ = [
    "ApplicationGuide",
    "EntryPoint",
    "GuideItem",
    "application_guide_to_dict",
    "extract_application_guide",
    "extract_application_guides",
    "format_application_guides",
]
