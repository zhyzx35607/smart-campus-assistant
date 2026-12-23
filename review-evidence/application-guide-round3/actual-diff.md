# 校园办事指南：可直接审阅的实际差异

为避免复核文档引入行尾空白，仅将 diff 中空白上下文行的单个空格规范化为空行；功能内容与行号不变，补丁仍通过反向应用检查。

基线为 `291575c`，功能实现提交为 `fcc6519`；本轮未修改实现或测试。下方直接内嵌全部 10 个功能文件的完整 unified diff，不要求另行打开补丁。第二轮/第三轮的复核记录不计入功能差异。

```bash
git diff --binary --unified=3 291575c HEAD -- .github/workflows/ci.yml README.md examples/application_guide/notices.json scripts/smoke_campus_application_guide.py server/main.py server/tests/test_notice_application_guide.py smart_campus_assistant/notice_digest/__init__.py smart_campus_assistant/notice_digest/__main__.py smart_campus_assistant/notice_digest/application_guide.py smart_campus_assistant/notice_digest/test_application_guide.py
```

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 2079ed8..9768262 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -32,8 +32,10 @@ jobs:
       - run: python -m pytest -q smart_campus_assistant/course_calendar_export/test_export.py
       - run: python -m pytest -q smart_campus_assistant/notice_digest/test_digest.py
       - run: python -m pytest -q smart_campus_assistant/notice_digest/test_deadlines.py
+      - run: python -m pytest -q smart_campus_assistant/notice_digest/test_application_guide.py
       - run: python scripts/smoke_campus_notice_digest.py
       - run: python scripts/smoke_campus_deadline_tasks.py
+      - run: python scripts/smoke_campus_application_guide.py
       - run: python -m pytest -q tests/test_room_finder.py
       - run: python3 scripts/smoke-room-finder.py
       - run: python scripts/smoke_timetable_conflicts.py
diff --git a/README.md b/README.md
index d6487e3..1ebfb16 100644
--- a/README.md
+++ b/README.md
@@ -146,24 +146,25 @@ python3 scripts/smoke_assignment_planner.py

 浏览器演示可在本地直接使用，作业数据按学号保存在当前浏览器中。启动 API 并设置 `VITE_API_BASE_URL` 后，课程作业会写入本地 SQLite 数据库，便于验证前后端流程；清除站点数据或更换浏览器后，本地浏览器数据需要重新添加。

-## 使用校园通知今日简报
+## 使用校园通知今日简报与办事指南

-通知简报复用校园服务的共享通知来源 `server/notices.json`，该文件由首页原有的三条静态公告迁移而来，不是简报专用的独立数据入口。系统按发布日期筛选当天通知，并可按标题或正文中的关键词进一步筛选。通知数据顶层为 `notices` 数组，每条通知包含非空字符串 `id`、非空字符串 `title`、字符串 `content`、可选的字符串 `tag`、`source`（来源办公室）、`url`（原文链接）和 `YYYY-MM-DD` 格式的 `published_at`；仓库中的三条演示公告统一使用 `2026-12-22` 作为演示发布日期。
+校园通知简报和办事指南默认读取校园服务的共享通知来源 `server/notices.json`。通知 JSON 的顶层为 `notices` 数组，每条通知需要非空字符串 `id` 和 `title`、字符串 `content`，以及 `YYYY-MM-DD` 格式的 `published_at`。可选字符串字段包括 `tag`（标签）、`source`（来源办公室）和 `url`（原文链接）。

-```json
-{
-  "notices": [
-    {
-      "id": "notice-2026-12-22-001",
-      "title": "关于2026年春季学期期中教学检查工作的通知",
-      "content": "请各学院于4月15日前提交相关自查报告。",
-      "published_at": "2026-12-22"
-    }
-  ]
-}
+### 一键生成办事指南
+
+使用 Python 3.12，在仓库根目录运行以下命令。命令直接读取仓库中的脱敏示例，使用 Python 标准库即可运行。
+
+```bash
+python3 -m smart_campus_assistant.notice_digest \
+  --guide \
+  --date 2026-12-23 \
+  --file examples/application_guide/notices.json \
+  --format markdown
 ```

-在仓库根目录运行下面的命令，可用共享来源中的日期 `2026-12-22` 生成简报。省略 `--file` 时 CLI 直接读取 `server/notices.json`；如需隔离验证，也可以用 `--file path/to/notices.json` 临时指定同样格式的 JSON 文件。`--keyword` 可重复指定，任一关键词出现在标题或正文中即可匹配；不指定关键词时会列出该日期的全部通知。
+### 通知简报与筛选
+
+不加 `--tasks` 或 `--guide` 时，命令只输出筛选后的通知。下面的命令筛选共享来源中发布日期为 `2026-12-22`、标题或正文包含“教学”或“热水”的通知。

 ```bash
 python3 -m smart_campus_assistant.notice_digest \
@@ -172,42 +173,103 @@ python3 -m smart_campus_assistant.notice_digest \
   --keyword 热水
 ```

-省略 `--date` 时默认使用运行命令当天的日期；需要查看其他日期时，可传入 `--date YYYY-MM-DD`。没有符合日期和关键词条件的通知时，CLI 会明确输出“没有符合条件的校园通知”。启动 API 后，正式 HTTP 入口 `GET /api/notices` 也复用同一来源和筛选逻辑，例如 `GET /api/notices?date=2026-12-22&keyword=教学&keyword=热水`；省略 `date` 时由服务端使用当天日期。
+省略 `--keyword` 时会列出所选日期的全部通知。筛选结果为空时，CLI 会输出 `YYYY-MM-DD 没有符合条件的校园通知。`。
+
+| 参数 | 作用 |
+| --- | --- |
+| `--file PATH` | 读取指定通知 JSON。省略时读取 `server/notices.json`。 |
+| `--date YYYY-MM-DD` | 按通知的 `published_at` 筛选。省略时使用当天日期。 |
+| `--keyword 关键词` | 可重复指定。任一关键词出现在标题或正文中即可匹配。 |
+| `--tasks` | 从筛选后的通知提取截止事项。 |
+| `--guide` | 提取申请材料、办理步骤、办理入口和截止事项，并附带原文证据。与 `--tasks` 互斥。 |
+| `--format terminal\|markdown` | 选择 `--tasks` 或 `--guide` 的终端或 Markdown 输出，默认是 `terminal`。 |
+| `-h`、`--help` | 显示中文用法和选项说明。 |
+
+### 从通知生成办事指南

-小程序首页在配置 `campusApiBase` 后，会请求 `/api/notices?date=本地日期` 展示今日公告；未配置或请求失败时会显示对应状态，不再维护另一份静态公告列表。
+使用 `--guide` 后，每条筛选出的通知都会单独生成一份指南，包含通知标题和编号、申请材料、办理步骤、办理入口、截止事项、来源以及原文片段和字符定位。

-快速检查通知简报筛选测试可运行：
+- 申请材料来自“申请材料”“所需材料”等明确标题引出的编号条目。
+- 办理步骤来自“办理步骤”“办理流程”等明确标题引出的编号条目。
+- 办理入口来自正文明确标注的申请、报名、提交或办理链接，以及对应的受理地点。`source` 和 `url` 字段标识通知出处。
+- 每个材料、步骤和入口条目都保留原文片段和字符定位，便于用通知 `id` 回查完整正文。终端和 Markdown 输出的定位使用正文字符的 1 起始、含首尾范围。
+- 指南只整理明确写出的内容。未识别到的材料、步骤或入口会分别显示 `未明确说明`。
+
+终端输出适合直接查看，Markdown 输出适合复制到待办或文档。

 ```bash
-python3 -m pytest -q smart_campus_assistant/notice_digest/test_digest.py
+python3 -m smart_campus_assistant.notice_digest \
+  --guide \
+  --date 2026-12-23 \
+  --file examples/application_guide/notices.json \
+  --format terminal
+
+python3 -m smart_campus_assistant.notice_digest \
+  --guide \
+  --date 2026-12-23 \
+  --file examples/application_guide/notices.json \
+  --format markdown \
+  --keyword 奖助 \
+  --keyword 报名
+```
+
+示例 `examples/application_guide/notices.json` 使用虚构的办公室名称，所提供的链接使用 `example.invalid`。奖助申请通知包含两项编号材料、三步办理流程、线上链接、线下地点和 `2026-12-29 17:00` 截止时间。摄影工作坊通知提供步骤和截止日期。阅览室公告演示材料、步骤和入口均显示 `未明确说明` 的情形。
+
+### 截止事项与缺项提示
+
+加上 `--tasks` 可将筛选后的通知整理成截止事项清单。`--guide` 也会在每条通知的指南中列出相应的截止事项。
+
+```bash
+python3 -m smart_campus_assistant.notice_digest \
+  --tasks \
+  --date 2026-12-23 \
+  --file examples/deadline_tasks/notices.json \
+  --format markdown
 ```

-### 提取通知截止任务
+截止清单保留事项标题、截止日期或时间、来源、原文片段和字符定位。同一通知中的多个截止时间会分别列为独立事项。只有日期时会附“未注明具体时间”。“明天”等相对日期以及缺少明确日期的事项会提示查阅原文。缺少年份的月日使用通知发布日期的年份。示例中的住宿申请于 `2026-12-23` 截止，按其发布日期 `2026-12-22` 筛选即可查看。

-在正式简报入口加上 `--tasks`，可把筛选后的通知整理成截止任务清单；不传 `--tasks` 时，原有通知简报输出保持不变。仓库提供脱敏、虚构的校园通知示例 `examples/deadline_tasks/notices.json`，包含同一通知的报名、缴费、材料提交三个截止时间，只有日期而没有具体时间的通知、完全没有日期的通知、相对日期提醒，以及其他发布日期的通知。办公室名称均为脱敏示例，链接仅使用 `example.invalid`。
+### HTTP 办事指南接口
+
+`GET /api/notices` 提供按日期和关键词筛选的通知列表。按通知编号生成指南的接口使用同一份服务端数据 `server/notices.json`。在仓库根目录运行以下命令，虚拟环境和 SQLite 数据库放在临时目录中。

 ```bash
