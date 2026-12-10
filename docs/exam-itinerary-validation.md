# 考试安排验证记录

验证日期为 2026-12-10 UTC。

## 真实端到端冒烟

运行 `npm --prefix web-h5 run smoke:exam-itinerary`，Playwright 1 项通过。测试使用临时 SQLite 数据库和独立 API、网页服务，验证新增、编辑、删除、按日期筛选、刷新后首页倒计时、个人日历展示与 `.ics` 下载内容，并重启 API 验证考试记录持久化。

首次运行在 `page` fixture 初始化时遇到默认 30 秒超时。测试体中的 `test.setTimeout()` 尚未执行，无法延长 fixture 初始化时间。将 Playwright 全局超时设为 90 秒后重跑通过。

## 构建和测试

- `npm --prefix web-h5 test` 通过，7 个测试文件、53 项测试。
- `npm --prefix web-h5 run build` 通过，TypeScript 检查与 Vite 生产构建完成。
- `python3 -m pytest -q server/tests` 通过，143 项测试通过，7 条已有弃用警告。
- 仓库 CI 覆盖的 `python3 -m ruff check server smart_campus_assistant/study_groups smart_campus_assistant/class_timetable smart_campus_assistant/exam_study_planner smart_campus_assistant/coursework_deadlines smart_campus_assistant/exam_itinerary smart_campus_assistant/exam_schedule smart_campus_assistant/course_calendar_export smart_campus_assistant/room_finder smart_campus_assistant/study_gap_planner smart_campus_assistant/assignment_planner` 通过。
- `git diff --check` 通过。

## 敏感信息检查

Gitleaks 扫描已跟踪文件及当前 Playwright 配置，没有发现本次改动引入的密钥。全量扫描将 `web-h5/src/main.ts` 第 54 行既有的本地存储迁移键标记为 `generic-api-key`，该字符串用于 `localStorage.getItem()`，不是凭据。单独扫描本次修改的 Playwright 配置没有发现问题。冒烟数据使用合成的学生标识和考试信息，改动中没有真实个人信息。
