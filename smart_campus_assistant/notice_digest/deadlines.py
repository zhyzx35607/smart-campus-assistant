"""Extract explicit campus-notice deadlines without guessing relative dates."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from .digest import Notice


@dataclass(frozen=True)
class DeadlineTask:
    notice: Notice
    title: str
    deadline: str | None
    excerpt: str
    start: int
    end: int


@dataclass(frozen=True)
class _DateMention:
    start: int
    end: int
    value: str


_DATE = re.compile(
    r"(?<!\d)(?:(?:(?P<year>\d{4})\s*年\s*)?"
    r"(?P<month>\d{1,2})\s*月\s*(?P<day>\d{1,2})\s*[日号]"
    r"|(?P<iso_year>\d{4})-(?P<iso_month>\d{1,2})-(?P<iso_day>\d{1,2})(?!\d))"
)
_WEEKDAY = re.compile(r"\s*[（(](?:星期|周)[一二三四五六日天][）)]")
_CLOCK = re.compile(
    r"\s*T?\s*(?P<period>凌晨|早上|上午|中午|下午|傍晚|晚上)?\s*"
    r"(?P<hour>\d{1,2})(?:\s*[:：]\s*(?P<minute>\d{1,2})"
    r"|\s*[点时](?:\s*(?P<ch_minute>\d{1,2})\s*分?)?(?P<half>半)?)"
    r"(?!\d)"
)
_TIME_RANGE = re.compile(r"\s*(?:至|到|[-~～—–])\s*")
_CLAUSE = re.compile(r"[^，,。！？!?；;\n\r]+")
_ACTION = re.compile(
    r"报名|缴费|交费|提交|上交|报送|递交|交齐|交纳|缴纳|申请|申报|填报|填写|登记|"
    r"确认|反馈|上传|补交|交回|选课|退课|领取|办理|注册|预约|投递|投票|退费|"
    r"打印|下载|复核|复查|补报|回复|答复"
)
_DEADLINE = re.compile(r"截止|截至|最迟|到期|最后期限|限期|期限|届满")
_EVENT = re.compile(
    r"(?:活动|讲座|会议|比赛|考试|培训|面试|宣讲|答辩)(?:时间|日期|安排)?|"
    r"开始|启动|开放|举行|举办|开展|召开|开课|开幕|开考|发布|公布|印发"
)
_START_AFTER = re.compile(
    r"^\s*(?:起(?!止)|开始|启动|开放|举行|举办|开展|召开|开课|开幕|开考|"
    r"发布|公布|印发|参加|(?:报名|缴费|申请)(?:开始|启动|开放))"
)
_START_BEFORE = re.compile(
    r"(?:开始|启动|开放|发布|公布|印发)(?:时间|日期)?\s*[:：为是]?\s*$|[自从]\s*$"
)
_BOUND_AFTER = re.compile(r"^\s*(?:之前|以前|前|截止|截至|到期|为止|止|结束|关闭|后不再)")
_RANGE = re.compile(r"[\s，,]*(?:起|开始)?[\s，,]*(?:至|到|[-~～—–])[\s，,]*")
_JOIN = re.compile(r"(?:并|同时|另|且)(?:请|须|应)?(?:于|在)|(?:请|须|应)(?:于|在)")
_ACTION_AFTER = re.compile(
    r"^\s*(?:(?:请|须|应|需|完成|及时|尽快|务必|统一|集中|现场|在线|网上|进行)\s*){0,3}"
    rf"(?:{_ACTION.pattern})"
)


def _clock_value(match: re.Match[str]) -> str | None:
    hour = int(match.group("hour"))
    minute = int(match.group("minute") or match.group("ch_minute") or 0)
    if match.group("half"):
        minute = 30
    period = match.group("period")
    if period and not 1 <= hour <= 12:
        return None
    if period in {"下午", "傍晚", "晚上"} and hour < 12:
        hour += 12
    elif period == "凌晨" and hour == 12:
        hour = 0
    elif period == "中午" and hour < 11:
        hour += 12
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return None
    return f"{hour:02d}:{minute:02d}"


def _date_mentions(content: str, year: int) -> list[_DateMention]:
    mentions: list[_DateMention] = []
    for match in _DATE.finditer(content):
        try:
            parsed = date(
                int(match.group("iso_year") or match.group("year") or year),
                int(match.group("iso_month") or match.group("month")),
                int(match.group("iso_day") or match.group("day")),
            )
        except ValueError:
            continue
        end = match.end()
        weekday = _WEEKDAY.match(content, end)
        if weekday:
            end = weekday.end()
        clock = _CLOCK.match(content, end)
        clock_value = _clock_value(clock) if clock else None
        if clock and not clock_value:
            continue
        if clock and clock_value:
            end = clock.end()
            connector = _TIME_RANGE.match(content, end)
            last_clock = _CLOCK.match(content, connector.end()) if connector else None
            last_value = _clock_value(last_clock) if last_clock else None
            if last_clock and not last_value:
                continue
            if last_clock and last_value:
                end = last_clock.end()
                clock_value = last_value
        value = parsed.isoformat()
        if clock_value:
            value += f" {clock_value}"
        mentions.append(_DateMention(match.start(), end, value))
    return mentions


def _trim_span(content: str, start: int, end: int) -> tuple[int, int]:
    while start < end and content[start].isspace():
        start += 1
    while start < end and content[end - 1].isspace():
        end -= 1
    return start, end


def _split_between(content: str, left: _DateMention, right: _DateMention, start: int) -> int:
    between = content[left.end : right.start]
    joined = list(_JOIN.finditer(between))
    if joined:
        return left.end + joined[-1].start()
    actions = list(_ACTION.finditer(between))
    if actions:
        last_action = actions[-1]
        if _DEADLINE.search(between[last_action.end() :]):
            return left.end + last_action.start()
        if _ACTION.search(content[start : left.start]) and not re.match(r"\s*(?:之前|以前|前)", between):
            return left.end + last_action.start()
        return left.end + last_action.end()
    deadline = _DEADLINE.search(between)
    if deadline and not _BOUND_AFTER.match(between):
        return left.end + deadline.start()
    return right.start


def _is_deadline(content: str, mention: _DateMention, start: int, end: int) -> bool:
    before = content[start : mention.start]
    after = content[mention.end : end].lstrip(" \t\r\n，,:：")
    if _START_AFTER.match(after) or _START_BEFORE.search(before):
        return False
    if re.match(r"(?:已|共|累计|统计)", after) and re.search(r"截至", before):
        return False
    if _TIME_RANGE.match(after) and re.match(r"\d{1,2}\s*[日号]", after.lstrip("至到-~～—– ")):
        return False
    actions = list(_ACTION.finditer(before))
    deadlines = list(_DEADLINE.finditer(before))
    events = list(_EVENT.finditer(before))
    action_position = actions[-1].start() if actions else -1
    deadline_position = deadlines[-1].start() if deadlines else -1
    event_position = events[-1].start() if events else -1
    bound = bool(_BOUND_AFTER.match(after))
    has_action = bool(actions or _ACTION.search(after))
    following_action = bool(_ACTION_AFTER.match(after))
    if event_position > max(action_position, deadline_position) and not (
        (bound and has_action) or following_action
    ):
        return False
    if deadlines or (bound and has_action):
        return True
    if _DEADLINE.match(after.lstrip()):
        return True
    return bool(actions and event_position < action_position) or following_action


def _task_title(notice: Notice, excerpt: str) -> str:
    label = " ".join(excerpt.split())
    if len(label) > 48:
        label = label[:48] + "…"
    return f"{notice.title}｜{label}" if label and label != notice.title else notice.title


def extract_deadline_tasks(notices: Iterable[Notice]) -> list[DeadlineTask]:
    """Use explicit body dates; missing years use the publication year as written."""
    tasks: list[DeadlineTask] = []
    for notice in notices:
        content = notice.content
        mentions = _date_mentions(content, notice.published_at.year)
        clauses = list(_CLAUSE.finditer(content))
        notice_tasks: list[DeadlineTask] = []
        for clause_index, clause in enumerate(clauses):
            local = [mention for mention in mentions if clause.start() <= mention.start < clause.end()]
            if not local:
                continue
            start, end = clause.span()
            if clause_index and not _ACTION.search(clause.group()):
                previous = clauses[clause_index - 1]
                separator = content[previous.end() : start]
                if not re.search(r"[。！？!?；;\n\r]", separator) and (
                    _ACTION.search(previous.group()) or _DEADLINE.search(previous.group())
                ):
                    start = previous.start()
            if clause_index + 1 < len(clauses) and not _ACTION.search(clause.group()):
                following = clauses[clause_index + 1]
                separator = content[end : following.start()]
                if (
                    not re.search(r"[。！？!?；;\n\r]", separator)
                    and not _DATE.search(following.group())
                    and _ACTION.search(following.group())
                ):
                    end = following.end()
            boundaries = [start]
            for left, right in zip(local, local[1:]):
                boundaries.append(
                    boundaries[-1]
                    if _RANGE.fullmatch(content[left.end : right.start])
                    else _split_between(content, left, right, boundaries[-1])
                )
            for mention_index, mention in enumerate(local):
                if mention_index + 1 < len(local) and _RANGE.fullmatch(
                    content[mention.end : local[mention_index + 1].start]
                ):
                    continue
                task_start = boundaries[mention_index]
                task_end = boundaries[mention_index + 1] if mention_index + 1 < len(local) else end
                if not _is_deadline(content, mention, task_start, task_end):
                    continue
                task_start, task_end = _trim_span(content, task_start, task_end)
                excerpt = content[task_start:task_end]
                notice_tasks.append(
                    DeadlineTask(notice, _task_title(notice, excerpt), mention.value, excerpt, task_start, task_end)
                )
        if not notice_tasks:
            relevant = next(
                (clause for clause in clauses if _ACTION.search(clause.group()) or _DEADLINE.search(clause.group())),
                clauses[0] if clauses else None,
            )
            start, end = _trim_span(content, *(relevant.span() if relevant else (0, len(content))))
            notice_tasks.append(DeadlineTask(notice, notice.title, None, content[start:end], start, end))
        tasks.extend(notice_tasks)
    return tasks


def _markdown_text(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]<>#!|])", r"\\\1", value).replace("\n", "\n    ")


def format_deadline_tasks(
    tasks: Iterable[DeadlineTask], target_date: date, *, source: str, markdown: bool = False
) -> str:
    """Render traceable tasks in Simplified Chinese, optionally as a checklist."""
    selected = list(tasks)
    if not selected:
        return f"{target_date.isoformat()} 没有符合条件的校园通知。"
    sections = [
        f"{'# ' if markdown else ''}校园通知截止事项（{target_date.isoformat()}）",
        "未注明年份的日期按通知发布年份识别，不推测跨年。",
        "",
    ]
    for index, task in enumerate(selected, start=1):
        provenance = "；".join(part for part in (task.notice.source, task.notice.url) if part)
        if not provenance:
            provenance = f"{source}（通知 ID：{task.notice.id}）"
        deadline = task.deadline or "待确认（未识别到明确截止日期，请查看原文）"
        if task.deadline and len(task.deadline) == 10:
            deadline += "（未注明具体时间）"
        location = f"通知 ID：{task.notice.id}；"
        if task.end > task.start:
            location += f"正文第 {task.start + 1}-{task.end} 个字符（从 1 开始，含首尾）"
        else:
            location += "正文为空，无字符范围"
        values = [
            ("截止时间", deadline),
            ("来源", provenance),
            ("原文片段", task.excerpt or "（正文为空）"),
            ("定位", location),
        ]
        if markdown:
            sections.append(f"- [ ] {_markdown_text(task.title)}")
            sections.extend(f"  - {label}：{_markdown_text(value)}" for label, value in values)
        else:
            sections.append(f"{index}. 事项标题：{task.title}")
            sections.extend(f"   {label}：{value}" for label, value in values)
        sections.append("")
    return "\n".join(sections).rstrip()
