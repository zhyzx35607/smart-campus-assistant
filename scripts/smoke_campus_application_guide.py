#!/usr/bin/env python3
"""通过正式 CLI 验证校园通知办事指南及其原文溯源。"""

from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from smart_campus_assistant.notice_digest import Notice


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "application_guide" / "notices.json"
TARGET_DATE = date(2026, 12, 23)
SECTION_LABELS = ("申请材料", "办理步骤", "办理入口", "截止事项")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def require_text(output: str, expected: str, label: str) -> None:
    require(expected in output, f"{label}缺少预期内容：{expected}\n{output}")


def run_cli(source: Path, output_format: str) -> str:
    command = [
        sys.executable,
        "-m",
        "smart_campus_assistant.notice_digest",
        "--guide",
        "--file",
        str(source),
        "--date",
        TARGET_DATE.isoformat(),
        "--format",
        output_format,
    ]
    process = subprocess.run(
        command,
        cwd=ROOT,
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )
    require(
        process.returncode == 0,
        f"正式 CLI 运行失败：{shlex.join(command)}\n"
        f"退出码：{process.returncode}\n{process.stdout}{process.stderr}",
    )
    return process.stdout


def split_guides(output: str, notices: list[Notice], label: str) -> dict[str, str]:
    boundaries: list[tuple[Notice, int]] = []
    for notice in notices:
        heading = re.search(
            r"(?m)^(?:#{1,6}[ \t]+)?(?:\d+\.[ \t]+)?(?:标题：)?"
            + re.escape(notice.title)
            + r"[ \t]*$",
            output,
        )
        require(heading is not None, f"{label}缺少独立通知标题：{notice.title}\n{output}")
        boundaries.append((notice, heading.start()))
    require(
        [position for _, position in boundaries] == sorted(position for _, position in boundaries),
        f"{label}未保留输入通知顺序。\n{output}",
    )
    guides: dict[str, str] = {}
    for index, (notice, start) in enumerate(boundaries):
        end = boundaries[index + 1][1] if index + 1 < len(boundaries) else len(output)
        block = output[start:end]
        require_text(block, notice.id, f"{label}独立指南")
        require_text(block, notice.source, f"{label}独立指南来源")
        if notice.url:
            require_text(block, notice.url, f"{label}独立指南原文链接")
        for other in notices:
            if other.id != notice.id:
                require(
                    other.id not in block and other.title not in block,
                    f"{label}指南混入其他通知：{notice.id}\n{block}",
                )
        guides[notice.id] = block
    return guides


def split_sections(guide: str, label: str) -> dict[str, str]:
    headings = list(
        re.finditer(
            r"(?m)^(?:#{1,6}[ \t]+)?(申请材料|办理步骤|办理入口|截止事项)[ \t]*$",
            guide,
        )
    )
    require(
        [heading.group(1) for heading in headings] == list(SECTION_LABELS),
        f"{label}没有分别列出材料、步骤、入口和截止事项。\n{guide}",
    )
    sections: dict[str, str] = {}
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(guide)
        sections[heading.group(1)] = guide[heading.start() : end]
    return sections


def require_items(section: str, expected: list[str], label: str, *, markdown: bool) -> None:
    if markdown:
        items = re.findall(r"(?m)^- \[ \] (.+)$", section)
    else:
        numbered = re.findall(r"(?m)^[ \t]*(\d+)\.[ \t]+(.+)$", section)
        require(
            [number for number, _ in numbered] == list(map(str, range(1, len(expected) + 1))),
            f"{label}条目编号不连续。\n{section}",
        )
        items = [item for _, item in numbered]
    require(items == expected, f"{label}条目未按原文顺序输出。\n{section}")


def require_evidence(guide: str, notice: Notice, label: str) -> int:
    evidence = re.findall(
        r"(?m)^[ \t]*(?:- )?原文片段：(.*)\n"
        r"[ \t]*(?:- )?定位：通知 ID：([^；\n]+)；"
        r"正文第 (\d+)-(\d+) 个字符（从 1 开始，含首尾）[ \t]*$",
        guide,
    )
    require(
        len(evidence) == guide.count("原文片段：") == guide.count("定位："),
        f"{label}提取条目没有逐项附上可核验原文和字符定位。\n{guide}",
    )
    for excerpt, notice_id, start_text, end_text in evidence:
        start, end = int(start_text), int(end_text)
        require(notice_id == notice.id, f"{label}字符定位指向其他通知：{notice_id}")
        require(
            1 <= start <= end <= len(notice.content),
            f"{label}字符定位超出正文范围：{start}-{end}",
        )
        require(
            excerpt == notice.content[start - 1 : end],
            f"{label}原文片段与字符定位不一致：{start}-{end}\n{excerpt}",
        )
    return len(evidence)