-python -m smart_campus_assistant.notice_digest --tasks --date 2026-12-23 --file examples/deadline_tasks/notices.json --format markdown
+CAMPUS_GUIDE_TMP="$(mktemp -d "${TMPDIR:-/tmp}/campus-guide.XXXXXX")"
+python3 -m venv "$CAMPUS_GUIDE_TMP/venv"
+. "$CAMPUS_GUIDE_TMP/venv/bin/activate"
+python3 -m pip install -r server/requirements.txt
+CAMPUS_DB_PATH="$CAMPUS_GUIDE_TMP/campus.sqlite3" python3 -m uvicorn server.main:app --reload
 ```

-省略 `--date` 时仍默认筛选今天发布的通知；`--date` 筛选的是通知的 `published_at`，**不是截止日期**。例如示例中的住宿申请于 `2026-12-23` 截止，但发布于 `2026-12-22`，因此不会进入上面指定 `2026-12-23` 的清单。`--keyword` 可重复指定，按 OR（任一命中）匹配标题或正文，例如：
+在另一个终端请求共享来源中的一条通知。

 ```bash
-python -m smart_campus_assistant.notice_digest --tasks --date 2026-12-23 \
-  --file examples/deadline_tasks/notices.json --format markdown \
-  --keyword 报名 --keyword 申请
+curl http://127.0.0.1:8000/api/notices/notice-2026-12-22-001/guide
 ```

-清单保留通知标题、提取到的截止日期或时间、来源 `source`／原文链接 `url`（未提供时可凭输入文件及通知 `id` 回查）、原文片段和字符定位，便于逐项对照通知。没有明确日期的内容会提示自行核对；相对日期（如“明天”）不会被精确换算，没有给出具体时间也不会擅自补成某个时刻。缺少年份的明确月日按通知发布日期的同一年解释，例如示例的“12月30日”为 `2026-12-30`，不会根据运行日期猜测年份，也不会猜测跨年。涉及办理时限时，请始终回看原通知并向来源办公室核实。
+`GET /api/notices/{notice_id}/guide` 成功时返回顶层字段 `notice`、`deadline_tasks`、`materials`、`steps`、`entry_points` 和 `statuses`。`statuses` 中的 `materials`、`steps` 和 `entry` 各自取值为 `已明确说明` 或 `未明确说明`。API 条目的 `start` 和 `end` 表示 `notice.content` 中从 0 开始的半开字符范围，`excerpt` 等于 `notice.content[start:end]`。通知编号不存在时返回 HTTP 404，`detail` 为“未找到该校园通知。”。
+
+小程序首页在配置 `campusApiBase` 后，会请求 `/api/notices?date=本地日期` 展示今日公告。未配置或请求失败时会显示对应状态。
+
+### 原文核对与冒烟检查
+
+办理时限、申请材料、办理入口和流程以学校或来源办公室发布的官方通知为准。提交前请打开 `url` 或通过输入文件和通知 `id` 回查原文，核对材料、步骤、地点、链接和截止时间。遇到 `未明确说明` 或待确认事项时，请向来源办公室核实。

-截止任务测试与正式命令行入口冒烟检查：
+```bash
+python3 -m pip install -r server/requirements-dev.txt
+python3 -m pytest -q smart_campus_assistant/notice_digest server/tests/test_notice_application_guide.py
+python3 scripts/smoke_campus_application_guide.py
+python3 scripts/smoke_campus_deadline_tasks.py
+python3 scripts/smoke_campus_notice_digest.py
+```
+
+旧通知简报筛选测试仍可单独运行。

 ```bash
