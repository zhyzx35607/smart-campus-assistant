# 校园办事指南第三轮复核：实际差异与运行正文

## 复核范围与结论

- 功能基线：`291575c`；功能实现：`fcc6519`；本轮开始提交：`55a9c20`。本轮没有修改功能实现、工作流或测试。
- 下方直接展示工作流、既有 CLI、服务端、提取模块和测试的实际差异，并内嵌真实 CLI 输入与完整双格式输出，不以证据路径替代正文。
- `actual-diff.md` 另内嵌全部 10 个功能文件的完整 unified diff；`feature-diff.patch` 为同一可逆补丁。仅将空白上下文行的单个空格规范化为空行，避免复核文档引入行尾空白；内容与行号不变。新增复核文档不计入功能差异。
- 基线中 58 个已有 Python/TypeScript 测试逐文件内容与 Git blob 一致；5 份测试配置不变。没有删改断言、新增跳过或放宽测试配置。
- 本轮按 YAML 原文执行全部 35 条 `run` 命令，最终 35/35 退出码为 0；中断未伪记为测试通过。
- 所有示例为合成数据，示例外链使用 `.invalid`；secret 检查和脱敏范围见本文末尾及 `security-checks.md`。

## 一、可直接审阅的实际差异

### 工作流：只新增指南测试与冒烟，旧命令未删改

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
```

### 既有 CLI：新增互斥指南模式，保留原摘要与截止事项分支

```diff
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
```

### 服务端：共享通知来源，按通知 ID 返回指南，缺失返回中文 404

```diff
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
```

### 提取模块：连续新增行的原样节选

以下是实际 diff 中连续的 `+` 新增行，不是伪代码；新文件的全部 537 行见 `actual-diff.md` 正文。

**编号列表与原文字符区间**（`application_guide.py:144`）：

```diff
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
```

**明确标题限定，普通段落结束当前列表**（`application_guide.py:190`）：

```diff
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
```

**复用已有截止模块，按通知关联并保留输入顺序**（`application_guide.py:357`）：

```diff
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
```

### 相关测试：断言正文

下列单元测试是新增文件中的连续实际 diff 行；既有测试未修改。

**顺序、Unicode/CRLF 与切片还原**（`test_application_guide.py:46`）：

```diff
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
```

**普通段落、另行通知、参考/历史链接反例；截止对象复用；跨通知不串来源**（`test_application_guide.py:305`）：

```diff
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
```

**服务端测试完整 diff**：覆盖材料/步骤顺序、通知元信息、每条原文切片、普通公告缺项、未知 ID。

```diff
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
```

## 二、旧测试没有被削弱

- `legacy-test-preservation.json` 记录 58 个已有测试的基线 blob 与当前 blob；全部相等，修改数为 0。
- `pytest.ini`、`server/tests/conftest.py`、`web-h5/playwright.config.ts`、`web-h5/package.json`、根 `package.json` 与基线逐字节相同。
- `test_digest.py` 的前后 blob 均为 `dfdc514f363646ab57c91b9fa8eb4e0f941b99b3`；`test_deadlines.py` 均为 `d8087c0f1008da897f33eb018d70485f08d06c0d`。
- 原摘要、截止事项、服务端、前端单元测试与原浏览器测试都按工作流原命令执行，没有通过缩小测试集合取得 GREEN。

## 三、顺序、来源与保守提取核验

| 核验项 | 实际结果 |
| --- | --- |
| 材料顺序 | `guide-scholarship`：奖助申请表 → 在读证明；起点 26 → 35。 |
| 步骤顺序 | 填写奖助申请表 → 上传证明并提交 → 窗口核验；起点 49 → 69 → 85。 |
| 通知顺序 | 奖助通知 → 工作坊通知 → 阅览室公告，与输入顺序一致。 |
| 来源关联 | 每份指南保留自己的 Notice；传入顺序打乱且包含无关通知的截止任务，只取对应 Notice 的原对象。 |
| 字符定位 | API 为 0 起始右开区间；终端/Markdown 为 1 起始含首尾。每项 `excerpt == notice.content[start:end]`，含 Unicode/CRLF 用例。 |
| 普通公告 | 阅览室开放公告的材料、步骤、入口均为空并分别标注“未明确说明”；没有把开放安排改写为办理要求。 |
| 截止兜底 | 普通公告沿用旧截止模块的一条 `deadline=None` 来源提示，不是新识别的截止事项；开放日没有变成截止日。 |
| 办理入口 | 仅明确办理/申请/报名/提交语境；排除来源、参考、公示、历史、停用与待通知入口，原文网址不自动作为办理入口。 |
| 输入完整性 | 四次 CLI 运行前后输入 SHA-256 相同，均为 `90a863ebf63087809c0b51cc339336ca5be066b007cc2f05a7808c517a4eca1e`。 |

## 四、CLI 输入与真实输出正文

### 完整输入：`examples/application_guide/notices.json`

```json
{
  "notices": [
    {
      "id": "guide-scholarship",
      "title": "关于冬季学习奖助申请的通知",
      "content": "冬季学习奖助面向符合条件的在校学生。\n申请材料：\n1. 奖助申请表\n2. 在读证明\n办理步骤：\n1. 登录学生资助平台填写奖助申请表。\n2. 上传在读证明并提交申请。\n3. 携原件到资助窗口核验。\n办理入口：https://example.invalid/forms/student-support\n办理地点：学生服务大厅二层资助窗口。\n申请截止时间为2026年12月29日17:00。",
      "tag": "学生资助",
      "published_at": "2026-12-23",
      "source": "学生资助事务办公室",
      "url": "https://example.invalid/notices/student-support"
    },
    {
      "id": "guide-event",
      "title": "关于校园摄影工作坊报名的通知",
      "content": "校园摄影工作坊按场次开放报名。\n办理步骤：\n1. 选择参加场次。\n2. 确认报名信息。\n报名截止日期为2026年12月27日。",
      "tag": "校园活动",
      "published_at": "2026-12-23",
      "source": "校园活动服务中心",
      "url": "https://example.invalid/notices/photo-workshop"
    },
    {
      "id": "guide-general",
      "title": "关于东区阅览室恢复开放的公告",
      "content": "东区阅览室将于2026年12月26日恢复开放。开放时间为每日8:00至21:00。",
      "tag": "图书馆",
      "published_at": "2026-12-23",
      "source": "图书馆服务台"
    }
  ]
}
```

### 终端格式：完整命令、输出与退出码

```text
$ python -m smart_campus_assistant.notice_digest --guide --date 2026-12-23 --file examples/application_guide/notices.json --format terminal
1. 关于冬季学习奖助申请的通知
   通知 ID：guide-scholarship
   来源：学生资助事务办公室；https://example.invalid/notices/student-support
   通知网址：https://example.invalid/notices/student-support
