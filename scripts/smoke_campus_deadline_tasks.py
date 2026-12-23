#!/usr/bin/env python3
"""通过正式 CLI 验证校园通知截止待办及其原文溯源。"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "deadline_tasks" / "notices.json"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def run_cli(source: Path, *arguments: str) -> str:
    command = [
        sys.executable,
        "-m",
        "smart_campus_assistant.notice_digest",
        "--file",
        str(source),
        *arguments,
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


def require_text(output: str, expected: str, label: str) -> None:
    require(expected in output, f"{label}缺少预期内容：{expected}\n{output}")


def require_absent(output: str, unexpected: str, label: str) -> None:
    require(unexpected not in output, f"{label}包含不应出现的内容：{unexpected}\n{output}")


def write_fixture(path: Path, notices: list[dict[str, str]]) -> None:
    path.write_text(
        json.dumps({"notices": notices}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def require_selected(
    output: str,
    notices: list[dict[str, str]],
    selected_ids: set[str],
    label: str,
) -> None:
    for notice in notices:
        if notice["id"] in selected_ids:
            require_text(output, notice["id"], label)
            require_text(output, notice["title"], label)
        else:
            require_absent(output, notice["id"], label)
            require_absent(output, notice["title"], label)


def require_deadlines(output: str, label: str) -> None:
    for expected in (
        "2026-12-25 17:00",
        "2026-12-26 12:00",
        "2026-12-28（未注明具体时间）",
        "2026-12-30（未注明具体时间）",
    ):
        require_text(output, expected, label)


def require_provenance(
    output: str,
    notices: list[dict[str, str]],
    selected_ids: set[str],
    source: Path,
    label: str,
    *,
    markdown: bool = False,
) -> dict[str, list[dict[str, str]]]:
    by_id = {notice["id"]: notice for notice in notices}
    tasks_by_id: dict[str, list[dict[str, str]]] = {}
    blocks = re.split(r"(?m)^(?:\d+\. 事项标题：|- \[ \] )", output)[1:]
    require(bool(blocks), f"{label}没有独立待办。\n{output}")
    for block in blocks:
        if markdown:
            block = re.sub(r"\\([\\`*_{}\[\]<>#!|])", r"\1", block)
        matches = re.findall(
            r"(?m)^[ \t]*(?:- )?(截止时间|来源|原文片段|定位)：(.*)$", block
        )
        fields = dict(matches)
        require(
            len(matches) == len(fields) == 4,
            f"{label}待办未独立包含完整字段。\n{block}",
        )
        location = re.fullmatch(
            r"通知 ID：([^；\n]+)；正文第 (\d+)-(\d+) 个字符（从 1 开始，含首尾）",
            fields["定位"],
        )
        require(location is not None, f"{label}缺少可核验字符定位。\n{block}")
        notice_id, start_text, end_text = location.groups()
        require(notice_id in selected_ids, f"{label}定位到未选中的通知：{notice_id}")
        notice = by_id[notice_id]
        start, end = int(start_text), int(end_text)
        require(
            1 <= start <= end <= len(notice["content"]),
            f"{label}字符定位超出原文范围：{fields['定位']}",
        )
        require(
            fields["原文片段"] == notice["content"][start - 1 : end],
            f"{label}原文片段与字符定位不一致。\n{block}",
        )
        provenance = "；".join(
            notice[field] for field in ("source", "url") if notice.get(field)
        ) or f"{source}（通知 ID：{notice_id}）"
        require(
            fields["来源"] == provenance,
            f"{label}来源不匹配真实通知来源：{provenance}\n{block}",
        )
        require_text(block, notice["title"], f"{label}独立待办标题")
        tasks_by_id.setdefault(notice_id, []).append(fields)
    require(
        set(tasks_by_id) == selected_ids,
        f"{label}并未对每条选中通知提供可核验的原文定位。\n{output}",
    )
    return tasks_by_id


def require_multiple_deadlines(tasks: list[dict[str, str]], label: str) -> None:
    expected = {
        "2026-12-25 17:00": "2026年12月25日17:00",
        "2026-12-26 12:00": "2026年12月26日12:00",
        "2026-12-28（未注明具体时间）": "2026年12月28日",
    }
    require(
        len(tasks) == len(expected)
        and {task["截止时间"] for task in tasks} == expected.keys()
        and len({task["定位"] for task in tasks}) == len(expected),
        f"{label}没有为三个截止时间提供独立待办和不同的原文定位。\n{tasks}",
    )
    for task in tasks:
        require_text(task["原文片段"], expected[task["截止时间"]], f"{label}截止时间溯源")


def main() -> None:
    require(EXAMPLE.is_file(), f"缺少脱敏示例：{EXAMPLE}")
    temporary_root = Path(os.environ.get("TMPDIR", tempfile.gettempdir()))
    temporary_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="campus deadline tasks ", dir=temporary_root
    ) as temporary:
        source = Path(temporary) / "notice source with spaces.json"
        shutil.copyfile(EXAMPLE, source)
        notices = json.loads(source.read_text(encoding="utf-8"))["notices"]
        require(
            source.read_bytes() == EXAMPLE.read_bytes(),
            "冒烟输入没有完整复制仓库脱敏示例。",
        )
        by_id = {notice["id"]: notice for notice in notices}
        expected_ids = {
            "deadline-multiple",
            "deadline-date-only",
            "deadline-no-date",
            "deadline-relative",
            "deadline-other-published-date",
        }
        require(expected_ids <= by_id.keys(), "脱敏示例缺少冒烟所需的通知 ID。")
        selected_ids = expected_ids - {"deadline-other-published-date"}
        selected_date = by_id["deadline-multiple"]["published_at"]

        terminal_output = run_cli(
            source, "--date", selected_date, "--tasks", "--format", "terminal"
        )
        require_selected(terminal_output, notices, selected_ids, "终端待办")
        require_deadlines(terminal_output, "终端待办")
        terminal_tasks = require_provenance(
            terminal_output, notices, selected_ids, source, "终端待办"
        )
        require_multiple_deadlines(terminal_tasks["deadline-multiple"], "终端待办")
        require(
            run_cli(source, "--date", selected_date, "--tasks") == terminal_output,
            "--tasks 默认格式与显式 terminal 输出不一致。",
        )

        markdown_output = run_cli(
            source, "--date", selected_date, "--tasks", "--format", "markdown"
        )
        require_selected(markdown_output, notices, selected_ids, "Markdown 待办")
        require_deadlines(markdown_output, "Markdown 待办")
        markdown_tasks = require_provenance(
            markdown_output, notices, selected_ids, source, "Markdown 待办", markdown=True
        )
        require_multiple_deadlines(markdown_tasks["deadline-multiple"], "Markdown 待办")
        require(
            len(re.findall(r"^- \[ \] ", markdown_output, flags=re.MULTILINE)) >= 6,
            f"Markdown 未为多个截止日期及待确认项分别输出复选框。\n{markdown_output}",
        )

        keyword_output = run_cli(
            source,
            "--date",
            selected_date,
            "--keyword",
            "课程实践场地申请表",
            "--keyword",
            "缴费截止时间",
            "--keyword",
            "假期住宿",
            "--tasks",
        )
        require_selected(
            keyword_output,
            notices,
            {"deadline-multiple", "deadline-date-only"},
            "日期与重复关键词 OR 筛选",
        )
        require_deadlines(keyword_output, "日期与重复关键词 OR 筛选")

        undated_output = run_cli(
            source,
            "--date",
            selected_date,
            "--keyword",
            "校园志愿服务",
            "--tasks",
        )
        require_selected(
            undated_output, notices, {"deadline-no-date"}, "无明确日期通知"
        )
        require(
            re.search(r"待确认|待核实|人工确认|未注明|未明确|无明确|无截止", undated_output)
            is not None,
            f"无明确日期时没有保留核对提示。\n{undated_output}",
        )

        relative_output = run_cli(
            source,
            "--date",
            selected_date,
            "--keyword",
            "补充工作坊报名材料",
            "--tasks",
        )
        require_selected(
            relative_output, notices, {"deadline-relative"}, "相对日期通知"
        )
        require(
            re.search(r"待确认|待核实|人工确认|未注明|未明确|无明确|无截止", relative_output)
            is not None,
            f"相对日期未提示人工核对。\n{relative_output}",
        )
        require_absent(relative_output, "2026-12-24", "相对日期不应精确换算")

        for output_format in ("terminal", "markdown"):
            for arguments in (
                ("--date", selected_date, "--keyword", "不存在的截止待办关键词"),
                ("--date", "2098-01-02"),
            ):
                empty_output = run_cli(
                    source, "--tasks", "--format", output_format, *arguments
                )
                require_text(empty_output, arguments[1], "空结果日期")
                require(
                    re.search(r"没有|无符合", empty_output) is not None,
                    f"空结果未输出中文说明。\n{empty_output}",
                )
                require_selected(empty_output, notices, set(), "空结果")
                require_absent(empty_output, "- [ ] ", "空结果")

        old_output = run_cli(source, "--date", selected_date)
        require_selected(old_output, notices, selected_ids, "默认旧通知简报")
        require_text(old_output, f"校园通知（{selected_date}）", "默认旧通知简报")
        for notice in notices:
            if notice["id"] in selected_ids:
                require_text(old_output, notice["content"], "默认旧通知完整原文")
        require_absent(old_output, "- [ ] ", "默认旧通知简报")
        require_absent(old_output, "原文定位", "默认旧通知简报")

        today = date.today()
        today_source = Path(temporary) / "today notice source.json"
        today_notice = {
            **by_id["deadline-date-only"],
            "id": "deadline-dynamic-today",
            "title": "动态当天报名材料提交提醒",
            "published_at": today.isoformat(),
            "content": "请于2099年12月31日17:00前提交动态当天报名材料。",
        }
        today_notice.pop("source", None)
        today_notice.pop("url", None)
        yesterday_notice = {
            **today_notice,
            "id": "deadline-dynamic-yesterday",
            "title": "动态昨日应排除通知",
            "published_at": (today - timedelta(days=1)).isoformat(),
        }
        tomorrow_notice = {
            **today_notice,
            "id": "deadline-dynamic-tomorrow",
            "title": "动态明日应排除通知",
            "published_at": (today + timedelta(days=1)).isoformat(),
        }
        dynamic_notices = [yesterday_notice, today_notice, tomorrow_notice]
        write_fixture(today_source, dynamic_notices)
        today_output = run_cli(today_source, "--tasks")
        require_selected(
            today_output,
            dynamic_notices,
            {"deadline-dynamic-today"},
            "省略 --date 的真实当天筛选",
        )
        require_text(today_output, today.isoformat(), "省略 --date 的真实当天筛选")
        require_text(today_output, "2099-12-31 17:00", "省略 --date 的真实当天截止待办")
        require_provenance(
            today_output,
            dynamic_notices,
            {"deadline-dynamic-today"},
            today_source,
            "带空格路径的输入文件来源回退",
        )

    print(
        "校园截止待办 CLI 冒烟通过：真实终端/Markdown、多截止时间、原文溯源、"
        "无日期/相对日期提示、日期+关键词 OR、空结果、默认当天及旧简报兼容。"
    )


if __name__ == "__main__":
    main()
