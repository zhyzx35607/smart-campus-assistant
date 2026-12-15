# 按日期查询空闲教室验证记录

验证日期：2026-12-15。运行环境：Python 3.12.3、Node.js 22.23.1、npm 10.9.8，以及项目锁定版本的 Chromium。

## 既有失败与修复

没有使用测试文件过滤、增加跳过条件或删除断言来获得通过结果。父提交 `53728e7` 的代码通过 `git archive` 隔离，复用同一套已安装依赖和浏览器缓存，使用独立服务端口和新数据库。

| 验证对象 | 完整浏览器测试结果 |
| --- | --- |
| 父提交 `53728e7`，不含空闲教室功能 | 8 项通过、2 项失败、2 项阶段性跳过 |
| 本轮修复前的 `644d72a` | 9 项通过、2 项失败、2 项阶段性跳过 |
| 修复导出路径和链接定位后 | 10 项通过、1 项失败、2 项阶段性跳过 |
| 完成清理修复后的三轮独立运行 | 每轮 11 项通过、0 项失败、2 项阶段性跳过 |

三项实际发现并修复的问题：

1. `course-calendar-export.spec.ts` 强制要求专用冒烟脚本设置输出环境变量，导致普通完整测试直接抛出“缺少冒烟输出路径”。现在默认使用 Playwright 的独立测试输出目录，仍支持冒烟脚本指定路径，保留下载和内容断言。
2. `coursework-deadlines.spec.ts` 使用页面并不存在的 `data-coursework-link`。改为按真实链接的可访问角色及“打开提交链接 ↗”文字定位，继续验证地址、打开方式，并验证 `noopener noreferrer`。父提交同样在该断言失败，证明并非空闲教室功能引入。
3. 前两项修复后，课程资料测试创建的真实作业残留，使后续作业测试预期的 4 项变成 5 项。现在保存创建记录的编号，并在测试结束时调用真实删除接口清理，不放宽数量断言。

评审提及的课表空档和考试复习计划用例，在修复前、隔离父提交和修复后三轮完整测试中均通过，本环境未复现其此前失败；不将其描述为已定位或已修复的竞态。

父提交基线复现命令如下。在当前仓库已安装 `.venv`、`web-h5/node_modules` 和浏览器缓存的前提下运行，最后一条命令预期退出码为 1，失败项为课表导出和作业链接定位：

```bash
repository="$PWD"
baseline="$(mktemp -d /tmp/campus-room-calendar-parent-XXXXXX)"
git archive 53728e7 | tar -x -C "$baseline"
ln -s "$repository/web-h5/node_modules" "$baseline/web-h5/node_modules"
ln -s "$repository/web-h5/.playwright-cache" "$baseline/web-h5/.playwright-cache"
. "$repository/.venv/bin/activate"
cd "$baseline/web-h5"
CAMPUS_API_PORT=8016 CAMPUS_WEB_PORT=4196 PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npm run test:browser
```

## 工作流原样执行

`.github/workflows/ci.yml` 的所有 `run` 命令均已本地实跑成功。浏览器步骤恢复为不指定测试文件的完整运行，另外保留真正离线配置及全部专用冒烟；旧版教室查询冒烟也继续执行。托管平台的检出、运行时安装和网页部署动作不是本地 shell 命令，未声称在本地部署。

以下命令使用已激活的 Python 虚拟环境。仓库根目录的后端步骤：

```bash
python -m pip install -r server/requirements-dev.txt
python -m ruff check server smart_campus_assistant/study_groups smart_campus_assistant/class_timetable smart_campus_assistant/exam_study_planner smart_campus_assistant/coursework_deadlines smart_campus_assistant/exam_itinerary smart_campus_assistant/exam_schedule smart_campus_assistant/course_calendar_export smart_campus_assistant/room_finder smart_campus_assistant/study_gap_planner smart_campus_assistant/assignment_planner smart_campus_assistant/assignment_board smart_campus_assistant/course_notes
python -m pytest -q server/tests
python -m pytest -q server/tests/test_study_gap_plans.py
python -m pytest -q tests/test_textbook_exchange.py
python -m pytest -q smart_campus_assistant/class_timetable/test_timetable.py
python -m pytest -q smart_campus_assistant/exam_itinerary/test_itinerary.py
python -m pytest -q smart_campus_assistant/exam_countdown
python -m pytest -q smart_campus_assistant/course_calendar_export/test_export.py
python -m pytest -q tests/test_room_finder.py
python3 scripts/smoke-room-finder.py
python scripts/smoke_available_classrooms.py
```

