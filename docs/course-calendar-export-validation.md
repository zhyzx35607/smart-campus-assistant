# 课表日历导出真实验收记录

- 验收日期：2026 年 12 月 16 日。
- 运行方式：在仓库根目录运行 `python scripts/smoke_course_calendar_export.py`。脚本启动临时 API 和真实浏览器页面，自动分配本地端口，并将数据库与下载文件放入临时目录；通过 `CAMPUS_PYTHON_EXECUTABLE` 将当前 Python 解释器传给 Playwright 启动 API。
- 实际结果：Playwright 输出 `2 passed`；API 课表 ICS 可解析并包含 39 场课程，本地导入课表 ICS 可解析并包含 58 场课程。两者均核对课程内容、开始和结束时间、上课地点及 `Asia/Shanghai` 时区。
- 校验范围：API 的 39 场课程另核对单双周、指定周次、调课/停课及每场提前 30 分钟提醒；本地 58 场课程核对课程数量、单双周、停课日期和学期边界，但未校验提醒。
- 远端 CI：基线提交 `fe45672b8f1198b5822762a585df700abb2ca8c1` 对应的 run `49644961797`（2026 年 12 月 15 日）全部成功。另一次历史失败运行的日志读取返回 HTTP 403，无法确认该次首个失败步骤或根因；下列故障为本地复现结果，不代表远端失败原因。
- 本地故障与修复：缺失的 `/favicon.ico` 请求返回 HTTP 404，触发浏览器测试的控制台错误断言；页面现显式加载项目图标并保留原有断言。另复现了不同 Python 环境导致的 API 启动失败，现由冒烟脚本传递当前解释器，确保 Playwright 启动 API 时使用同一环境。
- 故障恢复：先确认 API 健康检查可访问，并让前端 `VITE_API_BASE_URL` 指向该 API；用同一 Python 解释器安装 `server/requirements.txt` 和 `scripts/requirements-course-calendar-smoke.txt` 并运行冒烟脚本，在 `web-h5` 执行 `npm ci`。浏览器需有兼容的 Playwright Chromium 缓存（可在 `web-h5` 执行 `npx playwright install chromium` 准备），或通过 `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` 指定已安装的兼容 Chromium / `chrome-headless-shell` 可执行文件。
- 课表导出相关本地后端检查：`python -m pytest -q server/tests/test_timetable_ics_export.py smart_campus_assistant/course_calendar_export/test_export.py`，8 项通过（2026 年 12 月 18 日）。输出包含 pytest-asyncio 的 fixture loop scope 配置提醒，以及 Starlette/AnyIO 弃用警告；均未导致测试失败。