申请材料
  1. 奖助申请表
     原文片段：1. 奖助申请表
     定位：通知 ID：guide-scholarship；正文第 26-33 个字符（从 1 开始，含首尾）
  2. 在读证明
     原文片段：2. 在读证明
     定位：通知 ID：guide-scholarship；正文第 35-41 个字符（从 1 开始，含首尾）
办理步骤
  1. 登录学生资助平台填写奖助申请表
     原文片段：1. 登录学生资助平台填写奖助申请表。
     定位：通知 ID：guide-scholarship；正文第 49-67 个字符（从 1 开始，含首尾）
  2. 上传在读证明并提交申请
     原文片段：2. 上传在读证明并提交申请。
     定位：通知 ID：guide-scholarship；正文第 69-83 个字符（从 1 开始，含首尾）
  3. 携原件到资助窗口核验
     原文片段：3. 携原件到资助窗口核验。
     定位：通知 ID：guide-scholarship；正文第 85-98 个字符（从 1 开始，含首尾）
办理入口
  1. https://example.invalid/forms/student-support
     原文片段：办理入口：https://example.invalid/forms/student-support
     定位：通知 ID：guide-scholarship；正文第 100-149 个字符（从 1 开始，含首尾）
  2. 学生服务大厅二层资助窗口
     原文片段：办理地点：学生服务大厅二层资助窗口
     定位：通知 ID：guide-scholarship；正文第 151-167 个字符（从 1 开始，含首尾）
截止事项
  1. 关于冬季学习奖助申请的通知｜申请截止时间为2026年12月29日17:00
     截止时间：2026-12-29 17:00
     原文片段：申请截止时间为2026年12月29日17:00
     定位：通知 ID：guide-scholarship；正文第 170-192 个字符（从 1 开始，含首尾）

2. 关于校园摄影工作坊报名的通知
   通知 ID：guide-event
   来源：校园活动服务中心；https://example.invalid/notices/photo-workshop
   通知网址：https://example.invalid/notices/photo-workshop