-python -m pytest -q smart_campus_assistant/notice_digest
-python scripts/smoke_campus_deadline_tasks.py
+python3 -m pytest -q smart_campus_assistant/notice_digest/test_digest.py
 ```

-本功能的完整源码差异、既有测试完整性核对，以及正式 CLI 的命令、退出码和完整输出，见[第二轮审阅证据](review-evidence/deadline-tasks-round2/README.md)。
+截止任务的源码差异、测试核对和 CLI 运行记录见文档。[第二轮审阅证据](review-evidence/deadline-tasks-round2/README.md)

 ## 使用考试复习计划

diff --git a/examples/application_guide/notices.json b/examples/application_guide/notices.json
new file mode 100644
index 0000000..de962f3
--- /dev/null
+++ b/examples/application_guide/notices.json
@@ -0,0 +1,30 @@
+{
+  "notices": [
+    {
+      "id": "guide-scholarship",
+      "title": "关于冬季学习奖助申请的通知",
+      "content": "冬季学习奖助面向符合条件的在校学生。\n申请材料：\n1. 奖助申请表\n2. 在读证明\n办理步骤：\n1. 登录学生资助平台填写奖助申请表。\n2. 上传在读证明并提交申请。\n3. 携原件到资助窗口核验。\n办理入口：https://example.invalid/forms/student-support\n办理地点：学生服务大厅二层资助窗口。\n申请截止时间为2026年12月29日17:00。",
+      "tag": "学生资助",
+      "published_at": "2026-12-23",
+      "source": "学生资助事务办公室",
+      "url": "https://example.invalid/notices/student-support"
+    },
+    {
+      "id": "guide-event",
+      "title": "关于校园摄影工作坊报名的通知",
+      "content": "校园摄影工作坊按场次开放报名。\n办理步骤：\n1. 选择参加场次。\n2. 确认报名信息。\n报名截止日期为2026年12月27日。",
+      "tag": "校园活动",
+      "published_at": "2026-12-23",
+      "source": "校园活动服务中心",
+      "url": "https://example.invalid/notices/photo-workshop"
+    },
+    {
+      "id": "guide-general",
+      "title": "关于东区阅览室恢复开放的公告",
+      "content": "东区阅览室将于2026年12月26日恢复开放。开放时间为每日8:00至21:00。",
+      "tag": "图书馆",
+      "published_at": "2026-12-23",
+      "source": "图书馆服务台"
+    }
+  ]
+}
diff --git a/scripts/smoke_campus_application_guide.py b/scripts/smoke_campus_application_guide.py
new file mode 100644
index 0000000..19046c9
--- /dev/null
+++ b/scripts/smoke_campus_application_guide.py
@@ -0,0 +1,273 @@
+#!/usr/bin/env python3
+"""通过正式 CLI 验证校园通知办事指南及其原文溯源。"""
+
+from __future__ import annotations
+
+import hashlib
+import os
+import re
+import shlex
+import shutil
+import subprocess
+import sys
+import tempfile
+from datetime import date
+from pathlib import Path
+from typing import TYPE_CHECKING
+
+if TYPE_CHECKING:
+    from smart_campus_assistant.notice_digest import Notice
+
+
+ROOT = Path(__file__).resolve().parents[1]
+EXAMPLE = ROOT / "examples" / "application_guide" / "notices.json"
+TARGET_DATE = date(2026, 12, 23)
+SECTION_LABELS = ("申请材料", "办理步骤", "办理入口", "截止事项")
+
+
+def require(condition: bool, message: str) -> None:
+    if not condition:
+        raise RuntimeError(message)
+
+
+def require_text(output: str, expected: str, label: str) -> None:
+    require(expected in output, f"{label}缺少预期内容：{expected}\n{output}")
+
+
+def run_cli(source: Path, output_format: str) -> str:
+    command = [
+        sys.executable,
+        "-m",
+        "smart_campus_assistant.notice_digest",
+        "--guide",
+        "--file",
+        str(source),
+        "--date",
+        TARGET_DATE.isoformat(),
+        "--format",
+        output_format,
+    ]
+    process = subprocess.run(
+        command,
+        cwd=ROOT,
+        env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
+        capture_output=True,
+        text=True,
+        encoding="utf-8",
+        timeout=20,
+        check=False,
+    )
+    require(
+        process.returncode == 0,
+        f"正式 CLI 运行失败：{shlex.join(command)}\n"
+        f"退出码：{process.returncode}\n{process.stdout}{process.stderr}",
+    )
+    return process.stdout
+
+
+def split_guides(output: str, notices: list[Notice], label: str) -> dict[str, str]:
+    boundaries: list[tuple[Notice, int]] = []
+    for notice in notices:
+        heading = re.search(
+            r"(?m)^(?:#{1,6}[ \t]+)?(?:\d+\.[ \t]+)?(?:标题：)?"
+            + re.escape(notice.title)
+            + r"[ \t]*$",
+            output,
+        )
+        require(heading is not None, f"{label}缺少独立通知标题：{notice.title}\n{output}")
+        boundaries.append((notice, heading.start()))
+    require(
+        [position for _, position in boundaries] == sorted(position for _, position in boundaries),
+        f"{label}未保留输入通知顺序。\n{output}",
+    )
+    guides: dict[str, str] = {}
+    for index, (notice, start) in enumerate(boundaries):
+        end = boundaries[index + 1][1] if index + 1 < len(boundaries) else len(output)
+        block = output[start:end]
+        require_text(block, notice.id, f"{label}独立指南")
+        require_text(block, notice.source, f"{label}独立指南来源")
+        if notice.url:
+            require_text(block, notice.url, f"{label}独立指南原文链接")
+        for other in notices:
+            if other.id != notice.id:
+                require(
+                    other.id not in block and other.title not in block,
+                    f"{label}指南混入其他通知：{notice.id}\n{block}",
+                )
+        guides[notice.id] = block
+    return guides
+
+
+def split_sections(guide: str, label: str) -> dict[str, str]:
+    headings = list(
+        re.finditer(
+            r"(?m)^(?:#{1,6}[ \t]+)?(申请材料|办理步骤|办理入口|截止事项)[ \t]*$",
+            guide,
+        )
+    )
+    require(
+        [heading.group(1) for heading in headings] == list(SECTION_LABELS),
+        f"{label}没有分别列出材料、步骤、入口和截止事项。\n{guide}",
+    )
+    sections: dict[str, str] = {}
+    for index, heading in enumerate(headings):
+        end = headings[index + 1].start() if index + 1 < len(headings) else len(guide)
+        sections[heading.group(1)] = guide[heading.start() : end]
+    return sections
+
+
+def require_items(section: str, expected: list[str], label: str, *, markdown: bool) -> None:
+    if markdown:
+        items = re.findall(r"(?m)^- \[ \] (.+)$", section)
+    else:
+        numbered = re.findall(r"(?m)^[ \t]*(\d+)\.[ \t]+(.+)$", section)
+        require(
+            [number for number, _ in numbered] == list(map(str, range(1, len(expected) + 1))),
+            f"{label}条目编号不连续。\n{section}",
+        )
+        items = [item for _, item in numbered]
+    require(items == expected, f"{label}条目未按原文顺序输出。\n{section}")
+
+
+def require_evidence(guide: str, notice: Notice, label: str) -> int:
+    evidence = re.findall(
+        r"(?m)^[ \t]*(?:- )?原文片段：(.*)\n"
+        r"[ \t]*(?:- )?定位：通知 ID：([^；\n]+)；"
+        r"正文第 (\d+)-(\d+) 个字符（从 1 开始，含首尾）[ \t]*$",
+        guide,
+    )
+    require(
+        len(evidence) == guide.count("原文片段：") == guide.count("定位："),
+        f"{label}提取条目没有逐项附上可核验原文和字符定位。\n{guide}",
+    )
+    for excerpt, notice_id, start_text, end_text in evidence:
+        start, end = int(start_text), int(end_text)
+        require(notice_id == notice.id, f"{label}字符定位指向其他通知：{notice_id}")
+        require(
+            1 <= start <= end <= len(notice.content),
+            f"{label}字符定位超出正文范围：{start}-{end}",
+        )
+        require(
+            excerpt == notice.content[start - 1 : end],
+            f"{label}原文片段与字符定位不一致：{start}-{end}\n{excerpt}",
+        )
+    return len(evidence)
+
+
+def verify_output(output: str, notices: list[Notice], output_format: str) -> None:
+    label = f"{output_format} 办事指南"
+    markdown = output_format == "markdown"
+    if markdown:
+        require(re.search(r"(?m)^#{1,6} ", output) is not None, "Markdown 缺少标题结构。")
+        output = re.sub(r"\\([\\`*_{}\[\]<>#!|])", r"\1", output)
+    guides = split_guides(output, notices, label)
+    sections = {
+        notice.id: split_sections(guides[notice.id], f"{label} {notice.id}")
+        for notice in notices
+    }
+
+    complete = sections["guide-scholarship"]
+    require_items(
+        complete["申请材料"], ["奖助申请表", "在读证明"], f"{label}完整材料", markdown=markdown
+    )
+    require_items(
+        complete["办理步骤"],
+        [
+            "登录学生资助平台填写奖助申请表",
+            "上传在读证明并提交申请",
+            "携原件到资助窗口核验",
+        ],
+        f"{label}完整步骤",
+        markdown=markdown,
+    )
+    require_text(
+        complete["办理入口"],
+        "https://example.invalid/forms/student-support",
+        f"{label}线上入口",
+    )
+    require_text(complete["办理入口"], "学生服务大厅二层资助窗口", f"{label}线下入口")
+    require(
+        "https://example.invalid/notices/student-support" not in complete["办理入口"],
+        f"{label}将通知原文链接列为办理入口。\n{complete['办理入口']}",
+    )
+    require_text(complete["截止事项"], "2026-12-29 17:00", f"{label}明确截止时间")
+    require("未明确说明" not in guides["guide-scholarship"], f"{label}完整指南出现缺项。")
+
+    partial = sections["guide-event"]
+    require_items(
+        partial["办理步骤"],
+        ["选择参加场次", "确认报名信息"],
+        f"{label}部分指南步骤",
+        markdown=markdown,
+    )
+    require_text(partial["申请材料"], "申请材料：未明确说明", f"{label}缺少材料")
+    require_text(partial["办理入口"], "办理入口：未明确说明", f"{label}缺少入口")
+    require_text(
+        partial["截止事项"],
+        "2026-12-27（未注明具体时间）",
+        f"{label}仅日期的截止事项",
+    )
+
+    general = sections["guide-general"]
+    for field in SECTION_LABELS[:3]:
+        require_text(general[field], f"{field}：未明确说明", f"{label}一般公告缺项")
+    require_text(general["截止事项"], "截止事项：未明确说明", f"{label}一般公告截止状态")
+    require_text(
+        general["截止事项"],
+        "未识别到明确截止日期",
+        f"{label}一般公告截止说明",
+    )
+    general_sections = "\n".join(general.values())
+    require(
+        re.search(r"(?m)^[ \t]*(?:[-*+] \[[ xX]\]|\d+[.)])[ \t]+", general_sections) is None,
+        f"{label}普通公告被渲染成待办。\n{general_sections}",
+    )
+    require(
+        re.search(r"截止时间：[^\n]*2026(?:-|年)12(?:-|月)26", general["截止事项"]) is None,
+        f"{label}将阅览室开放日期作为截止日期。\n{general['截止事项']}",
+    )
+
+    expected_counts = {"guide-scholarship": 8, "guide-event": 3, "guide-general": 1}
+    for notice in notices:
+        count = require_evidence(guides[notice.id], notice, f"{label} {notice.id}")
+        require(
+            count == expected_counts[notice.id],
+            f"{label}提取内容或原文证据条目数量不符：{notice.id}，实际 {count}。",
+        )
+
+
+def main() -> None:
+    if str(ROOT) not in sys.path:
+        sys.path.insert(0, str(ROOT))
+    from smart_campus_assistant.notice_digest import load_notices
+
+    require(EXAMPLE.is_file(), f"缺少脱敏示例：{EXAMPLE}")
+    original_digest = hashlib.sha256(EXAMPLE.read_bytes()).digest()
+    with tempfile.TemporaryDirectory(prefix="campus application guide ") as temporary:
+        source = Path(temporary) / "notice source with spaces.json"
+        shutil.copyfile(EXAMPLE, source)
+        require(" " in str(source), "冒烟输入路径没有包含空格。")
+        notices = load_notices(source)
+        require(
+            [notice.id for notice in notices] == ["guide-scholarship", "guide-event", "guide-general"],
+            "脱敏示例缺少完整、部分及一般公告三类通知。",
+        )
+        require(
+            all(notice.published_at == TARGET_DATE for notice in notices),
+            "示例通知发布日期与固定冒烟日期不一致。",
+        )
+        for output_format in ("terminal", "markdown"):
+            verify_output(run_cli(source, output_format), notices, output_format)
+        require(
+            hashlib.sha256(source.read_bytes()).digest() == original_digest,
+            "办事指南 CLI 改写了临时输入文件。",
+        )
+        require(
+            hashlib.sha256(EXAMPLE.read_bytes()).digest() == original_digest,
+            "办事指南冒烟改写了仓库脱敏示例。",
+        )
+    print("校园通知办事指南 CLI 冒烟通过：双格式、完整与缺项指南、原文字符定位及输入文件完整性。")
+
+
+if __name__ == "__main__":
+    main()
diff --git a/server/main.py b/server/main.py
index 6145f95..a8dc62b 100644
--- a/server/main.py
+++ b/server/main.py
@@ -13,7 +13,13 @@ from pydantic import ValidationError
 from smart_campus_assistant import study_sessions
 from smart_campus_assistant.exam_countdown import upcoming_exams
 from smart_campus_assistant.exam_schedule import filter_by_date
-from smart_campus_assistant.notice_digest import filter_notices, load_notices, notice_to_dict
+from smart_campus_assistant.notice_digest import (
+    application_guide_to_dict,
+    extract_application_guide,
+    filter_notices,
+    load_notices,
+    notice_to_dict,
+)

 from . import (
     assignment_focus,
@@ -120,6 +126,13 @@ def create_app(db_path=None, provider=None, clock=None):
             "items": [notice_to_dict(notice) for notice in selected],
         }

