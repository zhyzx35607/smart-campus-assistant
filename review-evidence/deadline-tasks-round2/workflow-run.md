# 工作流原命令本地验证

实际执行时间（UTC）：`2026-12-23T01:51:04+00:00` 至 `2026-12-23T02:03:34+00:00`。

## 执行方式与环境

- Ubuntu 24.04.1 LTS；`Python 3.12.3`；Node `v22.23.1`；npm `10.9.8`。
- 最初直接向系统 Python 安装依赖时被 PEP 668 保护拦截；改用仓库忽略的 `.venv` 后，从第一条命令开始完整重跑。没有修改工作流、依赖版本或使用 `--break-system-packages`。
- 执行器直接读取 `.github/workflows/*.yml` 的 `run` 字符串，以 `bash --noprofile --norc -eo pipefail -c` 原样执行；仅将 `.venv/bin` 置于 `PATH` 最前端，并设置 `CI=true`、`PYTHONUTF8=1`。
- 保留每步 `working-directory` 与 `env`；`${{ github.workspace }}` 和 `${{ runner.temp }}` 分别解析为当前仓库和本次独立临时目录。没有设置外部 Chromium 路径覆盖。
- Playwright 按原命令真实安装 Chromium 141.0.7390.37（build v1194）；恢复后的旧脚本仍执行原有安装、断言和失败退出逻辑。
- GitHub `uses:` 动作（checkout、setup、缓存、上传和 Pages 部署）不属于 shell 命令；未声称在本地执行远程部署。

## 逐条结果

**全部 33/33 条 `run` 原命令通过**：backend 17 条、miniprogram 2 条、web 14 条。

完整输出见 `workflow-transcript.txt`；机器可读记录及每步输出起始行见 `workflow-results.json`。
归档时仅将控制字符转义为可见文本，保留所有输出行；JSON 同时记录原始日志 SHA-256。

| 步骤 | 工作目录 | 原命令 | 退出码 |
| --- | --- | --- | --- |
| `backend-01` | `.` | `python -m pip install -r server/requirements-dev.txt` | `0` |
| `backend-02` | `.` | `python -m ruff check server smart_campus_assistant/study_groups smart_campus_assistant/class_timetable smart_campus_assistant/exam_study_planner smart_campus_assistant/coursework_deadlines smart_campus_assistant/exam_itinerary smart_campus_assistant/exam_schedule smart_campus_assistant/course_calendar_export smart_campus_assistant/room_finder smart_campus_assistant/study_gap_planner smart_campus_assistant/assignment_planner smart_campus_assistant/assignment_board smart_campus_assistant/course_notes smart_campus_assistant/notice_digest` | `0` |
| `backend-03` | `.` | `python -m pytest -q server/tests` | `0` |
| `backend-04` | `.` | `python -m pytest -q server/tests/test_study_gap_plans.py` | `0` |
| `backend-05` | `.` | `python -m pytest -q tests/test_textbook_exchange.py` | `0` |
| `backend-06` | `.` | `python -m pytest -q smart_campus_assistant/class_timetable/test_timetable.py` | `0` |
| `backend-07` | `.` | `python -m pytest -q smart_campus_assistant/exam_itinerary/test_itinerary.py` | `0` |
| `backend-08` | `.` | `python -m pytest -q smart_campus_assistant/exam_countdown` | `0` |
| `backend-09` | `.` | `python -m pytest -q smart_campus_assistant/course_calendar_export/test_export.py` | `0` |
| `backend-10` | `.` | `python -m pytest -q smart_campus_assistant/notice_digest/test_digest.py` | `0` |
| `backend-11` | `.` | `python -m pytest -q smart_campus_assistant/notice_digest/test_deadlines.py` | `0` |
| `backend-12` | `.` | `python scripts/smoke_campus_notice_digest.py` | `0` |
| `backend-13` | `.` | `python scripts/smoke_campus_deadline_tasks.py` | `0` |
| `backend-14` | `.` | `python -m pytest -q tests/test_room_finder.py` | `0` |
| `backend-15` | `.` | `python3 scripts/smoke-room-finder.py` | `0` |
| `backend-16` | `.` | `python scripts/smoke_timetable_conflicts.py` | `0` |
| `backend-17` | `.` | `python scripts/smoke_campus_event_calendar.py` | `0` |
| `miniprogram-01` | `.` | `npm ci` | `0` |
| `miniprogram-02` | `.` | `npm run typecheck` | `0` |
| `web-01` | `.` | `python -m pip install -r server/requirements.txt` | `0` |
| `web-02` | `.` | `python -m pip install -r scripts/requirements-course-calendar-smoke.txt` | `0` |
| `web-03` | `web-h5` | `npm ci` | `0` |
| `web-04` | `web-h5` | `npm test` | `0` |
| `web-05` | `web-h5` | `PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npx playwright install chromium` | `0` |
| `web-06` | `web-h5` | `PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npm run test:browser -- e2e/study-gap-planner.spec.ts e2e/course-files.spec.ts e2e/course-notes.spec.ts e2e/grade-planner.spec.ts e2e/exam-study-planner.spec.ts e2e/campus-events.spec.ts e2e/timetable-conflicts.spec.ts e2e/class-timetable.spec.ts` | `0` |
| `web-07` | `web-h5` | `npm run build` | `0` |
| `web-08` | `.` | `bash scripts/smoke_assignment_calendar_preview.sh` | `0` |
| `web-09` | `.` | `python scripts/smoke_course_calendar_export.py` | `0` |
| `web-10` | `.` | `python scripts/smoke_timetable_calendar_export.py` | `0` |
| `web-11` | `.` | `python scripts/smoke_campus_study_calendar.py` | `0` |
| `web-12` | `web-h5` | `npm run smoke:exam-itinerary` | `0` |
| `web-13` | `web-h5` | `npm run smoke:coursework-deadlines` | `0` |
| `web-14` | `web-h5` | `npm run smoke:study-sessions` | `0` |

## 关键结果与未隐藏的告警

- 后端主测试 `214 passed`；新增截止事项单测 `37 passed`；其余工作流后端测试和 CLI 冒烟均通过。
- H5 单测 `73 passed`，主浏览器测试 `9 passed`；构建、小程序类型检查及所有既有真实浏览器冒烟均通过。
- 复习安排冒烟保留原来的 create／restart 两阶段：每阶段 `1 passed, 1 skipped`，跳过的仅是另一阶段用例；两个用例分别在对应阶段实际通过，未新增 skip 或减少断言。
- 后端输出保留 7 条已有弃用警告；H5 的 `npm ci` 输出保留 6 项依赖审计告警（1 low、1 moderate、2 high、2 critical）。这些命令均正常退出；本轮未修改锁文件或扩大范围修复既有依赖。
- Playwright 的颜色环境警告、测试服务正常清理时的 `-15` 退出信息均保留，不等于测试命令失败；最终退出码以逐步记录为准。