申请材料
  申请材料：未明确说明
办理步骤
  1. 选择参加场次
     原文片段：1. 选择参加场次。
     定位：通知 ID：guide-event；正文第 23-32 个字符（从 1 开始，含首尾）
  2. 确认报名信息
     原文片段：2. 确认报名信息。
     定位：通知 ID：guide-event；正文第 34-43 个字符（从 1 开始，含首尾）
办理入口
  办理入口：未明确说明
截止事项
  1. 关于校园摄影工作坊报名的通知｜报名截止日期为2026年12月27日
     截止时间：2026-12-27（未注明具体时间）
     原文片段：报名截止日期为2026年12月27日
     定位：通知 ID：guide-event；正文第 45-62 个字符（从 1 开始，含首尾）

3. 关于东区阅览室恢复开放的公告
   通知 ID：guide-general
   来源：图书馆服务台
申请材料
  申请材料：未明确说明
办理步骤
  办理步骤：未明确说明
办理入口
  办理入口：未明确说明
截止事项
  截止事项：未明确说明
  截止时间：待确认（未识别到明确截止日期，请查看原文）
  原文片段：东区阅览室将于2026年12月26日恢复开放
  定位：通知 ID：guide-general；正文第 1-22 个字符（从 1 开始，含首尾）

最终办理要求以官方通知为准。
exit_code: 0
```

### Markdown 格式：完整命令、输出与退出码

```text
$ python -m smart_campus_assistant.notice_digest --guide --date 2026-12-23 --file examples/application_guide/notices.json --format markdown
## 关于冬季学习奖助申请的通知
- 通知 ID：guide-scholarship
- 来源：学生资助事务办公室；https://example.invalid/notices/student-support
### 申请材料
- [ ] 奖助申请表
  - 原文片段：1. 奖助申请表
  - 定位：通知 ID：guide-scholarship；正文第 26-33 个字符（从 1 开始，含首尾）
- [ ] 在读证明
  - 原文片段：2. 在读证明
  - 定位：通知 ID：guide-scholarship；正文第 35-41 个字符（从 1 开始，含首尾）
### 办理步骤
- [ ] 登录学生资助平台填写奖助申请表
  - 原文片段：1. 登录学生资助平台填写奖助申请表。
  - 定位：通知 ID：guide-scholarship；正文第 49-67 个字符（从 1 开始，含首尾）
- [ ] 上传在读证明并提交申请
  - 原文片段：2. 上传在读证明并提交申请。
  - 定位：通知 ID：guide-scholarship；正文第 69-83 个字符（从 1 开始，含首尾）
- [ ] 携原件到资助窗口核验
  - 原文片段：3. 携原件到资助窗口核验。
  - 定位：通知 ID：guide-scholarship；正文第 85-98 个字符（从 1 开始，含首尾）
### 办理入口
- [ ] https://example.invalid/forms/student-support
  - 原文片段：办理入口：https://example.invalid/forms/student-support
  - 定位：通知 ID：guide-scholarship；正文第 100-149 个字符（从 1 开始，含首尾）
- [ ] 学生服务大厅二层资助窗口
  - 原文片段：办理地点：学生服务大厅二层资助窗口
  - 定位：通知 ID：guide-scholarship；正文第 151-167 个字符（从 1 开始，含首尾）
### 截止事项
- [ ] 关于冬季学习奖助申请的通知｜申请截止时间为2026年12月29日17:00
  - 截止时间：2026-12-29 17:00
  - 原文片段：申请截止时间为2026年12月29日17:00
  - 定位：通知 ID：guide-scholarship；正文第 170-192 个字符（从 1 开始，含首尾）

## 关于校园摄影工作坊报名的通知
- 通知 ID：guide-event
- 来源：校园活动服务中心；https://example.invalid/notices/photo-workshop
### 申请材料
申请材料：未明确说明
### 办理步骤
- [ ] 选择参加场次
  - 原文片段：1. 选择参加场次。
  - 定位：通知 ID：guide-event；正文第 23-32 个字符（从 1 开始，含首尾）
- [ ] 确认报名信息
  - 原文片段：2. 确认报名信息。
  - 定位：通知 ID：guide-event；正文第 34-43 个字符（从 1 开始，含首尾）
