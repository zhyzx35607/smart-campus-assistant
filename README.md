# 星云大学校园助手

星云大学校园助手是一个面向学生场景的开源校园服务演示，包含校园问答、个人课表、课程作业、考试复习、个人考试行程、空教室、自习规划、研讨间预约、学习小组、失物招领和二手教材交换。浏览器端可离线体验部分功能，连接后端后可保存个人数据并使用协作服务。项目中的学校、地点、人员和演示数据均为虚构。

[打开浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/) · [考试安排与倒计时](#考试安排使用方法) · [按课表空档安排自习](#按课表空档安排自习) · [英文文档](README.en.md) · [课表导入与手机日历](smart_campus_assistant/class_timetable/README.md) · [每周自习计划（CSV 导入）](smart_campus_assistant/timetable_planner/README.md) · [作业计划快速开始](smart_campus_assistant/assignment_planner/README.md)

## 功能

- 学生首页展示今天、未来七天、已逾期和已完成的作业，截止时间按设备本地时区显示；“近期作业”从真实个人课程作业记录生成，列出已逾期及未来 14 天内的作业，并按截止时间排序、显示课程。学生可挑选要处理的事项加入“今日学习清单”，直接勾选完成；未完成事项会在第二天继续保留。进入课程作业管理后，可为个人课程新增、编辑或删除作业，并填写截止时间、备注和可选提交链接；在首页或管理页按课程筛选，即可导出对应作业的截止日历 `.ics`。
- 学生可直接在首页或课程作业页面勾选完成或重新打开。勾选只表示本人记录为已完成，不表示学校系统已经收到提交；重新打开后，作业会按截止时间回到首页相应分组。本应用不会抓取学校账号或同步学校提交状态。
- 课程作业、考试复习计划和个人考试安排分别管理。复习计划可按考试日期安排章节任务并重排未完成内容。个人考试安排支持新增、编辑、删除和按日期查看，可关联个人课程并记录日期时间、地点和备注；学生首页展示近期考试倒计时，“我的课表”可查看考试日期并导出考试日历。
- 个人课表可手动编辑或导入 CSV，支持单双周、例外日期和整学期 `.ics` 导出。连接后端时也可从“我的课表”读取当前学期课表，按实际上课日期、单双周、地点和已登记的停课、调课记录导出，并选择课前提醒。“自习计划”可按周查看个人课表中的课程、空闲时段和已安排计划，并在空档中新增或编辑任务，保存时提示课程冲突。
- 校园服务还包括政策问答、首页导航中的空教室查询、研讨间预约、学习小组、失物招领和二手教材交换。空教室可按日期、空闲时段、校区和教室类型筛选，并排除本人课程冲突；问答会展示来源条款。
- 浏览器演示使用 `demo-001` 和 `demo-002` 切换学生身份。离线功能保存在当前浏览器，连接 API 后，考试行程、课程作业和其他 API 数据保存在 SQLite。

## 安装与运行

需要 Python 3.12、Node.js 22 和支持 FTS5 的 SQLite。建议把 Python 环境放在临时目录，避免把虚拟环境写进仓库：

```bash
python3 -m venv "${TMPDIR:-/tmp}/venv"
source "${TMPDIR:-/tmp}/venv/bin/activate"
python -m pip install -r server/requirements.txt
npm --prefix web-h5 ci
```

之后可用一条命令同时启动 API 和学生网页：

```bash
(python3 -m uvicorn server.main:app --host 127.0.0.1 --port 8000 & api_pid=$!; trap 'kill "$api_pid"' EXIT; cd web-h5 && VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev)
```

打开终端显示的网址，在学号栏输入 `demo-001`。按 Ctrl+C 会停止网页并结束 API。也可用 `docker compose up --build -d` 启动后端，接口文档位于 <http://localhost:8000/docs>。

默认数据库位于 `.campus-data/campus.sqlite3`，可通过 `CAMPUS_DB_PATH` 指定其他位置。浏览器离线数据保存在当前浏览器中，切换浏览器或清除站点数据后不会自动迁移。

## 按空闲时间查找教室

在学生首页导航中打开“空教室”，选择日期、开始和结束时间、校区及教室类型，也可继续按教学楼筛选，再点击“查询教室”。示例学号 `demo-001` 使用已加载的个人课表；查询时段与本人课程冲突时，页面会说明冲突课程并返回空结果。可用结果会列出校区、教学楼、教室、容量和所查询的空闲时段。浏览器演示可离线查询示例教室；连接 API 后会结合后端课表、教室占用和个人课程记录查询。

用演示课表可核对冲突排除：选择 `2026-12-14`（星期一）`09:30–10:00`，`demo-001` 当天 `09:00–10:30` 有“数据素养”，结果应提示本人课程冲突且不返回教室。将时段改为 `10:30–12:00` 后，再按“星轨校区”和“普通教室”筛选，即可查看符合条件教室的位置和空闲时间。也可直接调用 `GET /api/room-finder`，提供 `student_id`、`date`、`start` 和 `end`，并可选传入 `campus`、`room_type` 与 `building`。

Python 调用方可使用 `smart_campus_assistant.room_finder.find_available_rooms`，传入教室、学生课程、日期和起止时间；可选传入校区、教室类型、教室占用，以及学期日期和调课记录。函数返回完整覆盖该时段的教室，并为每项附上地点和空闲时段。

## 课程作业使用说明

打开首页的课程作业区域可查看今天要交、未来七天和已逾期的未完成作业，也可查看已完成作业，并按课程筛选。勾选作业会将其移入已完成分组；在首页取消勾选即可重新打开，作业会按截止时间回到相应分组。选择已有个人课程后可登记标题、截止日期时间、备注和可选提交链接，课程作业页面支持编辑或删除记录。首页和作业管理页的课程筛选会同步影响显示结果；选择课程后点击“导出日历”，即可下载该课程作业截止时间的 `.ics` 文件。

连接 API 时，作业保存在 SQLite 中，刷新页面或重启后端后仍可查看。离线演示会按当前演示学号将数据保存在浏览器本地存储中，刷新页面后仍然保留。

截止日期时间按照录入时设备的本地时区解释，页面会按当前设备时区显示，后端以 UTC 保存时间点。更换时区后，显示的本地时间可能变化，但截止时间代表的实际时间点不变。直接调用 API 且未提供时区时，分组默认使用 `Asia/Shanghai`。

勾选作业表示学生本人确认已完成该事项。它不会验证文件是否上传，也不会调用学校系统。若提交入口已提供，可通过作业卡片上的链接自行打开。首页或课程作业页面均可取消勾选重新打开；系统会重新计算分组，逾期且未完成的作业会回到已逾期列表。

首页“近期作业”列出已逾期和未来 14 天内的未完成课程作业，按截止时间排序并显示课程名称。点击作业旁的“加入清单”，即可将它放进上方的“今日学习清单”；勾选“标记完成”会同步更新课程作业的完成状态。点击“取消今日安排”只会将作业从今日清单移除，不会删除作业记录；尚未完成的事项会跨天保留，完成的事项会继续保持勾选，直到主动移除。

连接校园 API 后，今日清单按学生保存到 SQLite；离线演示保存在当前浏览器。刷新页面或重启后端后，已保存的清单仍会保留。安装根目录和网页依赖后，可运行真实页面冒烟流程，验证多门课程、不同截止日期、加入清单、完成作业和重启后的状态：

```bash
npm --prefix web-h5 run smoke:coursework-deadlines
```

脚本会启动隔离的本地 API 和网页，使用两门课程创建不同截止时间的作业，并在临时数据库中验证分组排序、筛选、链接、编辑删除、加入今日清单、勾选完成、取消今日安排及重启后的数据持久化。它还会下载按课程筛选的 `.ics` 文件，检查事件标题、课程描述、截止时间和 UTC 时区转换。

## 按课表空档安排自习

打开学生页面顶部的“自习计划”，在“查看范围”中选择“当天”或“本周”，再选择日期即可查看个人课表、课程间空闲时段和已保存的自习计划。本周视图会按所选日期显示整周，单日视图只显示所选日期。连接 API 时，页面按当前学号从个人课表读取课程，并使用后端保存计划；离线演示仍可在原自习计划区域导入 CSV 课表并在当前浏览器中使用。

在某天空闲时段选择“安排自习”，填写任务名称、日期和起止时间后保存。选择已有计划可编辑或删除。保存时间与课程或其他自习计划重叠时，计划仍会保存，页面会显示冲突安排及其时间，方便调整计划。再次编辑到空档并保存后，冲突提示会随之更新。

以演示账号 `demo-001` 验证：将周起始日期设为 `2026-12-14`，星期一应显示“数据素养”`09:00–10:30`，同时列出当天空闲时段。新增“复习数据素养”，安排在 `09:30–10:00` 并保存，页面应提示与“数据素养”课程冲突。将计划改为 `10:30–11:30` 后保存，冲突提示应消失。连接 API 时计划会保存在后端，重启后仍可查看。

安装项目依赖后，在 `web-h5` 目录运行以下命令，通过真实学生页面读取演示课表、查看空档、保存并刷新计划，再编辑到课程时间内验证冲突提示：

```bash
PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npx playwright install chromium
PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npm run test:browser -- e2e/study-gap-planner.spec.ts
```

2026-12-09 验证结果如下。

- `python3 -m pytest -q server/tests` 通过，144 项测试通过，7 条警告。
- `cd web-h5 && npm test` 通过，53 项测试通过。
- `cd web-h5 && npm run build` 和 `python3 -m ruff check smart_campus_assistant/study_gap_planner` 均通过。
- 使用隔离 API 和网页运行 `study-gap-planner.spec.ts`，1 项端到端测试通过，覆盖示例课程读取、创建并刷新自习计划、编辑后显示课程冲突、改到空档后清除冲突并再次刷新确认保存。

## 考试安排使用方法

启动 API 和网页后，在首页选择“管理考试”，或从导航打开“考试行程”。选择个人课程或直接填写考试名称，再填写日期、开始时间、时长、地点和备注，点击“添加考试”即可保存。为 `demo-001` 演示时，可添加以下安排：

| 日期 | 考试 | 时间 | 地点 | 携带物品 |
| --- | --- | --- | --- | --- |
| 2027-01-15 | 数据素养期末考（数据素养） | 09:00–10:30 | 晨光教学楼 302 | 2B 铅笔、橡皮、直尺 |
| 2027-01-15 | 设计作品讲评（星图设计） | 10:00–11:00 | 星轨教学楼 204 | 作品草图、色卡 |
| 2027-01-16 | 协作写作测验（协作写作） | 14:00–15:00 | 星图教学楼 101 | 笔记本、黑色签字笔 |

前两场考试时间重叠，行程列表会显示提示。编辑第二场考试，将开始时间改为 10:30 后，重叠提示会消失。点击“打印个人行程单”可在浏览器打印预览中检查中文、地点和分页，携带物品按个人需要填写。

添加考试时可从已有个人课程中选择课程，也可不选课程而填写考试名称。每场考试都可以单独编辑或删除；修改后保存会更新行程。考试日期、时间和时长用于计算区间，结束时间等于下一场开始时间时不会提示重叠。

“按日期查看”可筛选指定日期的考试，也可选择“全部日期”查看完整行程。首页“最近考试”区域展示最近三场尚未开始的考试、日期、地点和倒计时。考试行程连接 API 时保存在 SQLite，刷新或重启 API 后仍可查看；离线演示按当前学号保存在浏览器中。连接 API 后，在“我的课表”查看“个人考试安排”，并可将考试与课程一起导出为 `.ics` 日历文件；离线模式仅在本浏览器保存考试行程。

安装前后端依赖后，可运行 `npm --prefix web-h5 run smoke:exam-itinerary`，在真实浏览器和隔离 API 中验证新增、编辑、删除、日期筛选、首页倒计时、个人日历显示与 `.ics` 导出，并在 API 重启后核对考试记录仍然保存。

## 在个人日历查看课程、考试与作业

运行上面的本地启动命令后，打开 `http://127.0.0.1:5173/?route=class-timetable`，在学号栏输入 `demo-001`，再打开“我的课表”。连接校园 API 后，“当前学期课表”会读取该学生的课程、单双周和调课记录，页面的“个人考试安排”区域按日期列出本人登记的考试。选择“不提醒”“提前十分钟”或“提前三十分钟”，点击“导出日历 (.ics)”可下载个人课表和考试安排。考试时间与地点来自本人登记的考试行程。

个人日历还会按截止日期展示近期未完成的课程作业，列出所属课程、作业标题和截止时间。点击作业可展开详情，查看作业说明、完成状态和可选的提交链接；完成状态和截止时间以个人课程作业记录为准。连接 API 时，日历与首页读取同一份个人作业数据，刷新后仍会显示已保存的更新。

原创演示学期为 2026 秋季学期，日期从 2026-09-07 至 2026-12-25，时区为 `Asia/Shanghai`。第一教学周从 2026-09-07 开始。示例课程安排如下，完整数据格式与课表 API 返回值一致，见 [2026 秋季个人课表示例](examples/class_calendar/2026-fall-personal-calendar.json)。

| 课程 | 每周安排 | 周次 | 时间与地点 |
| --- | --- | --- | --- |
| 数据素养 | 星期一 | 第 1–16 周 | 09:00–10:30，星轨教学楼 101 |
| 星图设计 | 星期三 | 单周 | 14:00–15:30，星轨教学楼 204 |
| 协作写作 | 星期五 | 双周 | 10:00–11:30，晨光教学楼 201 |
| 数字叙事 | 星期二 | 第 2、4、6、8、10、12、14、16 周 | 13:00–14:30，晨光教学楼 302 |

示例包含跨月的课程日期。数据素养原定于 2026-10-05 的课程调至 2026-10-06，2026-11-02 的课程停课。导出后可在 `.ics` 中核对实际日期、开始与结束时间、地点、时区以及所选提醒。

常见导入方式如下。

- **Google 日历**：在电脑浏览器打开日历设置中的“导入和导出”，选择下载的 `.ics` 文件和目标日历，再执行导入。手机端可查看已导入的日程。
- **Apple 日历**：在 Mac 的日历应用中选择“文件”→“导入”并选取 `.ics` 文件。在 iPhone 或 iPad 上，可从“文件”或邮件附件打开文件，再按系统提示添加日程。
- **Outlook**：在日历设置中选择添加日历或从文件上传，选取 `.ics` 文件和目标日历。经典桌面版可从“文件”→“打开和导出”进入导入流程。

导入的日历是下载时课表的一份快照，不会随课表修改自动更新。再次导入同一学期文件时，日历应用可能新增重复事件。建议先为课程单独建立日历，课表更新后删除旧日历或旧事件，再导入新文件。

安装项目依赖后，可运行 `python scripts/smoke_course_calendar_export.py`，通过真实学生课表页面下载 ICS，并自动核对单双周、指定周次、跨月日期、停课、调课、课程时间地点、时区和提醒设置。

## 后端接口与配置

- `POST /api/chat` 返回回答、来源条款和适用时的结构化工具结果。检索使用 SQLite FTS5/BM25。
- `POST /api/tools/{name}` 提供课表、教室、研讨间、失物招领和政策检索工具。
- `/api/coursework` 提供按学生隔离的课程作业新增、查询、修改、删除和完成状态更新。
- `/api/exam-itinerary` 提供按学生隔离的个人考试行程增删改查。列表支持 `date=YYYY-MM-DD` 精确筛选，也支持 `from_date`、`to_date` 日期范围筛选。
- `/api/community/posts` 提供标签筛选、发帖、点赞和评论。
- 校园二手教材页面连接 API 后可发布、搜索、预约和确认交接，数据保存在 SQLite。
- `CAMPUS_CORS_ORIGINS` 接收以逗号分隔的浏览器源。设置 `OPENAI_API_KEY` 和 `CAMPUS_CHAT_MODEL` 可启用兼容模型的工具选择。设置 `CAMPUS_EMBEDDING_MODEL` 可启用向量检索与 BM25 融合。

当前演示使用学号模拟身份，没有独立登录系统。部署方接入真实校务数据前需配置身份验证和访问控制。

## 检查

以下命令与 `.github/workflows/ci.yml` 中的后端、小程序和网页检查保持一致，也会运行真实课表页面的 ICS 下载冒烟验证。先激活安装依赖时创建的虚拟环境。

个人考试行程冒烟脚本会启动隔离的 API 和浏览器，真实新增、编辑和删除考试，按日期筛选安排，刷新后检查首页倒计时与个人日历中的考试日期和备注，并检查下载的 `.ics` 文件包含考试时间、地点和备注；脚本还会重启 API 验证数据持久化。

```bash
python3 -m pip install -r server/requirements-dev.txt
python3 -m ruff check server smart_campus_assistant/study_groups smart_campus_assistant/class_timetable smart_campus_assistant/exam_study_planner smart_campus_assistant/coursework_deadlines smart_campus_assistant/exam_itinerary smart_campus_assistant/exam_schedule smart_campus_assistant/course_calendar_export smart_campus_assistant/room_finder smart_campus_assistant/study_gap_planner smart_campus_assistant/assignment_planner
python3 -m pytest -q server/tests
python3 -m pytest -q server/tests/test_study_gap_plans.py
python3 -m pytest -q tests/test_textbook_exchange.py
python3 -m pytest -q smart_campus_assistant/class_timetable/test_timetable.py
python3 -m pytest -q smart_campus_assistant/exam_itinerary/test_itinerary.py
python3 -m pytest -q smart_campus_assistant/course_calendar_export/test_export.py
python3 -m pytest -q tests/test_room_finder.py
python3 scripts/smoke-room-finder.py
npm ci
npm run typecheck
python -m pip install -r server/requirements.txt
cd web-h5
npm ci
npm test
npx playwright install chromium && npm run test:browser -- e2e/study-gap-planner.spec.ts
npm run build
cd ..
python scripts/smoke_course_calendar_export.py
cd web-h5
npm run smoke:exam-itinerary
npm run smoke:coursework-deadlines
```

维护者可在 GitHub 仓库设置中将 Pages 发布来源设为 GitHub Actions。`main` 分支通过 CI 后会自动部署网页演示。

[MIT 许可证](LICENSE)