def verify_output(output: str, notices: list[Notice], output_format: str) -> None:
    label = f"{output_format} 办事指南"
    markdown = output_format == "markdown"
    if markdown:
        require(re.search(r"(?m)^#{1,6} ", output) is not None, "Markdown 缺少标题结构。")
        output = re.sub(r"\\([\\`*_{}\[\]<>#!|])", r"\1", output)
    guides = split_guides(output, notices, label)
    sections = {
        notice.id: split_sections(guides[notice.id], f"{label} {notice.id}")
        for notice in notices
    }

    complete = sections["guide-scholarship"]
    require_items(
        complete["申请材料"], ["奖助申请表", "在读证明"], f"{label}完整材料", markdown=markdown
    )
    require_items(
        complete["办理步骤"],
        [
            "登录学生资助平台填写奖助申请表",
            "上传在读证明并提交申请",
            "携原件到资助窗口核验",
        ],
        f"{label}完整步骤",
        markdown=markdown,
    )
    require_text(
        complete["办理入口"],
        "https://example.invalid/forms/student-support",
        f"{label}线上入口",
    )
    require_text(complete["办理入口"], "学生服务大厅二层资助窗口", f"{label}线下入口")
    require(
        "https://example.invalid/notices/student-support" not in complete["办理入口"],
        f"{label}将通知原文链接列为办理入口。\n{complete['办理入口']}",
    )
    require_text(complete["截止事项"], "2026-12-29 17:00", f"{label}明确截止时间")
    require("未明确说明" not in guides["guide-scholarship"], f"{label}完整指南出现缺项。")

    partial = sections["guide-event"]
    require_items(
        partial["办理步骤"],
        ["选择参加场次", "确认报名信息"],
        f"{label}部分指南步骤",
        markdown=markdown,
    )
    require_text(partial["申请材料"], "申请材料：未明确说明", f"{label}缺少材料")
    require_text(partial["办理入口"], "办理入口：未明确说明", f"{label}缺少入口")
    require_text(
        partial["截止事项"],
        "2026-12-27（未注明具体时间）",
        f"{label}仅日期的截止事项",
    )

    general = sections["guide-general"]
    for field in SECTION_LABELS[:3]:
        require_text(general[field], f"{field}：未明确说明", f"{label}一般公告缺项")
    require_text(general["截止事项"], "截止事项：未明确说明", f"{label}一般公告截止状态")
    require_text(
        general["截止事项"],
        "未识别到明确截止日期",
        f"{label}一般公告截止说明",
    )
    general_sections = "\n".join(general.values())
    require(
        re.search(r"(?m)^[ \t]*(?:[-*+] \[[ xX]\]|\d+[.)])[ \t]+", general_sections) is None,
        f"{label}普通公告被渲染成待办。\n{general_sections}",
    )
    require(
        re.search(r"截止时间：[^\n]*2026(?:-|年)12(?:-|月)26", general["截止事项"]) is None,
        f"{label}将阅览室开放日期作为截止日期。\n{general['截止事项']}",
    )

    expected_counts = {"guide-scholarship": 8, "guide-event": 3, "guide-general": 1}
    for notice in notices:
        count = require_evidence(guides[notice.id], notice, f"{label} {notice.id}")
        require(
            count == expected_counts[notice.id],
            f"{label}提取内容或原文证据条目数量不符：{notice.id}，实际 {count}。",
        )


def main() -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from smart_campus_assistant.notice_digest import load_notices

    require(EXAMPLE.is_file(), f"缺少脱敏示例：{EXAMPLE}")
    original_digest = hashlib.sha256(EXAMPLE.read_bytes()).digest()
    with tempfile.TemporaryDirectory(prefix="campus application guide ") as temporary:
        source = Path(temporary) / "notice source with spaces.json"
        shutil.copyfile(EXAMPLE, source)
        require(" " in str(source), "冒烟输入路径没有包含空格。")
        notices = load_notices(source)
        require(
            [notice.id for notice in notices] == ["guide-scholarship", "guide-event", "guide-general"],
            "脱敏示例缺少完整、部分及一般公告三类通知。",
        )
        require(
            all(notice.published_at == TARGET_DATE for notice in notices),
            "示例通知发布日期与固定冒烟日期不一致。",
        )
        for output_format in ("terminal", "markdown"):
            verify_output(run_cli(source, output_format), notices, output_format)
        require(
            hashlib.sha256(source.read_bytes()).digest() == original_digest,
            "办事指南 CLI 改写了临时输入文件。",
        )
        require(
            hashlib.sha256(EXAMPLE.read_bytes()).digest() == original_digest,
            "办事指南冒烟改写了仓库脱敏示例。",
        )
    print("校园通知办事指南 CLI 冒烟通过：双格式、完整与缺项指南、原文字符定位及输入文件完整性。")


if __name__ == "__main__":
    main()