### 办理入口
办理入口：未明确说明
### 截止事项
- [ ] 关于校园摄影工作坊报名的通知｜报名截止日期为2026年12月27日
  - 截止时间：2026-12-27（未注明具体时间）
  - 原文片段：报名截止日期为2026年12月27日
  - 定位：通知 ID：guide-event；正文第 45-62 个字符（从 1 开始，含首尾）

## 关于东区阅览室恢复开放的公告
- 通知 ID：guide-general
- 来源：图书馆服务台
### 申请材料
申请材料：未明确说明
### 办理步骤
办理步骤：未明确说明
### 办理入口
办理入口：未明确说明
### 截止事项
截止事项：未明确说明
截止时间：待确认（未识别到明确截止日期，请查看原文）
原文片段：东区阅览室将于2026年12月26日恢复开放
定位：通知 ID：guide-general；正文第 1-22 个字符（从 1 开始，含首尾）

最终办理要求以官方通知为准。
exit_code: 0
```

### 无匹配与真实冒烟

```text
$ python -m smart_campus_assistant.notice_digest --guide --date 2026-12-23 --file examples/application_guide/notices.json --keyword '新生' --format terminal
2026-12-23 没有符合条件的校园通知。
exit_code: 0

$ python scripts/smoke_campus_application_guide.py
校园通知办事指南 CLI 冒烟通过：双格式、完整与缺项指南、原文字符定位及输入文件完整性。
exit_code: 0
```

## 五、全部精确工作流命令：35/35 GREEN

工作流为 `.github/workflows/ci.yml`：backend 19 条、miniprogram 2 条、web 14 条。以下命令直接读取 YAML；不是等价替代命令。

| 步骤 | 工作目录 | 原始 run 命令 | 退出码 |
| --- | --- | --- | ---: |

| backend-01 | `.` | `python -m pip install -r server/requirements-dev.txt` | 0 |

| backend-02 | `.` | `python -m ruff check server smart_campus_assistant/study_groups smart_campus_assistant/class_timetable smart_campus_assistant/exam_study_planner smart_campus_assistant/coursework_deadlines smart_campus_assistant/exam_itinerary smart_campus_assistant/exam_schedule smart_campus_assistant/course_calendar_export smart_campus_assistant/room_finder smart_campus_assistant/study_gap_planner smart_campus_assistant/assignment_planner smart_campus_assistant/assignment_board smart_campus_assistant/course_notes smart_campus_assistant/notice_digest` | 0 |

| backend-03 | `.` | `python -m pytest -q server/tests` | 0 |

| backend-04 | `.` | `python -m pytest -q server/tests/test_study_gap_plans.py` | 0 |

| backend-05 | `.` | `python -m pytest -q tests/test_textbook_exchange.py` | 0 |

| backend-06 | `.` | `python -m pytest -q smart_campus_assistant/class_timetable/test_timetable.py` | 0 |

| backend-07 | `.` | `python -m pytest -q smart_campus_assistant/exam_itinerary/test_itinerary.py` | 0 |

| backend-08 | `.` | `python -m pytest -q smart_campus_assistant/exam_countdown` | 0 |

| backend-09 | `.` | `python -m pytest -q smart_campus_assistant/course_calendar_export/test_export.py` | 0 |

| backend-10 | `.` | `python -m pytest -q smart_campus_assistant/notice_digest/test_digest.py` | 0 |

| backend-11 | `.` | `python -m pytest -q smart_campus_assistant/notice_digest/test_deadlines.py` | 0 |

| backend-12 | `.` | `python -m pytest -q smart_campus_assistant/notice_digest/test_application_guide.py` | 0 |

| backend-13 | `.` | `python scripts/smoke_campus_notice_digest.py` | 0 |

| backend-14 | `.` | `python scripts/smoke_campus_deadline_tasks.py` | 0 |

| backend-15 | `.` | `python scripts/smoke_campus_application_guide.py` | 0 |

| backend-16 | `.` | `python -m pytest -q tests/test_room_finder.py` | 0 |

| backend-17 | `.` | `python3 scripts/smoke-room-finder.py` | 0 |

| backend-18 | `.` | `python scripts/smoke_timetable_conflicts.py` | 0 |

| backend-19 | `.` | `python scripts/smoke_campus_event_calendar.py` | 0 |

| miniprogram-01 | `.` | `npm ci` | 0 |

| miniprogram-02 | `.` | `npm run typecheck` | 0 |

| web-01 | `.` | `python -m pip install -r server/requirements.txt` | 0 |

| web-02 | `.` | `python -m pip install -r scripts/requirements-course-calendar-smoke.txt` | 0 |

| web-03 | `web-h5` | `npm ci` | 0 |

| web-04 | `web-h5` | `npm test` | 0 |

| web-05 | `web-h5` | `PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npx playwright install chromium` | 0 |

| web-06 | `web-h5` | `PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npm run test:browser -- e2e/study-gap-planner.spec.ts e2e/course-files.spec.ts e2e/course-notes.spec.ts e2e/grade-planner.spec.ts e2e/exam-study-planner.spec.ts e2e/campus-events.spec.ts e2e/timetable-conflicts.spec.ts e2e/class-timetable.spec.ts` | 0 |

| web-07 | `web-h5` | `npm run build` | 0 |

| web-08 | `.` | `bash scripts/smoke_assignment_calendar_preview.sh` | 0 |

| web-09 | `.` | `python scripts/smoke_course_calendar_export.py` | 0 |

| web-10 | `.` | `python scripts/smoke_timetable_calendar_export.py` | 0 |

| web-11 | `.` | `python scripts/smoke_campus_study_calendar.py` | 0 |

| web-12 | `web-h5` | `npm run smoke:exam-itinerary` | 0 |

| web-13 | `web-h5` | `npm run smoke:coursework-deadlines` | 0 |

| web-14 | `web-h5` | `npm run smoke:study-sessions` | 0 |


- 环境：Python 3.12.3、Node v22.23.1、npm 10.9.8；依赖按工作流安装，Python 子命令使用独立虚拟环境。
- 本机 8000 已有其他任务占用，未终止该服务；仅使用项目已有的 `CAMPUS_API_PORT=53785` 与 `CAMPUS_WEB_PORT=44791`，不改工作流或 Playwright 配置。
- `runner.temp` 与 `github.workspace` 在 step 环境中展开为本机临时目录与仓库目录；原始 run 字符串、工作目录与 step 环境逐一与 YAML 核对。
- 本地执行范围为全部 `run`；checkout/setup/cache/upload/deploy 等 GitHub `uses` 步骤未冒充本地运行，也未进行 Pages 部署。
- 两次服务端长测试会话中断且无退出结果，另一次误用缺少 PyYAML 的辅助运行器提前退出；详见 `workflow-interruptions.json`。这些记录不计作通过；恢复时只跳过已有完整成功记录的命令。
- 首次 `web-04`（`npm test`）有 3 个用例触发原有 5000ms 超时，退出码为 1；保留完整失败输出后，以相同命令和原有超时配置重跑成功，没有修改测试、增加超时或缩小测试集合。表格展示每条命令最终结果，原始结果文件保留所有尝试。
- `web-14` 沿用原脚本的创建/重启两个阶段：每阶段 1 passed、1 skipped，分别运行各自场景；没有新增跳过或改动原脚本。这是命令全部成功，不是声称日志中没有既有条件跳过。
- `web-03` 的原始 `npm ci` 报告现存依赖有 6 个漏洞（1 low、1 moderate、2 high、2 critical）；依赖清单及锁文件未改，不把工作流 GREEN 或 secret 扫描等同于依赖无漏洞，也未执行范围外的自动升级。
- `workflow-results.json` 每次尝试含命令、工作目录、step 环境、UTC 时间、退出码、逐字完整输出及 SHA-256；`workflow-transcript.txt` 展示同一批结果正文，仅去除三处失败代码框空行的行尾空格，避免证据文件引入空白错误，未删改任何失败或断言信息。

## 六、脱敏与 secret 检查

- 完整 Git 历史扫描保留 1 条已核实误报：旧提交 `8d50cf7` 的 `web-h5/src/main.ts:64` 为 localStorage 固定键，不是凭据，且不在功能差异中；未隐瞒为全历史零命中。
- 本次相对 `291575c` 的新增行专项扫描与第三轮全部证据文件扫描均为退出码 0、报告 `[]`。没有禁用规则或加入忽略项。
- 历史报告副本进一步隐藏 Author/Email；第二轮报告中的同类个人元数据也已脱敏，原始临时报告不入库。
- 示例与业务输出只含合成组织/材料/地点、`.invalid` 链接；依赖安装和构建日志另有公开软件包服务 URL，已分类核验无 URL 用户名/口令或令牌。
- `security-checks.md` 附实际检查命令、退出码和安全范围；差异空白检查及功能补丁反向应用检查均通过。
