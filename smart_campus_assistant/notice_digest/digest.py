"""Load and filter campus notices from the shared campus source."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path


DEFAULT_NOTICE_PATH = Path(__file__).resolve().parents[2] / "server" / "notices.json"


@dataclass(frozen=True)
class Notice:
    id: str
    title: str
    content: str
    published_at: date
    tag: str = ""
    source: str = ""
    url: str = ""


def _parse_date(value: object, label: str) -> date:
    if not isinstance(value, str):
        raise ValueError(f"{label}必须使用 YYYY-MM-DD 格式")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{label}必须使用 YYYY-MM-DD 格式") from error
    if parsed.isoformat() != value:
        raise ValueError(f"{label}必须使用 YYYY-MM-DD 格式")
    return parsed


def load_notices(path: str | Path | None = None) -> list[Notice]:
    """Load notices from the shared top-level ``notices`` JSON array."""
    source = Path(path) if path is not None else DEFAULT_NOTICE_PATH
    data = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(data, Mapping) or not isinstance(data.get("notices"), list):
        raise ValueError("JSON 顶层必须包含 notices 通知数组")

    notices: list[Notice] = []
    for index, item in enumerate(data["notices"], start=1):
        label = f"第 {index} 条通知"
        if not isinstance(item, Mapping):
            raise ValueError(f"{label}必须是 JSON 对象")
        identifier = item.get("id")
        title = item.get("title")
        content = item.get("content")
        tag = item.get("tag", "")
        notice_source = item.get("source", "")
        url = item.get("url", "")
        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError(f"{label}缺少有效的 id")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{label}缺少有效的 title")
        if not isinstance(content, str):
            raise ValueError(f"{label}缺少有效的 content")
        if not isinstance(tag, str):
            raise ValueError(f"{label}的 tag 必须是字符串")
        if not isinstance(notice_source, str):
            raise ValueError(f"{label}的 source 必须是字符串")
        if not isinstance(url, str):
            raise ValueError(f"{label}的 url 必须是字符串")
        published_at = _parse_date(item.get("published_at"), f"{label}的 published_at")
        notices.append(
            Notice(
                identifier,
                title,
                content,
                published_at,
                tag=tag.strip(),
                source=notice_source.strip(),
                url=url.strip(),
            )
        )
    return notices


def notice_to_dict(notice: Notice) -> dict[str, str]:
    """Serialize a notice for the campus API."""
    item = {
        "id": notice.id,
        "title": notice.title,
        "content": notice.content,
        "published_at": notice.published_at.isoformat(),
    }
    if notice.tag:
        item["tag"] = notice.tag
    if notice.source:
        item["source"] = notice.source
    if notice.url:
        item["url"] = notice.url
    return item


def filter_notices(
    notices: Iterable[Notice],
    keywords: Iterable[str] = (),
    target_date: date | None = None,
) -> list[Notice]:
    """Select notices on one date; repeated keywords use OR substring matching."""
    selected_date = target_date if target_date is not None else date.today()
    terms = [keyword.strip().casefold() for keyword in keywords if keyword.strip()]
    matching: list[Notice] = []
    for notice in notices:
        if notice.published_at != selected_date:
            continue
        if not terms or any(
            term in notice.title.casefold() or term in notice.content.casefold()
            for term in terms
        ):
            matching.append(notice)
    return matching


def format_notices(notices: Iterable[Notice], target_date: date) -> str:
    """Render selected notices in Simplified Chinese."""
    selected = list(notices)
    if not selected:
        return f"{target_date.isoformat()} 没有符合条件的校园通知。"

    sections = [f"校园通知（{target_date.isoformat()}）"]
    for notice in selected:
        sections.extend(
            [
                f"通知编号：{notice.id}",
                f"标题：{notice.title}",
                f"发布日期：{notice.published_at.isoformat()}",
                f"内容：{notice.content}",
                "",
            ]
        )
    return "\n".join(sections).rstrip()