+    @application.get("/api/notices/{notice_id}/guide")
+    def notice_application_guide(notice_id: str):
+        notice = next((notice for notice in load_notices() if notice.id == notice_id), None)
+        if notice is None:
+            raise HTTPException(404, detail="未找到该校园通知。")
+        return application_guide_to_dict(extract_application_guide(notice))
+
     @application.get("/api/campus-events")
     def campus_event_list(
         student_id: str = Query(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$"),
diff --git a/server/tests/test_notice_application_guide.py b/server/tests/test_notice_application_guide.py
new file mode 100644
index 0000000..21995ff
--- /dev/null
+++ b/server/tests/test_notice_application_guide.py
@@ -0,0 +1,103 @@
+from datetime import date
+
+from smart_campus_assistant.notice_digest import Notice
+
+
+def test_notice_application_guide_returns_provenance_and_reconstructible_excerpts(
+    client, monkeypatch
+):
+    notice = Notice(
+        id="guide-api",
+        title="学生资助申请安排",
+        content=(
+            "申请材料：\n"
+            "1. 申请表\n"
+            "2. 在读证明\n"
+            "办理步骤：\n"
+            "1. 登录平台填写申请表\n"
+            "2. 上传材料并提交申请\n"
+            "办理入口：https://example.invalid/apply。\n"
+            "办理地点：学生服务大厅资助窗口。\n"
+            "网上申请截止时间为2026年12月28日17:00。\n"
+            "纸质材料提交截止日期为2026年12月29日。"
+        ),
+        published_at=date(2026, 12, 20),
+        tag="学生资助",
+        source="学生资助事务办公室",
+        url="https://example.invalid/notices/guide-api",
+    )
+    monkeypatch.setattr("server.main.load_notices", lambda: [notice])
+
+    response = client.get(f"/api/notices/{notice.id}/guide")
+
+    assert response.status_code == 200
+    payload = response.json()
+    assert payload["notice"] == {
+        "id": notice.id,
+        "title": notice.title,
+        "content": notice.content,
+        "published_at": notice.published_at.isoformat(),
+        "tag": notice.tag,
+        "source": notice.source,
+        "url": notice.url,
+    }
+    assert payload["statuses"] == {
+        "materials": "已明确说明",
+        "steps": "已明确说明",
+        "entry": "已明确说明",
+    }
+    assert [item["text"] for item in payload["materials"]] == ["申请表", "在读证明"]
+    assert [item["text"] for item in payload["steps"]] == [
+        "登录平台填写申请表",
+        "上传材料并提交申请",
+    ]
+    assert [(item["kind"], item["value"]) for item in payload["entry_points"]] == [
+        ("link", "https://example.invalid/apply"),
+        ("location", "学生服务大厅资助窗口"),
+    ]
+
+    assert [task["deadline"] for task in payload["deadline_tasks"]] == [
+        "2026-12-28 17:00",
+        "2026-12-29",
+    ]
+    for section in ("materials", "steps", "entry_points", "deadline_tasks"):
+        for item in payload[section]:
+            assert 0 <= item["start"] < item["end"] <= len(notice.content)
+            assert item["excerpt"] == notice.content[item["start"] : item["end"]]
+
+
+def test_notice_application_guide_reports_missing_sections_without_notice_metadata(
+    client, monkeypatch
+):
+    notice = Notice(
+        id="guide-sparse",
+        title="阅览室开放公告",
+        content="东区阅览室将于2026年12月26日恢复开放。",
+        published_at=date(2026, 12, 20),
+    )
+    monkeypatch.setattr("server.main.load_notices", lambda: [notice])
+
+    response = client.get(f"/api/notices/{notice.id}/guide")
+
+    assert response.status_code == 200
+    payload = response.json()
+    assert payload["notice"] == {
+        "id": notice.id,
+        "title": notice.title,
+        "content": notice.content,
+        "published_at": notice.published_at.isoformat(),
+    }
+    assert payload["materials"] == payload["steps"] == payload["entry_points"] == []
+    assert [task["deadline"] for task in payload["deadline_tasks"]] == [None]
+    assert payload["statuses"] == {
+        "materials": "未明确说明",
+        "steps": "未明确说明",
+        "entry": "未明确说明",
+    }
+
+
+def test_notice_application_guide_returns_chinese_not_found_error(client):
+    response = client.get("/api/notices/does-not-exist/guide")
+
+    assert response.status_code == 404
+    assert response.json() == {"detail": "未找到该校园通知。"}
diff --git a/smart_campus_assistant/notice_digest/__init__.py b/smart_campus_assistant/notice_digest/__init__.py
index 42aaca7..cad7992 100644
--- a/smart_campus_assistant/notice_digest/__init__.py
+++ b/smart_campus_assistant/notice_digest/__init__.py
@@ -1,12 +1,28 @@
-"""Filter campus notices by publication date and keywords."""
+"""Filter campus notices and prepare traceable deadline tasks and guides."""

+from .application_guide import (
+    ApplicationGuide,
+    EntryPoint,
+    GuideItem,
+    application_guide_to_dict,
+    extract_application_guide,
+    extract_application_guides,
+    format_application_guides,
+)
 from .digest import Notice, filter_notices, format_notices, load_notices, notice_to_dict
 from .deadlines import extract_deadline_tasks, format_deadline_tasks

 __all__ = [
+    "ApplicationGuide",
+    "EntryPoint",
+    "GuideItem",
     "Notice",
+    "application_guide_to_dict",
+    "extract_application_guide",
+    "extract_application_guides",
     "extract_deadline_tasks",
     "filter_notices",
+    "format_application_guides",
     "format_deadline_tasks",
     "format_notices",
     "load_notices",
diff --git a/smart_campus_assistant/notice_digest/__main__.py b/smart_campus_assistant/notice_digest/__main__.py
index ff1248e..160a17e 100644
--- a/smart_campus_assistant/notice_digest/__main__.py
+++ b/smart_campus_assistant/notice_digest/__main__.py
@@ -7,34 +7,55 @@ import json
 from datetime import date
 from pathlib import Path

+from .application_guide import extract_application_guides, format_application_guides
 from .deadlines import extract_deadline_tasks, format_deadline_tasks
 from .digest import DEFAULT_NOTICE_PATH, filter_notices, format_notices, load_notices


+class _ChineseHelpFormatter(argparse.HelpFormatter):
+    def add_usage(self, usage, actions, groups, prefix=None):
+        super().add_usage(usage, actions, groups, prefix="用法：")
+
+
 def main() -> None:
-    parser = argparse.ArgumentParser(description="按日期和关键词筛选校园通知")
-    parser.add_argument(
+    parser = argparse.ArgumentParser(
+        prog="python -m smart_campus_assistant.notice_digest",
+        description="按发布日期和关键词筛选校园通知，可生成截止事项清单或办事指南。",
+        formatter_class=_ChineseHelpFormatter,
+        add_help=False,
+    )
+    options = parser.add_argument_group("选项")
+    options.add_argument("-h", "--help", action="help", help="显示帮助并退出")
+    options.add_argument(
         "--file",
         type=Path,
-        help="可选的通知 JSON 文件；省略时读取仓库共享通知来源",
+        metavar="通知文件",
+        help="通知 JSON 文件，默认读取仓库共享通知来源",
     )
-    parser.add_argument(
+    options.add_argument(
         "--keyword",
         action="append",
         default=[],
-        help="标题或正文包含的关键词；可重复指定，多个关键词按 OR 匹配",
+        metavar="关键词",
+        help="可重复指定，标题或正文包含任一关键词即可匹配",
     )
-    parser.add_argument("--date", help="通知发布日期（YYYY-MM-DD），默认今天")
-    parser.add_argument(
+    options.add_argument("--date", metavar="YYYY-MM-DD", help="通知发布日期，默认今天")
+    modes = options.add_mutually_exclusive_group()
+    modes.add_argument(
         "--tasks",
         action="store_true",
         help="从筛选后的校园通知中提取截止待办",
     )
-    parser.add_argument(
+    modes.add_argument(
+        "--guide",
+        action="store_true",
+        help="整理筛选后通知中的材料、办理步骤、办理入口及截止事项，并标注原文来源",
+    )
+    options.add_argument(
         "--format",
         choices=("terminal", "markdown"),
         default="terminal",
-        help="截止待办输出格式：terminal（终端，默认）或 markdown（Markdown）",
+        help="截止待办或办事指南的输出格式，可选 terminal（终端，默认）和 markdown（Markdown）",
     )
     args = parser.parse_args()

@@ -57,23 +78,23 @@ def main() -> None:
         parser.error(str(error))

     selected = filter_notices(notices, args.keyword, target_date)
-    if args.tasks:
-        source = args.file if args.file is not None else DEFAULT_NOTICE_PATH
-        try:
-            source_label = str(source.relative_to(Path.cwd()))
-        except ValueError:
-            source_label = str(source)
-        tasks = extract_deadline_tasks(selected)
-        print(
-            format_deadline_tasks(
-                tasks,
-                target_date,
-                source=source_label,
-                markdown=args.format == "markdown",
-            )
-        )
-    else:
+    if not (args.tasks or args.guide):
         print(format_notices(selected, target_date))
+        return
+
+    source = args.file if args.file is not None else DEFAULT_NOTICE_PATH
+    try:
+        source_label = str(source.relative_to(Path.cwd()))
+    except ValueError:
+        source_label = str(source)
+    markdown = args.format == "markdown"
+    if args.guide:
+        guides = extract_application_guides(selected)
+        output = format_application_guides(guides, target_date, source=source_label, markdown=markdown)
+    else:
+        tasks = extract_deadline_tasks(selected)
+        output = format_deadline_tasks(tasks, target_date, source=source_label, markdown=markdown)
+    print(output)


 if __name__ == "__main__":
diff --git a/smart_campus_assistant/notice_digest/application_guide.py b/smart_campus_assistant/notice_digest/application_guide.py
new file mode 100644
index 0000000..a6b6be8
--- /dev/null
+++ b/smart_campus_assistant/notice_digest/application_guide.py
@@ -0,0 +1,537 @@
+"""Extract and render explicit application guidance from campus notices.
+
+The extractor is deliberately conservative.  Materials and steps are read only
+from numbered lists under their corresponding headings, while entry points are
+read from explicit application or processing labels.
+"""
+
+from __future__ import annotations
+
+import re
+from collections.abc import Iterable
+from dataclasses import dataclass
+from datetime import date
+
+from .deadlines import DeadlineTask, _markdown_text, extract_deadline_tasks
+from .digest import Notice, notice_to_dict
+
+
+@dataclass(frozen=True)
+class GuideItem:
+    text: str
+    excerpt: str
+    start: int
+    end: int
+
+
+@dataclass(frozen=True)
+class EntryPoint:
+    kind: str
+    value: str
+    excerpt: str
+    start: int
+    end: int
+
+
+@dataclass(frozen=True)
+class ApplicationGuide:
+    notice: Notice
+    deadline_tasks: tuple[DeadlineTask, ...]
+    materials: tuple[GuideItem, ...]
+    steps: tuple[GuideItem, ...]
+    entry_points: tuple[EntryPoint, ...]
+
+    @property
+    def links(self) -> tuple[EntryPoint, ...]:
+        return tuple(item for item in self.entry_points if item.kind == "link")
+
+    @property
+    def locations(self) -> tuple[EntryPoint, ...]:
+        return tuple(item for item in self.entry_points if item.kind == "location")
+
+    @property
+    def materials_status(self) -> str:
+        return "已明确说明" if self.materials else "未明确说明"
+
+    @property
+    def steps_status(self) -> str:
+        return "已明确说明" if self.steps else "未明确说明"
+
+    @property
+    def entry_status(self) -> str:
+        return "已明确说明" if self.entry_points else "未明确说明"
+
+    @property
+    def statuses(self) -> dict[str, str]:
+        return {
+            "materials": self.materials_status,
+            "steps": self.steps_status,
+            "entry": self.entry_status,
+        }
+
+
+_MATERIAL_HEADINGS = (
+    "申请材料",
+    "所需材料",
+    "申请材料清单",
+    "提交材料",
+    "申报材料",
+    "报送材料",
+    "材料清单",
+)
+_STEP_HEADINGS = (
+    "办理步骤",
+    "办理流程",
+    "办理程序",
+    "申请步骤",
+    "申请流程",
+    "申请程序",
+    "申报流程",
+    "报名步骤",
+    "报名流程",
+)
+_CATEGORY_NAMES = tuple(
+    sorted(_MATERIAL_HEADINGS + _STEP_HEADINGS, key=len, reverse=True)
+)
+_CATEGORY_PATTERN = "|".join(re.escape(name) for name in _CATEGORY_NAMES)
+_HEADING_RE = re.compile(
+    rf"^\s*(?:#{{1,6}}\s*)?(?:(?:[一二三四五六七八九十百]+[、.．]\s*)|"
+    rf"(?:\d{{1,3}}[.)、．]\s*(?=(?:{_CATEGORY_PATTERN})\s*[：:])))?"
+    rf"(?P<name>{_CATEGORY_PATTERN})(?=\s*(?:[：:]|$))"
+    rf"(?:\s*[：:])?(?P<rest>.*)$"
+)
+_INLINE_CATEGORY_RE = re.compile(rf"(?P<name>{_CATEGORY_PATTERN})\s*[：:]")
+_GENERIC_HEADING_WORDS = re.compile(
+    r"(?:注意事项|资格条件|申请条件|报名条件|受理条件|面向对象|申请对象|报名对象|申请要求|办理要求|工作安排|"
+    r"收费标准|咨询方式|联系方式|附件|其他说明|结果公示|公示|报名须知|申请须知)"
+)
+
+_MARKER = r"(?:\d{1,3}\s*[.．、)）]|[（(]\s*\d{1,3}\s*[）)]|[一二三四五六七八九十百]+\s*[、.]|[（(]\s*[一二三四五六七八九十百]+\s*[）)])"
+_MARKER_RE = re.compile(rf"(?P<marker>{_MARKER})")
+_TRAILING_PUNCT = " \t\r\n。，,；;、：:！!？?。．"
+
+
+def _line_records(content: str) -> list[tuple[int, int, str]]:
+    records: list[tuple[int, int, str]] = []
+    offset = 0
+    for line in content.splitlines(keepends=True):
+        body = line.rstrip("\r\n")
+        records.append((offset, offset + len(body), body))
+        offset += len(line)
+    if not records and content:
+        records.append((0, len(content), content))
+    return records
+
+
+def _trim_bounds(content: str, start: int, end: int) -> tuple[int, int]:
+    while start < end and content[start].isspace():
+        start += 1
+    while end > start and content[end - 1].isspace():
+        end -= 1
+    return start, end
+
+
+def _item_text(raw: str, marker_end: int) -> str:
+    value = raw[marker_end:]
+    value = value.strip()
+    value = value.rstrip(_TRAILING_PUNCT).rstrip()
+    return value
+
+
+def _numbered_items(content: str, start: int, text: str) -> list[GuideItem]:
+    if not text.strip():
+        return []
+    matches = list(_MARKER_RE.finditer(text))
+    if not matches or matches[0].start() > len(text) - len(text.lstrip()):
+        return []
+    accepted = [matches[0]]
+    for match in matches[1:]:
+        prefix = text[accepted[-1].end() : match.start()]
+        if prefix.strip(" \t") and not re.search(r"[；;。.!！?？、,，]\s*$", prefix):
+            continue
+        accepted.append(match)
+
+    items: list[GuideItem] = []
+    for index, marker in enumerate(accepted):
+        local_start = marker.start()
+        local_end = accepted[index + 1].start() if index + 1 < len(accepted) else len(text)
+        abs_start, abs_end = _trim_bounds(content, start + local_start, start + local_end)
+        marker_end = start + marker.end()
+        item_text = _item_text(content[abs_start:abs_end], marker_end - abs_start)
+        if not item_text or _DEFERRED_ITEM.search(item_text):
+            continue
+        items.append(GuideItem(item_text, content[abs_start:abs_end], abs_start, abs_end))
+    return items
+
+
+_DEFERRED_ITEM = re.compile(
+    r"(?:另行通知|详见(?:官网|官方网站|附件|后续)|以后续(?:公告|通知)为准|"
+    r"待定|未定|尚未确定|尚未开放|未开放|无(?:（.*）|\(.*\))?$|见附件)",
+)
+
+
+def _generic_heading(line: str) -> bool:
+    value = line.strip().lstrip("#").strip()
+    numbered = re.match(
+        r"^(?:[一二三四五六七八九十百]+[、.．]\s*|[（(][一二三四五六七八九十百]+[）)]\s*)",
+        value,
+    )
+    if numbered:
+        value = value[numbered.end() :].strip()
+        if value.endswith(("：", ":")):
+            return True
+    value = value.rstrip("：:").strip()
+    return bool(_GENERIC_HEADING_WORDS.fullmatch(value))
+
+
+def _extract_sections(notice: Notice) -> tuple[tuple[GuideItem, ...], tuple[GuideItem, ...]]:
+    content = notice.content
+    records = _line_records(content)
+    materials: list[GuideItem] = []
+    steps: list[GuideItem] = []
+    active: list[GuideItem] | None = None
+    for line_start, line_end, line in records:
+        heading = _HEADING_RE.match(line)
+        if heading:
+            segments: list[tuple[str, int, int]] = [
+                (heading.group("name"), heading.start("rest"), line_end)
+            ]
+            inline = [
+                match
+                for match in _INLINE_CATEGORY_RE.finditer(line)
+                if match.start() > heading.start("name")
+                and line[match.start() - 1] in " \t；;。.!！?？"
+            ]
+            if inline:
+                segments = []
+                starts = [(heading.group("name"), heading.start("rest"))]
+                starts.extend((match.group("name"), match.end()) for match in inline)
+                for segment_index, (name, rest_start) in enumerate(starts):
+                    rest_end = (
+                        line_start + inline[segment_index].start()
+                        if segment_index < len(inline)
+                        else line_end
+                    )
+                    segments.append((name, rest_start, rest_end))
+            active = None
+            for name, rest_start, rest_end in segments:
+                target = materials if name in _MATERIAL_HEADINGS else steps
+                rest = content[line_start + rest_start : rest_end]
+                active = target if not rest.strip() or _MARKER_RE.match(rest.lstrip()) else None
+                target.extend(_numbered_items(content, line_start + rest_start, rest))
+            continue
+        if active is None:
+            continue
+        if not line.strip():
+            continue
+        if _generic_heading(line):
+            active = None
+            continue
+        leading = len(line) - len(line.lstrip())
+        numbered = line[leading:]
+        if not _MARKER_RE.match(numbered):
+            active = None
+            continue
+        active.extend(_numbered_items(content, line_start + leading, numbered))
+    return tuple(materials), tuple(steps)
+
+
+_ENTRY_LABEL_RE = re.compile(
+    r"(?P<label>办理入口|申请入口|报名链接|提交地点|办理地点|受理地点)\s*[：:]"
+)
+_ENTRY_PREFIX_EXCLUSION = re.compile(
+    r"(?:历史|往年|原有|原|旧|无需|无须|不用|不必|不需要)\s*(?:的\s*)?$"
+)
+_URL_RE = re.compile(r"https?://[^\s,，。；;！!？\)）\]】>]+", re.IGNORECASE)
+_DEFERRED = re.compile(
+    r"(?:另行通知|详见(?:官网|官方网站|附件|后续)|以后续(?:公告|通知)为准|"
+    r"待定|未定|尚未确定|尚未开放|未开放|无(?:（.*）|\(.*\))?$|见附件|暂无)"
+)
+_INACTIVE = re.compile(r"(?:旧入口|已停用|已关闭|已失效|失效|不可用|停止使用)")
+_PUBLICITY = re.compile(
+    r"(?:学校)?官网|官方网站|参考|来源|附件|资源|咨询|回顾|新闻|报道|公示|结果|原文|活动"
+)
+_ENTRY_SENTENCE_END = "。；;！!？"
+
+
+def _entry_excerpt_bounds(content: str, start: int, end: int) -> tuple[int, int]:
+    start, end = _trim_bounds(content, start, end)
+    while end > start and content[end - 1] in "。，,；;：:！!？?":
+        end -= 1
+    return start, end
+
+
+def _entry_value_end(line: str, start: int, end: int) -> int:
+    segment = line[start:end]
+    positions = [segment.find(mark) for mark in _ENTRY_SENTENCE_END]
+    positions = [position for position in positions if position >= 0]
+    if positions:
+        end = start + min(positions)
+    comma = re.search(r"[，,]\s*(?:请|需|须|务必|携带|提交|前往|到)", line[start:end])
+    if comma:
+        end = min(end, start + comma.start())
+    return end
+
+
+def _url_sentence_bounds(content: str, start: int, end: int) -> tuple[int, int]:
+    left = start
+    while left > 0 and content[left - 1] not in "\n\r。；;！!？?":
+        left -= 1
+    right = end
+    while right < len(content) and content[right] not in "\n\r。；;！!？?":
+        right += 1
+    return left, right
+
+
+def _is_application_url_context(sentence: str, value: str) -> bool:
+    context = sentence.replace(value, "<URL>", 1)
+    if _PUBLICITY.search(context):
+        return False
+    patterns = (
+        r"(?:申请|报名|申报|办理|提交|注册|填报)\s*(?:请|须|需|应)?\s*"
+        r"(?:访问|登录|进入|打开|点击|前往)\s*<URL>",
+        r"(?<![无不])(?:^|[，,:：]\s*|请|须|需|应)(?:访问|登录|进入|打开|点击|前往|通过)"
+        r"[^，,。；;！？!?]{0,20}<URL>[^。；;！？!?]{0,24}"
+        r"(?:申请|报名|申报|办理|提交|注册|填报)",
+        r"(?<![无不])(?:请|须|需|应)在\s*<URL>[^。；;！？!?]{0,24}(?:申请|报名|申报|提交|注册|填报)",
+    )
+    return any(re.search(pattern, context) for pattern in patterns)
+
+
+def _extract_entries(notice: Notice) -> tuple[EntryPoint, ...]:
+    content = notice.content
+    entries: list[EntryPoint] = []
+    records = _line_records(content)
+    for line_start, line_end, line in records:
+        labels = list(_ENTRY_LABEL_RE.finditer(line))
+        for label_index, label in enumerate(labels):
+            if _ENTRY_PREFIX_EXCLUSION.search(line[:label.start()]):
+                continue
+            value_start = label.end()
+            value_end = labels[label_index + 1].start() if label_index + 1 < len(labels) else len(line)
+            value_end = _entry_value_end(line, value_start, value_end)
+            raw = line[value_start:value_end].strip()
+            if not raw:
+                continue
+            kind = "link" if label.group("label") in {"办理入口", "申请入口", "报名链接"} else "location"
+            if _DEFERRED.search(raw) or (kind == "link" and _INACTIVE.search(raw)):
+                continue
+            if kind == "link":
+                match = _URL_RE.search(raw)
+                if not match:
+                    continue
+                value = match.group(0).rstrip("。，,；;：:！!？?）)]>")
+                if not value:
+                    continue
+            else:
+                value = raw.strip().rstrip("。，,；;：:！!？?")
+                if not value or _DEFERRED.search(value):
+                    continue
+            excerpt_start, excerpt_end = _entry_excerpt_bounds(
+                content, line_start + label.start(), line_start + value_end
+            )
+            excerpt = content[excerpt_start:excerpt_end]
+            if value not in excerpt:
+                continue
+            entries.append(EntryPoint(kind, value, excerpt, excerpt_start, excerpt_end))
+
+    for match in _URL_RE.finditer(content):
+        if any(entry.value == match.group(0).rstrip("。，,；;：:！!？?）)]>") for entry in entries):
+            continue
+        line_start, line_end = _url_sentence_bounds(content, match.start(), match.end())
+        sentence = content[line_start:line_end]
+        value = match.group(0).rstrip("。，,；;：:！!？?）)]>")
+        if _DEFERRED.search(sentence) or _INACTIVE.search(sentence):
+            continue
+        if not _is_application_url_context(sentence, value):
+            continue
+        excerpt_start, excerpt_end = _entry_excerpt_bounds(content, line_start, line_end)
+        excerpt = content[excerpt_start:excerpt_end]
+        if value in excerpt:
+            entries.append(EntryPoint("link", value, excerpt, excerpt_start, excerpt_end))
+
+    entries.sort(key=lambda item: (item.start, item.end))
+    return tuple(entries)
+
+
+def extract_application_guide(
+    notice: Notice, deadline_tasks: Iterable[DeadlineTask] | None = None
+) -> ApplicationGuide:
+    tasks = tuple(extract_deadline_tasks([notice]) if deadline_tasks is None else (
+        task for task in deadline_tasks if task.notice == notice
+    ))
+    materials, steps = _extract_sections(notice)
+    entries = _extract_entries(notice)
+    return ApplicationGuide(notice, tasks, materials, steps, entries)
+
+
+def extract_application_guides(
+    notices: Iterable[Notice], deadline_tasks: Iterable[DeadlineTask] | None = None
+) -> list[ApplicationGuide]:
+    selected_notices = list(notices)
+    if deadline_tasks is None:
+        extracted_tasks = extract_deadline_tasks(selected_notices)
+    else:
+        extracted_tasks = list(deadline_tasks)
+    return [
+        extract_application_guide(
+            notice,
+            (task for task in extracted_tasks if task.notice == notice),
+        )
+        for notice in selected_notices
+    ]
+
+
+def application_guide_to_dict(guide: ApplicationGuide) -> dict:
+    def evidence(item: GuideItem | EntryPoint) -> dict:
+        if isinstance(item, GuideItem):
+            return {"text": item.text, "excerpt": item.excerpt, "start": item.start, "end": item.end}
+        return {
+            "kind": item.kind,
+            "value": item.value,
+            "excerpt": item.excerpt,
+            "start": item.start,
+            "end": item.end,
+        }
+
+    return {
+        "notice": notice_to_dict(guide.notice),
+        "deadline_tasks": [
+            {
+                "title": task.title,
+                "deadline": task.deadline,
+                "excerpt": task.excerpt,
+                "start": task.start,
+                "end": task.end,
+            }
+            for task in guide.deadline_tasks
+        ],
+        "materials": [evidence(item) for item in guide.materials],
+        "steps": [evidence(item) for item in guide.steps],
+        "entry_points": [evidence(item) for item in guide.entry_points],
+        "statuses": guide.statuses,
+    }
+
+
+def _location(item: GuideItem | EntryPoint, notice: Notice) -> str:
+    if item.end > item.start:
+        return f"通知 ID：{notice.id}；正文第 {item.start + 1}-{item.end} 个字符（从 1 开始，含首尾）"
+    return f"通知 ID：{notice.id}；正文为空，无字符范围"
+
+
+def _provenance(notice: Notice, source: str) -> str:
+    value = "；".join(part for part in (notice.source, notice.url) if part)
+    return value or f"{source}（通知 ID：{notice.id}）"
+
+
+def _render_item_terminal(item: GuideItem | EntryPoint, notice: Notice, index: int) -> list[str]:
+    label = item.text if isinstance(item, GuideItem) else item.value
+    return [
+        f"  {index}. {label}",
+        f"     原文片段：{item.excerpt or '（正文为空）'}",
+        f"     定位：{_location(item, notice)}",
+    ]
+
+
+def _render_item_markdown(item: GuideItem | EntryPoint, notice: Notice) -> list[str]:
+    label = item.text if isinstance(item, GuideItem) else item.value
+    return [
+        f"- [ ] {_markdown_text(label)}",
+        f"  - 原文片段：{_markdown_text(item.excerpt or '（正文为空）')}",
+        f"  - 定位：{_markdown_text(_location(item, notice))}",
+    ]
+
+
+def format_application_guides(
+    guides: Iterable[ApplicationGuide],
+    target_date: date,
+    *,
+    source: str = "",
+    markdown: bool = False,
+) -> str:
+    selected = list(guides)
+    if not selected:
+        return f"{target_date.isoformat()} 没有符合条件的校园通知。"
+    sections: list[str] = []
+    for guide_index, guide in enumerate(selected, start=1):
+        notice = guide.notice
+        if markdown:
+            sections.append(f"## {_markdown_text(notice.title)}")
+            sections.append(f"- 通知 ID：{_markdown_text(notice.id)}")
+            sections.append(f"- 来源：{_markdown_text(_provenance(notice, source))}")
+            for heading, items, status in (
+                ("申请材料", guide.materials, guide.materials_status),
+                ("办理步骤", guide.steps, guide.steps_status),
+                ("办理入口", guide.entry_points, guide.entry_status),
+            ):
+                sections.append(f"### {heading}")
+                if not items:
+                    sections.append(f"{heading}：{status}")
+                    continue
+                for item_index, item in enumerate(items, start=1):
+                    sections.extend(_render_item_markdown(item, notice))
+            sections.append("### 截止事项")
+            if not any(task.deadline for task in guide.deadline_tasks):
+                sections.append("截止事项：未明确说明")
+            for task in guide.deadline_tasks:
+                if task.deadline is None:
+                    sections.append("截止时间：待确认（未识别到明确截止日期，请查看原文）")
+                    sections.append(f"原文片段：{_markdown_text(task.excerpt or '（正文为空）')}")
+                    sections.append(f"定位：{_markdown_text(_location(task, notice))}")
+                    continue
+                deadline = task.deadline
+                if len(deadline) == 10:
+                    deadline += "（未注明具体时间）"
+                sections.append(f"- [ ] {_markdown_text(task.title)}")
+                sections.append(f"  - 截止时间：{_markdown_text(deadline)}")
+                sections.append(f"  - 原文片段：{_markdown_text(task.excerpt or '（正文为空）')}")
+                sections.append(f"  - 定位：{_markdown_text(_location(task, notice))}")
+        else:
+            sections.append(f"{guide_index}. {notice.title}")
+            sections.append(f"   通知 ID：{notice.id}")
+            sections.append(f"   来源：{_provenance(notice, source)}")
+            if notice.url:
+                sections.append(f"   通知网址：{notice.url}")
+            for heading, items, status in (
+                ("申请材料", guide.materials, guide.materials_status),
+                ("办理步骤", guide.steps, guide.steps_status),
+                ("办理入口", guide.entry_points, guide.entry_status),
+            ):
+                sections.append(heading)
+                if not items:
+                    sections.append(f"  {heading}：{status}")
+                    continue
+                for item_index, item in enumerate(items, start=1):
+                    sections.extend(_render_item_terminal(item, notice, item_index))
+            sections.append("截止事项")
+            if not any(task.deadline for task in guide.deadline_tasks):
+                sections.append("  截止事项：未明确说明")
+            task_index = 0
+            for task in guide.deadline_tasks:
+                if task.deadline is None:
+                    sections.append("  截止时间：待确认（未识别到明确截止日期，请查看原文）")
+                    sections.append(f"  原文片段：{task.excerpt or '（正文为空）'}")
+                    sections.append(f"  定位：{_location(task, notice)}")
+                    continue
+                task_index += 1
+                deadline = task.deadline
+                if len(deadline) == 10:
+                    deadline += "（未注明具体时间）"
+                sections.append(f"  {task_index}. {task.title}")
+                sections.append(f"     截止时间：{deadline}")
+                sections.append(f"     原文片段：{task.excerpt or '（正文为空）'}")
+                sections.append(f"     定位：{_location(task, notice)}")
+        sections.append("")
+    sections.append("最终办理要求以官方通知为准。")
+    return "\n".join(sections).rstrip()
+
+
+__all__ = [
+    "ApplicationGuide",
+    "EntryPoint",
+    "GuideItem",
+    "application_guide_to_dict",
+    "extract_application_guide",
+    "extract_application_guides",
+    "format_application_guides",
+]
diff --git a/smart_campus_assistant/notice_digest/test_application_guide.py b/smart_campus_assistant/notice_digest/test_application_guide.py
new file mode 100644
index 0000000..6ca9938
--- /dev/null
+++ b/smart_campus_assistant/notice_digest/test_application_guide.py
@@ -0,0 +1,454 @@
+import re
+from datetime import date
+
+import pytest
+
+from smart_campus_assistant.notice_digest import Notice, format_notices
+from smart_campus_assistant.notice_digest.application_guide import (
+    extract_application_guide,
+    extract_application_guides,
+    format_application_guides,
+)
+from smart_campus_assistant.notice_digest.deadlines import (
+    extract_deadline_tasks,
+    format_deadline_tasks,
+)
+
+
+TARGET_DATE = date(2026, 12, 23)
+
+
+@pytest.fixture
+def complete_notice():
+    return Notice(
+        "scholarship-application",
+        "奖学金申请办理通知",
+        "【说明】申请表请使用本学期版本😊。\r\n"
+        "　申请材料：\r\n"
+        "  1. 申请表\r\n"
+        "  2. 在读证明\r\n"
+        "办理步骤：\r\n"
+        "  1. 登录申请平台填写信息\r\n"
+        "  2. 上传材料并确认提交\r\n"
+        "  3. 保存提交回执\r\n"
+        "办理入口：https://apply.example.invalid/scholarship?round=1。\r\n"
+        "办理地点：学生事务中心201室。\r\n"
+        "参考链接：https://example.invalid/reference。\r\n"
+        "申请截止时间为2026年12月28日17:30。\r\n"
+        "注意事项：\r\n"
+        "  1. 逾期事项请咨询受理办公室。",
+        TARGET_DATE,
+        source="学生事务办公室",
+        url="https://example.invalid/notices/scholarship",
+    )
+
+
+def _assert_original_evidence(notice, item):
+    assert isinstance(item.start, int)
+    assert isinstance(item.end, int)
+    assert 0 <= item.start < item.end <= len(notice.content)
+    assert item.excerpt == notice.content[item.start : item.end]
+    assert item.excerpt.strip()
+
+
+def test_explicit_materials_and_steps_preserve_their_original_order(complete_notice):
+    guide = extract_application_guide(complete_notice)
+
+    assert guide.notice is complete_notice
+    assert [item.text for item in guide.materials] == ["申请表", "在读证明"]
+    assert [item.text for item in guide.steps] == [
+        "登录申请平台填写信息",
+        "上传材料并确认提交",
+        "保存提交回执",
+    ]
+    assert guide.statuses == {
+        "materials": "已明确说明",
+        "steps": "已明确说明",
+        "entry": "已明确说明",
+    }
+    assert [item.start for item in guide.materials] == sorted(
+        item.start for item in guide.materials
+    )
+    assert [item.start for item in guide.steps] == sorted(
+        item.start for item in guide.steps
+    )
+    assert all("逾期事项" not in item.text for item in (*guide.materials, *guide.steps))
+
+
+def test_source_offsets_use_original_unicode_characters_and_line_endings(complete_notice):
+    guide = extract_application_guide(complete_notice)
+
+    for item in (*guide.materials, *guide.steps, *guide.entry_points):
+        _assert_original_evidence(complete_notice, item)
+    assert guide.materials[0].start > complete_notice.content.index("申请材料")
+    assert guide.materials[0].start > complete_notice.content.index("申请表")
+    assert all(item.text in item.excerpt for item in (*guide.materials, *guide.steps))
+
+
+@pytest.mark.parametrize(
+    ("materials_heading", "steps_heading", "first_marker", "second_marker"),
+    [
+        ("申请材料", "办理步骤", "1. ", "2. "),
+        ("所需材料", "办理流程", "（一）", "（二）"),
+    ],
+)
+def test_heading_scoped_numbered_lists_support_common_notice_formats(
+    materials_heading, steps_heading, first_marker, second_marker
+):
+    notice = Notice(
+        "list-formats",
+        "场地申请",
+        f"{materials_heading}：\n"
+        f"{first_marker}场地申请表\n"
+        f"{second_marker}活动方案\n"
+        f"{steps_heading}：\n"
+        f"{first_marker}提交场地申请\n"
+        f"{second_marker}查阅审核结果\n",
+        TARGET_DATE,
+    )
+
+    guide = extract_application_guide(notice)
+
+    assert [item.text for item in guide.materials] == ["场地申请表", "活动方案"]
+    assert [item.text for item in guide.steps] == ["提交场地申请", "查阅审核结果"]
+    for item in (*guide.materials, *guide.steps):
+        _assert_original_evidence(notice, item)
+
+
+def test_inline_numbered_sections_keep_distinct_original_spans():
+    notice = Notice(
+        "inline-list",
+        "课程实践申请",
+        "申请材料：1、实践申请表；2、在读证明。\n"
+        "办理步骤：1、填写表单；2、提交审核。",
+        TARGET_DATE,
+    )
+
+    guide = extract_application_guide(notice)
+
+    assert [item.text for item in guide.materials] == ["实践申请表", "在读证明"]
+    assert [item.text for item in guide.steps] == ["填写表单", "提交审核"]
+    for items in (guide.materials, guide.steps):
+        for item in items:
+            _assert_original_evidence(notice, item)
+            assert item.text in item.excerpt
+        assert items[0].end <= items[1].start
+
+
+def test_inline_numbered_sections_continue_on_following_lines():
+    notice = Notice(
+        "mixed-list",
+        "课程实践申请",
+        "申请材料：1. 实践申请表\n"
+        "2. 在读证明\n"
+        "办理步骤：1. 填写表单\n"
+        "2. 提交审核。",
+        TARGET_DATE,
+    )
+
+    guide = extract_application_guide(notice)
+
+    assert [item.text for item in guide.materials] == ["实践申请表", "在读证明"]
+    assert [item.text for item in guide.steps] == ["填写表单", "提交审核"]
+    for items in (guide.materials, guide.steps):
+        for item in items:
+            _assert_original_evidence(notice, item)
+        assert items[0].end < items[1].start
+
+
+def test_numbered_qualification_section_ends_the_materials_list():
+    notice = Notice(
+        "section-boundary",
+        "助学金申请",
+        "一、申请材料\n"
+        "（1）申请表\n"
+        "二、资格条件：\n"
+        "（1）全日制在校生",
+        TARGET_DATE,
+    )
+
+    guide = extract_application_guide(notice)
+
+    assert [item.text for item in guide.materials] == ["申请表"]
+    _assert_original_evidence(notice, guide.materials[0])
+
+
+def test_numbered_audience_section_ends_the_materials_list():
+    notice = Notice(
+        "audience-boundary",
+        "助学金申请",
+        "申请材料：\n"
+        "1. 申请表\n"
+        "二、面向对象\n"
+        "1. 仅限本科生",
+        TARGET_DATE,
+    )
+
+    guide = extract_application_guide(notice)
+
+    assert [item.text for item in guide.materials] == ["申请表"]
+    assert guide.steps == ()
+    assert guide.entry_points == ()
+    _assert_original_evidence(notice, guide.materials[0])
+
+
+def test_numbered_step_named_submit_materials_stays_in_the_steps_list():
+    notice = Notice(
+        "step-named-submit-materials",
+        "奖学金申请",
+        "办理步骤：\n1. 提交材料\n2. 等待审核\n3. 领取结果",
+        TARGET_DATE,
+    )
+
+    guide = extract_application_guide(notice)
+
+    assert [item.text for item in guide.steps] == ["提交材料", "等待审核", "领取结果"]
+    assert guide.materials == ()
+
+
+def test_links_and_locations_keep_original_values_and_separate_source_url(complete_notice):
+    guide = extract_application_guide(complete_notice)
+
+    assert [(entry.kind, entry.value) for entry in guide.links] == [
+        ("link", "https://apply.example.invalid/scholarship?round=1")
+    ]
+    assert [(entry.kind, entry.value) for entry in guide.locations] == [
+        ("location", "学生事务中心201室")
+    ]
+    assert list(guide.entry_points) == [*guide.links, *guide.locations]
+    assert all(entry.value != complete_notice.url for entry in guide.entry_points)
+    for entry in guide.entry_points:
+        assert entry.value in entry.excerpt
+        _assert_original_evidence(complete_notice, entry)
+
+
+@pytest.mark.parametrize(
+    ("content", "link_values", "location_values"),
+    [
+        (
+            "申请入口：https://apply.example.invalid/forms。",
+            ["https://apply.example.invalid/forms"],
+            [],
+        ),
+        (
+            "报名链接：https://apply.example.invalid/register。",
+            ["https://apply.example.invalid/register"],
+            [],
+        ),
+        ("提交地点：教务服务大厅A区。", [], ["教务服务大厅A区"]),
+        (
+            "办理地点：学生事务中心201室。注意：请携带学生证。",
+            [],
+            ["学生事务中心201室"],
+        ),
+    ],
+)
+def test_each_kind_of_explicit_entry_is_sufficient(content, link_values, location_values):
+    notice = Notice("one-entry", "申请受理安排", content, TARGET_DATE)
+
+    guide = extract_application_guide(notice)
+
+    assert [entry.value for entry in guide.links] == link_values
+    assert [entry.value for entry in guide.locations] == location_values
+    assert guide.entry_status == "已明确说明"
+    assert guide.materials_status == "未明确说明"
+    assert guide.steps_status == "未明确说明"
+
+
+@pytest.mark.parametrize(
+    "content",
+    [
+        "历史报名链接：https://example.invalid/old。",
+        "无需登录 https://example.invalid/unused 办理。",
+        "办理地点：尚未确定。",
+    ],
+)
+def test_non_current_or_non_explicit_entry_text_is_not_an_entry_point(content):
+    notice = Notice("invalid-entry", "申请受理安排", content, TARGET_DATE)
+
+    guide = extract_application_guide(notice)
+
+    assert guide.links == ()
+    assert guide.locations == ()
+    assert guide.entry_points == ()
+    assert guide.entry_status == "未明确说明"
+
+
+@pytest.mark.parametrize("missing", ["materials", "steps", "entry"])
+def test_missing_sections_are_reported_independently(missing):
+    sections = {
+        "materials": "申请材料：\n1. 场地申请表\n",
+        "steps": "办理步骤：\n1. 提交申请并等待审核\n",
+        "entry": "办理地点：教务服务大厅A区。\n",
+    }
+    notice = Notice(
+        f"missing-{missing}",
+        "场地申请受理安排",
+        "".join(content for name, content in sections.items() if name != missing),
+        TARGET_DATE,
+    )
+
+    guide = extract_application_guide(notice)
+
+    assert bool(guide.materials) is (missing != "materials")
+    assert bool(guide.steps) is (missing != "steps")
+    assert bool(guide.entry_points) is (missing != "entry")
+    assert guide.statuses == {
+        name: "未明确说明" if name == missing else "已明确说明"
+        for name in sections
+    }
+    rendered = format_application_guides([guide], TARGET_DATE, source="notices.json")
+    assert "未明确说明" in rendered
+    assert notice.title in rendered
+
+
+@pytest.mark.parametrize(
+    "content",
+    [
+        "校园开放日于2026年12月25日举行，请关注后续通知。",
+        "开放安排：\n1. 图书馆照常开放\n2. 体育馆开放时间另行通知\n",
+        "请准备申请材料，并按照后续公布的步骤办理，入口另行通知。",
+        "申请材料：\n详细材料将另行通知。\n办理步骤：\n请留意后续公告。",
+        "申请材料：\n1. 材料清单另行通知。\n办理步骤：\n1. 以后续公告为准。",
+        "报名链接：另行通知。\n办理地点：以后续公告为准。",
+        "办理地点：无（全程线上）。\n办理地点：见附件。",
+        "申请材料：\n- 申请表\n办理步骤：\n- 填写申请表\n",
+        "活动地点：图书馆一楼。\n参考链接：https://example.invalid/library。",
+        "申请要求参考：https://example.invalid/reference。\n"
+        "申请结果公示：https://example.invalid/results。",
+        "本年度申请工作已经结束。活动回顾：https://example.invalid/report。\n"
+        "学生可申请校内岗位。新闻报道：https://example.invalid/news。",
+        "",
+    ],
+)
+def test_ordinary_notices_do_not_invent_materials_steps_or_entry_points(content):
+    notice = Notice(
+        "ordinary",
+        "校园公告",
+        content,
+        TARGET_DATE,
+        source="校务办公室",
+        url="https://example.invalid/notices/ordinary",
+    )
+
+    guides = extract_application_guides([notice])
+
+    assert len(guides) == 1
+    guide = guides[0]
+    assert guide.notice is notice
+    assert guide.materials == ()
+    assert guide.steps == ()
+    assert guide.entry_points == ()
+    assert guide.statuses == {
+        "materials": "未明确说明",
+        "steps": "未明确说明",
+        "entry": "未明确说明",
+    }
+    rendered = format_application_guides(guides, TARGET_DATE, source="notices.json")
+    assert notice.title in rendered
+    assert "未明确说明" in rendered
+    assert "None" not in rendered
+
+
+def test_guide_reuses_all_existing_deadline_tasks_without_changing_them():
+    notice = Notice(
+        "multiple-deadlines",
+        "工作坊报名和缴费",
+        "报名截止时间为2026年12月25日17:00；"
+        "缴费截止日期为2026年12月26日。\n"
+        "申请材料：\n1. 申请表\n"
+        "办理步骤：\n1. 提交申请表\n",
+        TARGET_DATE,
+    )
+    tasks = extract_deadline_tasks([notice])
+    original_tasks_output = format_deadline_tasks(tasks, TARGET_DATE, source="notices.json")
+    original_digest_output = format_notices([notice], TARGET_DATE)
+
+    guide = extract_application_guide(notice, deadline_tasks=tasks)
+    rendered = format_application_guides([guide], TARGET_DATE, source="notices.json")
+
+    assert [task.deadline for task in tasks] == ["2026-12-25 17:00", "2026-12-26"]
+    assert len(guide.deadline_tasks) == len(tasks)
+    assert all(actual is expected for actual, expected in zip(guide.deadline_tasks, tasks))
+    assert "2026-12-25 17:00" in rendered
+    assert "2026-12-26" in rendered
+    assert format_deadline_tasks(tasks, TARGET_DATE, source="notices.json") == original_tasks_output
+    assert format_notices([notice], TARGET_DATE) == original_digest_output
+
+
+def test_plural_extraction_associates_supplied_tasks_and_preserves_notice_order():
+    first = Notice("first", "课程申请", "申请截止2026-12-25。", TARGET_DATE)
+    second = Notice("second", "住宿申请", "申请截止2026-12-26。", TARGET_DATE)
+    unrelated = Notice("unrelated", "图书归还", "请于2026-12-27前归还图书。", TARGET_DATE)
+    tasks = extract_deadline_tasks([second, unrelated, first])
+
+    guides = extract_application_guides([first, second], deadline_tasks=iter(tasks))
+
+    assert [guide.notice for guide in guides] == [first, second]
+    assert len(guides[0].deadline_tasks) == 1
+    assert len(guides[1].deadline_tasks) == 1
+    assert guides[0].deadline_tasks[0] is tasks[2]
+    assert guides[1].deadline_tasks[0] is tasks[0]
+
+
+def test_default_deadline_extraction_retains_existing_missing_date_semantics():
+    notice = Notice(
+        "relative-deadline",
+        "报名提醒",
+        "请于明天前提交报名申请，具体日期以补充通知为准。",
+        TARGET_DATE,
+    )
+    existing_tasks = extract_deadline_tasks([notice])
+
+    guide = extract_application_guide(notice)
+
+    assert guide.deadline_tasks == tuple(existing_tasks)
+    assert len(guide.deadline_tasks) == 1
+    assert guide.deadline_tasks[0].deadline is None
+
+
+@pytest.mark.parametrize("markdown", [False, True])
+def test_formatted_guide_includes_source_and_original_character_locations(complete_notice, markdown):
+    guide = extract_application_guide(complete_notice)
+
+    rendered = format_application_guides(
+        [guide], TARGET_DATE, source="campus-notices.json", markdown=markdown
+    )
+
+    assert complete_notice.title in rendered
+    assert complete_notice.id in rendered
+    assert complete_notice.source in rendered
+    assert complete_notice.url in rendered
+    assert "2026-12-28 17:30" in rendered
+    assert "字符" in rendered
+    for item in (*guide.materials, *guide.steps, *guide.entry_points):
+        assert f"{item.start + 1}-{item.end}" in rendered
+    for item in (*guide.materials, *guide.steps):
+        assert item.text in rendered
+    if markdown:
+        assert re.search(r"(?m)^(?:#{1,6}\s|- \[[ x]\]\s)", rendered)
+
+
+def test_formatted_guide_falls_back_to_input_source_and_notice_id():
+    notice = Notice("local-source", "本地材料申请", "申请材料：\n1. 申请表\n", TARGET_DATE)
+
+    rendered = format_application_guides(
+        [extract_application_guide(notice)], TARGET_DATE, source="local-notices.json"
+    )
+
+    assert "local-notices.json" in rendered
+    assert notice.id in rendered
+    assert "http://" not in rendered
+    assert "https://" not in rendered
+
+
+@pytest.mark.parametrize("markdown", [False, True])
+def test_empty_input_has_an_explicit_chinese_message(markdown):
+    guides = extract_application_guides([])
+
+    rendered = format_application_guides(
+        guides, TARGET_DATE, source="notices.json", markdown=markdown
+    )
+
+    assert guides == []
+    assert rendered == "2026-12-23 没有符合条件的校园通知。"
```