结果：静态检查通过；测试按命令顺序分别为 155、2、4、6、2、3、5、3 项通过；两个真实教室查询冒烟均通过。全量后端有 7 条既有弃用警告，无失败。

仓库根目录的小程序步骤及网页后端依赖：

```bash
npm ci
npm run typecheck
python -m pip install -r server/requirements.txt
python -m pip install -r scripts/requirements-course-calendar-smoke.txt
```

网页步骤在 `web-h5` 目录执行：

```bash
npm ci
npm test
PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npx playwright install chromium
PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npm run test:browser
PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npm run test:browser -- --config=playwright.offline.config.ts
npm run build
```

结果：小程序类型检查通过；网页单元测试 8 个文件、59 项通过；完整浏览器测试收集 13 项，11 项通过、2 项阶段性跳过；真正离线配置另有 1 项通过；生产构建通过。完整浏览器命令另外以新进程、新数据库复跑两轮，结果一致。

课表导出冒烟在仓库根目录执行，浏览器路径与工作流的环境变量一致：

```bash
PLAYWRIGHT_BROWSERS_PATH="$PWD/web-h5/.playwright-cache" python scripts/smoke_course_calendar_export.py
```

结果：2 项浏览器测试通过；独立日历解析器核对真实接口课表导出的 39 场课程、单双周、指定周次、跨月日期、时段、地点、时区及提醒。

其余专用冒烟在 `web-h5` 目录执行：

```bash
npm run smoke:exam-itinerary
npm run smoke:coursework-deadlines
npm run smoke:study-sessions
```

结果：考试安排的真实增删改查和重启持久化通过；作业分组、步骤进度、完成与重开、学习清单、链接、编辑删除、重启持久化及日历导出通过；复习安排创建和服务重启后的恢复分别实跑通过。完整测试中的两项阶段性跳过就是复习安排的这两个互斥阶段，已由专用脚本依次真正执行，不能计作完整测试中已通过的两项。

依赖安装提示 4 项既有依赖安全告警，本轮未进行无关依赖升级；它们不影响上述命令的成功退出。

## 脱敏课表冒烟与真实入口

实跑 `python scripts/smoke_available_classrooms.py`。脚本启动真实 FastAPI 进程，通过 `GET /api/room-finder` 查询，不模拟接口；使用独立临时数据库，结束后关闭服务并清理数据。学生标识 `smoke-campus-01`、`smoke-no-timetable`，校区“云杉示范校区”和课程“云杉数据表达”均为合成数据。

| 情况 | 查询与实际核对结果 |
| --- | --- |
| 有匹配 | 2027-02-01 09:00–10:00，已有课表，返回云杉示范校区的云杉教学楼 101，普通教室、容量 36 人，地点及时段准确，无本人课程冲突 |
| 无课表数据 | `timetable_available=false`，教室与冲突列表均为空，不能误报为筛选无匹配；本轮同时修复后端此前仍返回教室的问题 |
| 无匹配结果 | 已有课表，筛选不存在的示范校区，`timetable_available=true`，教室与冲突列表均为空 |
| 课程冲突 | 2027-02-01 14:15–14:45，与云杉数据表达冲突；核对课程、日期、时间和地点，教室列表为空 |

真实网页入口已由 `available-classrooms.spec.ts` 实跑：打开 `/#student_id=demo-001`，点击导航“空闲教室”，填写日期和起止时间，选择校区、类型、教学楼后点击“查询教室”。2026-12-14 10:30–12:00 返回晨光校区晨光教学楼 302、容量 36 人；09:30–10:00 提示与数据素养冲突；缺课表身份显示无法读取课表；恢复示例身份并选择不匹配筛选条件显示没有符合条件的空闲教室。浏览器控制台错误、未捕获异常及服务端 5xx 均为零。

## 脱敏与密钥检查

- 人工核对新增课表、学生标识、课程与地点均为合成示例，没有真实姓名、学号、联系方式或生产课表；测试数据库与下载产物不加入本次提交。
- 使用 `git ls-files -z` 与 `tar` 制作已跟踪工作区快照，在快照目录运行 `gitleaks detect --source . --no-git --redact`；扫描本次完整提交范围时运行 `gitleaks detect --source . --log-opts='53728e7..HEAD' --redact`。
- 两类扫描均通过。既有 `.gitleaksignore` 仅排除逐项指纹；已核实 `legacyAssignmentStorageKey` 的字符串用于 `localStorage.getItem()`，属于历史存储迁移键，不是凭据。本轮没有添加或扩大忽略规则，扫描报告作脱敏处理。
- `git diff --check` 通过。
