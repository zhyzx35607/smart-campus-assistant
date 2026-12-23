# 星云大学校园助手

星云大学校园助手是面向虚构校园场景的开源示例项目，提供浏览器端校园问答与学习管理、小程序界面，以及可选的 FastAPI 服务。示例中的课程、学生和校园记录均为虚构数据；浏览器端默认离线运行，无需登录、启动后端或配置模型密钥即可体验。

[在线浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/) · [作业计划文档](smart_campus_assistant/assignment_planner/README.md) · [英文版说明](README.en.md)

## 功能亮点

- 查询校园政策，查看课程与考试安排、空教室和研讨间。
- 浏览校园活动，按日期范围筛选，并收藏或取消收藏感兴趣的活动。
- 在课程作业看板集中查看各课程作业，按截止时间筛选，调整优先级和完成状态。
- 为作业拆分可勾选的小步骤；看板、首页和课程详情会同步显示近期未完成作业及完成进度。
- 管理课程作业、截止日期、复习计划、考试行程和课表。
- 按个人学期课表查询所选日期范围内符合最短时长的连续自习空档。
- 按教学周检查课表时间冲突，查看冲突课程和重叠时段，并复制中文检查报告。
- 按课程记录课堂笔记，编辑标题、日期和正文，并按课程或关键词检索。
- 发布失物招领、学习小组和二手教材信息。
- 按课程归档本地讲义、作业附件和复习资料，添加资料类型及备注，并将资料关联到作业。
- 使用微信小程序浏览示例信息，或连接可选的校园 API。

## 冷启动与一键运行

### 浏览器离线演示

准备 Node.js 22 和 npm。在仓库根目录执行下面的命令，即可从干净环境安装前端依赖并启动演示：

```bash
cd web-h5 && npm ci && npm run dev
```

打开终端显示的本地网址即可使用；在线体验也可直接打开[浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/)。此模式使用浏览器本地演示数据，无需 Python 环境。

### 可选 API 服务

课堂笔记等需持久化到服务端的功能需要连接 API。准备 Python 3.12 和启用 FTS5 的 SQLite，在仓库根目录安装依赖并启动 API：

```bash
python -m pip install -r server/requirements-dev.txt
python -m uvicorn server.main:app --reload
```

在另一个终端启动连接该 API 的前端：

```bash
cd web-h5
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

API 文档地址为 `http://localhost:8000/docs`。也可在仓库根目录运行 `docker compose up --build -d`，一键启动 API 服务（不包含前端）；结束后运行 `docker compose down --remove-orphans`。

### 常见故障恢复

- 前端依赖安装不完整或本地依赖与锁文件不一致时，在 `web-h5` 目录重新运行 `npm ci`，再运行 `npm run dev` 或所需的检查命令。
- API 无法连接时，先确认 API 终端仍在运行，并打开 `http://localhost:8000/api/health` 检查服务状态。使用 API 的前端需通过 `VITE_API_BASE_URL=http://localhost:8000 npm run dev` 启动；修改该环境变量后应重新启动前端。
- 个人课表日历导出失败时，先确认 `http://localhost:8000/api/health` 可访问，并检查前端的 `VITE_API_BASE_URL`；然后在仓库根目录重新运行 `python scripts/smoke_course_calendar_export.py`。若只需导出浏览器本地课程，可使用“下载本地课表 (.ics)”。
- 本地端口已被占用时，在占用该端口的终端按 `Ctrl+C` 结束旧进程，再启动 API 或前端。API 默认使用 8000 端口，Vite 会在 5173 端口不可用时显示另一个本地地址。
- API 或浏览器意外关闭后，重新运行原启动命令即可继续。API 数据默认保存在 `.campus-data/campus.sqlite3`，浏览器演示数据保存在当前浏览器的站点存储中；使用相同数据库文件、浏览器和站点地址可以继续使用已有数据。
- 浏览器演示无需 API 即可使用。API 暂时不可用时，连接 API 的课程笔记等功能会无法读取或保存，恢复 API 后可继续使用。

### 前端构建与启动冒烟

准备 Python 3.12、Node.js 22、npm，以及已安装的 Web 依赖和 Playwright Chromium。依赖尚未安装时，在仓库根目录执行 `npm --prefix web-h5 ci`；若 Chromium 缓存在非默认位置，可设置 `PLAYWRIGHT_BROWSERS_PATH`。然后在仓库根目录运行：

```bash
python3 scripts/smoke_web_build_recovery.py
```

脚本会执行生产构建、启动 Vite 预览服务，并检查 SPA 页面、构建资源及 Chromium 中的首页和课表导航；不会启动 API，也不会自动下载浏览器。

### CI 构建故障复盘

官方 CI 运行 `50264699950`（失败提交 `86363a4`）曾在 `npm run build` 的 TypeScript 检查阶段失败，错误为 `Property 'name' does not exist on type ...`：课表 API 返回的学期对象包含 `name`，但前端 `CourseCalendar.semester` 类型只声明了开始日期、结束日期和时区，导致页面读取学期名称时类型检查报错。修复是在前端接口类型中补齐 `semester.name`；没有删除或放宽测试、断言及 CI 检查。当前提交的官方验收状态以对应 PR 检查结果为准，并应核对成功运行的提交 SHA 与待验收提交一致。

### 冷环境启动与课程页面实跑

在新克隆的仓库中，准备 Python 3.12、Node.js 22 和 npm，并使用 Bash（macOS、Linux 或 WSL）。在第一个终端的仓库根目录安装并启动 API；首次启动会在 `.campus-data/` 创建 SQLite 数据库：

```bash
python -m pip install -r server/requirements.txt
CAMPUS_DB_PATH=.campus-data/campus.sqlite3 CAMPUS_CORS_ORIGINS=http://127.0.0.1:5173 python -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

在第二个终端启动浏览器端：

```bash
cd web-h5
npm ci
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

打开 `http://127.0.0.1:5173`，在学号栏使用示例身份 `demo-001`。进入“我的课表”，在“数据素养”课程卡片中打开“课程笔记”，新建笔记并保存；随后编辑笔记、按关键词搜索并重新打开，确认修改后的正文仍显示。再从课程卡片打开“课程资料”，选择本地文件并添加资料；进入“课程作业”新建该课程的作业，在“关联课程资料”中勾选刚添加的文件并保存。课程资料保存在当前浏览器，笔记保存在 API 的本地 SQLite 数据库；清除浏览器站点数据会清除前者，删除数据库会清除后者。

要在本机用真实 Chromium 运行课程功能端到端测试，请先安装 API 依赖和 Web 依赖，并准备与锁定版 Playwright 兼容的 Chromium。在 `web-h5` 目录运行以下测试；已有浏览器缓存时可设置 `PLAYWRIGHT_BROWSERS_PATH` 复用：

```bash
PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:?请先设置兼容的 Chromium 缓存目录}" \
CAMPUS_DB_PATH="${TMPDIR:?请先设置可写的临时目录}/campus-playwright.sqlite3" \
npm run test:browser -- e2e/study-gap-planner.spec.ts e2e/course-files.spec.ts e2e/course-notes.spec.ts e2e/grade-planner.spec.ts e2e/exam-study-planner.spec.ts
```

测试会自行启动 API 和前端，并使用 `CAMPUS_DB_PATH` 指定的 SQLite 数据库；测试结束后数据库不会自动删除。五项测试覆盖空档自习与课程冲突、课程资料上传及关联、课堂笔记编辑与筛选、成绩试算及保存恢复，以及考试复习计划的创建和更新。测试保留全部断言，不会跳过检查。

## 使用作业看板

1. 打开“课程作业”，点击“新增作业”，填写课程、标题、截止日期和时间，并选择高、中或低优先级。提交后，作业会进入相应的截止日期分组。
2. 在作业卡片中勾选完成状态；展开“执行步骤”可逐项勾选、添加或删除小步骤。看板会显示步骤进度，也可以直接标记整项作业完成。
3. 使用截止日期或课程筛选快速定位待办。首页近期未完成作业和“我的课表”中的课程详情会显示同一份数据，更新后保持同步。
4. 需要安排时间时，可从作业卡片进入“复习安排”，把作业拆成当天任务；也可以关联课程资料并从作业卡片直接打开附件。

## 用命令行维护个人作业

命令行工具与浏览器中的“事项日程”各自保存数据。它会把个人作业写入 JSON 文件，默认位置是
`~/.local/share/smart-campus-assistant/assignments.json`。下面的示例把 `--store` 指向临时目录，
因此不会改动默认清单，可直接复制运行：

```bash
STORE="$(mktemp -d)/assignments.json"
DUE="$(python3 -c 'from datetime import date, timedelta; print(date.today() + timedelta(days=7))')"

# 空清单会明确提示没有符合条件的作业
python3 -m smart_campus_assistant.assignment_planner list --store "$STORE"

python3 -m smart_campus_assistant.assignment_planner add \
  --title '实验报告' --course '数据结构' --deadline "$DUE" \
  --estimated-minutes 90 --store "$STORE"
ASSIGNMENT_ID="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1], encoding="utf-8"))[-1]["assignment_id"])' "$STORE")"

# --upcoming 默认查看未来 7 天，也可以显式写出天数
python3 -m smart_campus_assistant.assignment_planner list --upcoming --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner list --upcoming 14 --store "$STORE"

python3 -m smart_campus_assistant.assignment_planner done "$ASSIGNMENT_ID" --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner list --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner list --all --store "$STORE"
```

`done` 会将作业标记为已完成，默认的 `list` 会隐藏已完成项目，`list --all` 会再次显示它们。
近期筛选包含今天和指定的最后一天，输出会标注“今日截止”或剩余天数。作业编号来自 `add` 命令，
保存后会保持不变。

要在隔离环境中检查新增、近期筛选、完成状态和持久化，可运行命令行冒烟脚本：

```bash
python3 scripts/smoke_assignment_planner.py
```

浏览器演示可在本地直接使用，作业数据按学号保存在当前浏览器中。启动 API 并设置 `VITE_API_BASE_URL` 后，课程作业会写入本地 SQLite 数据库，便于验证前后端流程；清除站点数据或更换浏览器后，本地浏览器数据需要重新添加。

## 使用校园通知今日简报与办事指南

校园通知简报和办事指南默认读取校园服务的共享通知来源 `server/notices.json`。通知 JSON 的顶层为 `notices` 数组，每条通知需要非空字符串 `id` 和 `title`、字符串 `content`，以及 `YYYY-MM-DD` 格式的 `published_at`。可选字符串字段包括 `tag`（标签）、`source`（来源办公室）和 `url`（原文链接）。

### 一键生成办事指南

使用 Python 3.12，在仓库根目录运行以下命令。命令直接读取仓库中的脱敏示例，使用 Python 标准库即可运行。

```bash
python3 -m smart_campus_assistant.notice_digest \
  --guide \
  --date 2026-12-23 \
  --file examples/application_guide/notices.json \
  --format markdown
```

### 通知简报与筛选

不加 `--tasks` 或 `--guide` 时，命令只输出筛选后的通知。下面的命令筛选共享来源中发布日期为 `2026-12-22`、标题或正文包含“教学”或“热水”的通知。

```bash
python3 -m smart_campus_assistant.notice_digest \
  --date 2026-12-22 \
  --keyword 教学 \
  --keyword 热水
```

省略 `--keyword` 时会列出所选日期的全部通知。筛选结果为空时，CLI 会输出 `YYYY-MM-DD 没有符合条件的校园通知。`。

| 参数 | 作用 |
| --- | --- |
| `--file PATH` | 读取指定通知 JSON。省略时读取 `server/notices.json`。 |
| `--date YYYY-MM-DD` | 按通知的 `published_at` 筛选。省略时使用当天日期。 |
| `--keyword 关键词` | 可重复指定。任一关键词出现在标题或正文中即可匹配。 |
| `--tasks` | 从筛选后的通知提取截止事项。 |
| `--guide` | 提取申请材料、办理步骤、办理入口和截止事项，并附带原文证据。与 `--tasks` 互斥。 |
| `--format terminal\|markdown` | 选择 `--tasks` 或 `--guide` 的终端或 Markdown 输出，默认是 `terminal`。 |
| `-h`、`--help` | 显示中文用法和选项说明。 |

### 从通知生成办事指南

使用 `--guide` 后，每条筛选出的通知都会单独生成一份指南，包含通知标题和编号、申请材料、办理步骤、办理入口、截止事项、来源以及原文片段和字符定位。

- 申请材料来自“申请材料”“所需材料”等明确标题引出的编号条目。
- 办理步骤来自“办理步骤”“办理流程”等明确标题引出的编号条目。
- 办理入口来自正文明确标注的申请、报名、提交或办理链接，以及对应的受理地点。`source` 和 `url` 字段标识通知出处。
- 每个材料、步骤和入口条目都保留原文片段和字符定位，便于用通知 `id` 回查完整正文。终端和 Markdown 输出的定位使用正文字符的 1 起始、含首尾范围。
- 指南只整理明确写出的内容。未识别到的材料、步骤或入口会分别显示 `未明确说明`。

终端输出适合直接查看，Markdown 输出适合复制到待办或文档。

```bash
python3 -m smart_campus_assistant.notice_digest \
  --guide \
  --date 2026-12-23 \
  --file examples/application_guide/notices.json \
  --format terminal

python3 -m smart_campus_assistant.notice_digest \
  --guide \
  --date 2026-12-23 \
  --file examples/application_guide/notices.json \
  --format markdown \
  --keyword 奖助 \
  --keyword 报名
```

示例 `examples/application_guide/notices.json` 使用虚构的办公室名称，所提供的链接使用 `example.invalid`。奖助申请通知包含两项编号材料、三步办理流程、线上链接、线下地点和 `2026-12-29 17:00` 截止时间。摄影工作坊通知提供步骤和截止日期。阅览室公告演示材料、步骤和入口均显示 `未明确说明` 的情形。

### 截止事项与缺项提示

加上 `--tasks` 可将筛选后的通知整理成截止事项清单。`--guide` 也会在每条通知的指南中列出相应的截止事项。

```bash
python3 -m smart_campus_assistant.notice_digest \
  --tasks \
  --date 2026-12-23 \
  --file examples/deadline_tasks/notices.json \
  --format markdown
```

截止清单保留事项标题、截止日期或时间、来源、原文片段和字符定位。同一通知中的多个截止时间会分别列为独立事项。只有日期时会附“未注明具体时间”。“明天”等相对日期以及缺少明确日期的事项会提示查阅原文。缺少年份的月日使用通知发布日期的年份。示例中的住宿申请于 `2026-12-23` 截止，按其发布日期 `2026-12-22` 筛选即可查看。

### HTTP 办事指南接口

`GET /api/notices` 提供按日期和关键词筛选的通知列表。按通知编号生成指南的接口使用同一份服务端数据 `server/notices.json`。在仓库根目录运行以下命令，虚拟环境和 SQLite 数据库放在临时目录中。

```bash
CAMPUS_GUIDE_TMP="$(mktemp -d "${TMPDIR:-/tmp}/campus-guide.XXXXXX")"
python3 -m venv "$CAMPUS_GUIDE_TMP/venv"
. "$CAMPUS_GUIDE_TMP/venv/bin/activate"
python3 -m pip install -r server/requirements.txt
CAMPUS_DB_PATH="$CAMPUS_GUIDE_TMP/campus.sqlite3" python3 -m uvicorn server.main:app --reload
```

在另一个终端请求共享来源中的一条通知。

```bash
curl http://127.0.0.1:8000/api/notices/notice-2026-12-22-001/guide
```

`GET /api/notices/{notice_id}/guide` 成功时返回顶层字段 `notice`、`deadline_tasks`、`materials`、`steps`、`entry_points` 和 `statuses`。`statuses` 中的 `materials`、`steps` 和 `entry` 各自取值为 `已明确说明` 或 `未明确说明`。API 条目的 `start` 和 `end` 表示 `notice.content` 中从 0 开始的半开字符范围，`excerpt` 等于 `notice.content[start:end]`。通知编号不存在时返回 HTTP 404，`detail` 为“未找到该校园通知。”。

小程序首页在配置 `campusApiBase` 后，会请求 `/api/notices?date=本地日期` 展示今日公告。未配置或请求失败时会显示对应状态。

### 原文核对与冒烟检查

办理时限、申请材料、办理入口和流程以学校或来源办公室发布的官方通知为准。提交前请打开 `url` 或通过输入文件和通知 `id` 回查原文，核对材料、步骤、地点、链接和截止时间。遇到 `未明确说明` 或待确认事项时，请向来源办公室核实。

```bash
python3 -m pip install -r server/requirements-dev.txt
python3 -m pytest -q smart_campus_assistant/notice_digest server/tests/test_notice_application_guide.py
python3 scripts/smoke_campus_application_guide.py
python3 scripts/smoke_campus_deadline_tasks.py
python3 scripts/smoke_campus_notice_digest.py
```

旧通知简报筛选测试仍可单独运行。

```bash
python3 -m pytest -q smart_campus_assistant/notice_digest/test_digest.py
```

截止任务的源码差异、测试核对和 CLI 运行记录见文档。[第二轮审阅证据](review-evidence/deadline-tasks-round2/README.md)

## 使用考试复习计划

考试复习计划需要连接校园 API。先按“可选 API 服务”中的命令启动 API，再在另一个终端启动设置了 `VITE_API_BASE_URL` 的 Web H5。离线演示无法保存考试复习计划。

1. 打开“考试复习”，选择个人课程并填写未来的考试日期。在“复习章节及预计用时”中逐行录入范围，每行使用“章节名称，分钟数”的格式，例如 `函数与极限，90` 和 `导数，60`。
2. 在“每周各天可用时间”中填写星期一至星期日每天可用于复习的分钟数，没有空闲时间的日期填写 `0`。点击“生成复习计划”后，系统会在考试前按各日可用时间安排章节任务；若有内容无法安排，计划会显示未安排的分钟数。
3. 在计划卡片中勾选已完成的任务。也可以修改未完成任务的安排日期，调整每周可用时间后保存并重排，或重新安排未完成任务；已完成状态会保留。
4. 首页会显示考试复习计划的考试倒计时，以及未来 7 天内安排的复习任务。可直接在首页勾选任务，进度会与计划同步。
5. 点击计划卡片中的“导出日历 (.ics)”下载该计划的日历文件，可导入手机或桌面日历查看考试和复习安排。

考试复习计划按当前学号保存在校园 API 中；刷新或重新打开页面后，可继续查看并管理计划。

## 使用课程成绩规划

在“我的课表”中打开课程详情，可添加作业、测验、期末考试等成绩项目，并为每项设置百分比权重。权重合计为 100%，分数按百分制填写；已出分的项目填写成绩，尚未出分的项目保持未出分状态。成绩组成和目标保存在当前浏览器中，刷新后会恢复，不会从学校账号抓取成绩，也不代表学校公布的最终成绩。

课程总评按各项成绩与权重相乘后求和。已出分项目的乘积构成当前已获得的加权分；未出分项目会单独标记，不按零分计入。设置目标总评后，页面用“目标总评减去已获得的加权分，再除以剩余权重”计算剩余项目需要达到的平均成绩，并显示目标已达到、仍可达到或无法达到。已录入的 0 分是有效成绩，会作为 0 分参与计算。

例如，平时成绩占 40%、得分 80，期末考试占 60%，目标总评为 86：平时成绩贡献 `80 × 40% = 32` 分，期末需要 `(86 - 32) ÷ 60% = 90` 分。修改目标或成绩项目后，试算结果会随之更新。

## 使用课程资料

1. 在“我的课表”的课程列表中，点击课程旁的“课程资料”；也可以直接打开导航栏中的“课程资料”，再选择课程。
2. 选择本地文件，指定“讲义”“作业附件”“复习资料”或“其他”，填写可选的简短备注，然后点击“添加资料”。同一门课程可以添加多份资料，并在列表中打开或删除。
3. 在“课程作业”中展开作业的“关联课程资料”，勾选这门课已有的一份或多份资料并保存。保存后可直接从作业卡片或课程资料列表打开相应文件；作业只能关联所属课程的资料。
4. 需要集中备课或复习时，在“批量下载课程资料”区域勾选一个或多个课程；也可以在资料卡片上逐个勾选文件。点击“下载课程资料归档”后，浏览器会下载 `课程资料归档.zip`，归档只包含当前选中的文件。
5. ZIP 内的文件按“课程/文件名”放入课程目录，解压后即可按课程查找。若同一课程出现重名文件，系统会自动追加 `(1)`、`(2)` 等后缀，避免覆盖；文件内容保持与浏览器中保存的原文件一致。

文件内容、类型、备注和作业关联都保存在当前浏览器的 IndexedDB 中，刷新页面或重启浏览器后仍可使用，但不会同步到其他浏览器或设备。清除该站点的浏览器数据后，或更换浏览器、设备时，需要重新添加文件。

课程资料批量下载的真实应用入口冒烟验证会启动 FastAPI 和 Vite，使用浏览器上传、选择和下载，再核对 ZIP 成员、CRC 及文件内容：

```bash
PLAYWRIGHT_BROWSERS_PATH=/root/.cache/ms-playwright \
python scripts/smoke_campus_course_material_bundle.py
```

## 使用课堂笔记

课程笔记需要连接 API 保存。先按“快速开始”中的命令启动 API，再在另一个终端启动连接该 API 的 Web H5：

```bash
cd web-h5
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

在“我的课表”中点击“数据素养”课程卡片上的“课程笔记”，会预选这门课；也可以从导航栏打开“课程笔记”，先在课程筛选框选择课程。点击“新建笔记”，填写标题、日期和正文后保存。例如，标题填“缺失值处理”，正文写“先统计缺失比例，再选择填补方法。”。

要找回这条示例笔记，在课程筛选框保留“数据素养”，关键词输入“缺失比例”，再点击“搜索”。关键词会匹配所选课程笔记的标题或正文；结果卡片显示标题、日期和相关正文片段，并标出关键词。若只匹配标题，片段会显示标题中的命中词。点击“查看笔记”会显示完整标题、课程、日期和正文原文，并标出所有命中位置；正文有匹配时页面会定位到第一处正文命中，否则定位到标题命中。点击“清除关键词”会保留当前课程筛选并显示该课程的全部笔记；也可点击“返回课程表”回到对应课程。笔记按学号保存在 API 数据库中，使用同一学号即可继续查看和管理。

## 使用校园活动日历

项目提供虚构的示例活动。离线浏览器演示可查看并筛选本地样例，收藏保存在当前浏览器中；连接校园 API 后，活动及收藏会保存在本地 SQLite 数据库。要使用 API 模式，先按“可选 API 服务”中的命令启动 API，再在另一个终端启动设置了 `VITE_API_BASE_URL` 的 Web H5。

在“校园活动”页面设置开始和结束日期，可筛选该日期范围内的活动。点击活动上的“收藏”可保存感兴趣的活动，再次点击“已收藏”可取消收藏。活动收藏按当前学号保存在 API 的本地 SQLite 数据库中；刷新页面或重新打开后，使用同一学号即可继续查看和管理收藏。

## 预览并导出作业截止日历

作业截止日历从 Web H5 的“事项日程”导出，与“课程作业”看板分开管理。冷启动体验无需 API：在仓库根目录运行 `cd web-h5 && npm ci && npm run dev`，打开终端显示的网址。也可直接打开[浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/)。若要从空白浏览器数据开始，可使用无痕窗口或清除该站点数据；`demo-001` 在没有已保存数据时会显示虚构示例事项。

1. 打开“事项日程”，在“导入课程作业 CSV”中选择[示例作业 CSV](examples/assignments/coursework.csv)，点击“导入 CSV（替换当前学号的清单）”。此操作会替换当前学号的事项清单；示例文件包含三项带课程、截止时间和备注的虚构作业/考试。
2. 核对列表及日历预览中的标题、课程和截止日期/时间。默认勾选未完成事项；勾选或取消勾选单项，确认预览随所选事项更新；取消全部勾选时，应显示尚未选择事项的提示。确认需要导出的事项后，点击“导出已选择截止事项 (.ics)”。
3. 浏览器会下载 `coursework-deadlines.ics`。在 iOS 上可从“文件”或邮件打开文件并按提示添加到目标日历；使用 Google Calendar 时，可在电脑网页版打开“设置 → 导入和导出”，选择该文件和目标日历后导入。其他日历应用可使用其 `.ics` 导入功能。导入后抽查单项和列表中的日期、时间及课程；第三方应用的预览和选项因设备、版本而异。

截止时间按运行 Web H5 的浏览器本地时区解释；事项日程没有独立时区设置。导出前核对设备的日期与时间设置中的时区，并确认目标日历所用时区。带具体时间的事件在 `.ics` 中以 UTC 保存，导入后日历会按其时区显示，因此文件中的 UTC 日期可能与列表日期不同；这是时区换算，不一定是日期错误。没有 `due_at` 的旧式日期截止项会导出为全天事件。导入后请以目标日历中显示的本地时间为准核对。

## 将课表导入手机日历

这里有两种独立的导出来源：无需校园账号或 API 的本地学期课表，以及按学号读取服务端个人课表的 API 流程。选择“学期预览”中的周次只会切换本地预览；“下载本地课表 (.ics)”会导出整个设置学期内的本地课程，不是仅导出当前预览周。服务端个人课表按所选教学周导出，见下文。

### 无需校园账号的本地学期课表

此流程适合从 CSV 或手动录入课程后生成整学期 `.ics`，不读取服务端个人课表，不需要校园账号、学号或 API。首次在新环境运行需 Node.js 22、npm 和依赖安装；安装依赖时需要能够访问 npm registry，之后本地课表的录入、保存和导出不调用校园 API。

1. 在仓库根目录启动 Web H5：

   ```bash
   cd web-h5 && npm ci && npm run dev
   ```

   打开终端显示的网址，进入“我的课表”。请不要为此流程设置 `VITE_API_BASE_URL`；若浏览器显示服务端个人课表不可用，可忽略该提示并使用页面下方的本地“导入或更新课表”“学期设置”和“学期预览”区域。
2. 在“学期设置”填写第 1 教学周周一、学期结束日、教学周数和时区，然后点“保存学期设置”。开始日期必须是周一，课程单双周及指定周次都从该周起算；例如本地样例以 `2026-09-07`（周一）为第 1 教学周开始日。周数应填写学校课程表采用的教学周数（1 到 52）。时区默认取运行 H5 的浏览器时区；下拉列表提供该浏览器时区和若干常见时区，选课程当地使用的时区。若所需时区不在列表中，目前没有自由输入框，可先将浏览器/系统时区设为目标时区并重新加载页面，再选择浏览器时区。
3. 选择[本地课表示例 CSV](examples/timetable_calendar/local-semester.csv)。页面会自动匹配中文列名；确认课程、星期、开始/结束时间、教室和教学周映射无误后，点击“导入并保存课表”。课程周次可填 `每周`、连续周次范围（如 `1-16`）、指定周次（如 `1-4,6,8-16`）、`单周` 或 `双周`。含逗号的指定周次在 CSV 中要像示例一样用双引号包起来。也可在“课程”区域手动添加或修改课程。
4. 核对“学期预览”中的课程日期、地点和周次；需要排除停课或考试日期时，可在“考试与假期例外”中添加例外日，该日期的所有本地课程都会从预览及导出中排除。再次导入 CSV 会替换当前浏览器的本地课程，并清空已有例外日期；它不会改动服务端课表。
5. 点击“下载本地课表 (.ics)”。文件名为 `class-timetable-<学期开始日期>-<学期结束日期>.ics`；页面会显示导出的本地课程事件数量和时区。文件包含该学期内符合每周/单双周/指定周次的课程及地点，并按所选时区写入课程开始和结束时间。空学期、没有可导出课程日期或指定周次超过学期周数时不会生成有效文件。

课程和学期设置保存在当前浏览器该网站的 `localStorage` 中；换浏览器、设备或网站来源不会自动共享，清除该站点数据也会删除本地课表。下载的 `.ics` 是一次性快照，后续课程或停课调整不会自动同步到已经导入的日历。

### 从校园助手按所选教学周导出个人课表

首次在新电脑运行时，准备 Python 3.12、Node.js 22 和 npm，并使用 Bash（macOS、Linux 或 WSL）。打开两个终端，在第一个终端的仓库根目录安装依赖并启动 API：

```bash
python -m pip install -r server/requirements.txt
CAMPUS_DB_PATH=.campus-data/campus.sqlite3 CAMPUS_CORS_ORIGINS=http://127.0.0.1:5173 python -m uvicorn server.main:app --host 127.0.0.1 --port 8000
```

在第二个终端启动 Web H5：

```bash
cd web-h5
npm ci
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

打开 `http://127.0.0.1:5173`，在页面顶部填写学号（新数据库可用示例学号 `demo-001`），进入“我的课表”，等待课表加载并核对学期日期、时区和课程。若页面显示尚未设置该学号的课表，请改用已有课表的学号。然后在“学期预览”的“教学周”选择器中选定周次，核对该周预览；在“个人课表日历导出”中选择上课提醒，再按页面提供的所选教学周导出操作下载 `.ics` 文件。无需手动拼接 API 地址或运行 `curl`。

教学周从 1 开始：第 1 周是学期开始日所在周（从该周周一算起），第 2 周是下一个周一开始的一周。导出的课程限制在学期起止日期内，并遵循课程的单双周、指定周次、调课和停课安排。

也可以在真实校园助手中输入“请把我的课表导出为日历文件”或“导出我的课表 ICS”。使用 H5 时先在页面填写学生学号；直接调用助手接口时，请在请求中提供 `student_id`。助手读取该学号已有的当前学期课表，生成整学期 ICS 并返回下载地址；此操作只导出数据，不会新增、修改或删除课表内容。当前学期没有课程时，助手会提示“当前课表没有课程，暂无可导出的课程。”；若课程缺少开始或结束上课时间，会提示“课程缺少完整的上课时间，请补充开始时间和结束时间后再导出。”补齐课表后即可重试。

若所选周没有实际课程、周次超出学期范围或学号尚未设置学期课表，页面会显示相应提示；请检查所选周次和课表资料后重试。

### 教学周怎么算

学期开始日所在周为第 1 周，每周从周一开始，到周日结束。只导出学期起止日期内（含首尾两天）的课程。例如，周三开学时，当周周一、周二的课程不会导出，下一个周一就进入第 2 周。假期或停课不会改变后续周次。

“教学周”按学期周次填写，不按全年日历周数计算：

- **每周**：明确填写 `每周`（`weekly`），表示每个教学周都按指定星期上课；教学周不可留空，系统不会把缺失值默认成每周。
- **单双周**：填 `单周`（`odd`）表示第 1、3、5… 周，填 `双周`（`even`）表示第 2、4、6… 周。
- **指定周**：可用逗号分隔周次和范围，例如 `1-4,6` 表示第 1 至 4 周和第 6 周。周次从 1 开始，不能超过学期设置的教学周数。

### 导入 `.ics` 文件

- 将 `.ics` 下载到手机，或先下载到电脑再通过文件传输、邮件等方式发送到手机。
- **iPhone / iPad（Apple 日历）**：在“文件”的“下载项”中找到并点开 `.ics` 文件；按系统显示的预览或添加选项，将日程加入目标日历。若通过邮件或其他应用收到文件，也可从该应用打开后按提示添加。按钮名称或可用操作可能随系统版本不同。
- **Android**：在“文件”或“下载内容”中点开 `.ics`；如果系统提供应用选择，使用支持导入的日历应用并按提示确认。手机日历应用不支持文件导入时，可改用下方 Google 日历网页版导入。
- **Google 日历**：在电脑浏览器打开 Google 日历，进入“设置 → 导入和导出”，选择 `.ics` 文件及目标日历并导入；手机端登录同一 Google 账号、开启日历同步并勾选该日历即可查看。导入不需要校园账号。

导入后请核对日程的日期、时间和目标日历的时区。课程日程还应核对地点。时区不同时，客户端可能按目标时区换算显示。`.ics` 文件记录导出时的日程，后续变更需要重新导出并手工导入。可使用单独的日历并在重新导入前删除旧日程，以免重复。

### 按日期范围导出在线自习安排

此功能导出 Web H5 的“自习计划”中按当前学号保存到 API 的安排。首次运行需 Python 3.12、Node.js 22 和 npm。在仓库根目录安装 API 运行依赖并启动服务。API 默认使用 `.campus-data/campus.sqlite3`，也可通过 `CAMPUS_DB_PATH` 指定数据库路径。

```bash
python -m pip install -r server/requirements.txt
python -m uvicorn server.main:app --reload --host 127.0.0.1 --port 8000
```

另开终端，从仓库根目录进入 `web-h5`，安装锁定的前端依赖并启动连接该 API 的 Web H5。

```bash
cd web-h5
npm ci
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

1. 打开 `http://127.0.0.1:5173`，在页面顶部填写学号。新数据库可使用示例身份 `demo-001`。从导航栏打开“自习计划”。
2. 在“安排自习”表单中填写任务、日期、开始时间和结束时间，再点击“保存计划”。看到保存成功后即可导出这条安排。
3. 填写“导出开始日期”和“导出结束日期”，点击“导出自习计划日历 (.ics)”。日期范围包含首尾两天，下载文件名为 `study-plans-<开始日期>-<结束日期>.ics`。页面显示写入文件的浏览器时区，例如 `Asia/Shanghai`。空范围会显示“所选日期范围内没有自习计划，未生成日历文件。”
4. 下载后，按手机或 Google 日历客户端的步骤添加日程。详见[导入 `.ics` 文件](#导入-ics-文件)。

同一条安排重新导出时保留原 UID。重复导入时，更新或去重由目标日历客户端决定。

#### 在线自习日历导出冒烟

在仓库根目录使用 Python 3.12 在 `$TMPDIR`（未设置时为 `/tmp`）创建虚拟环境，并在同一环境中安装 API 与冒烟依赖、运行脚本；再用 Node.js 22 安装 Web H5 依赖。`PLAYWRIGHT_BROWSERS_PATH` 指向与锁定版 Playwright 兼容的 Chromium 缓存。示例使用 Linux 默认缓存，也可设置 `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` 指向已安装的 Chromium 或 `chrome-headless-shell`。

```bash
export SMOKE_VENV="${TMPDIR:-/tmp}/campus-study-calendar-venv"
python3 -m venv "$SMOKE_VENV"
source "$SMOKE_VENV/bin/activate"
python3 -m pip install -r server/requirements.txt -r scripts/requirements-course-calendar-smoke.txt
npm --prefix web-h5 ci
PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}" \
  python3 scripts/smoke_campus_study_calendar.py
```

脚本启动本地 FastAPI 和 Vite，在 `$TMPDIR`（Linux 默认为 `/tmp`）下创建独立的 SQLite 数据库，结束时删除其临时目录。脚本通过 Chromium 在真实页面保存三条不同日期的安排，筛选并下载其中两条，另检查空范围不下载；再用 `icalendar` 核对中文任务、起止时间、时区和稳定 UID，并确认导出前后 API 记录不变。截图、两个 `.ics` 文件和完整执行/API/Vite 日志保存在控制台打印的 `campus-study-calendar-smoke-*` 目录，默认也位于 `$TMPDIR` 下。可设置 `CAMPUS_STUDY_CALENDAR_SMOKE_EVIDENCE_DIR` 自定义证据目录。

### 将本周安排复制到下一周

“复制到下一周”只复制“自习计划”中已经保存的自习安排，不会复制每周课程或课程表。先按上文启动 API 和 Web H5，并使用保存这些安排的学号登录。

1. 打开“自习计划”（页面标题为“课表空档与自习计划”），选择要复制的本周周一日期。先在“安排自习”中完成新增或编辑，并逐条点击“保存计划”，确认本周列表显示完整。
2. 点击“复制到下一周”。页面会以紧邻的下一周为目标周，列出本次准备复制的安排供预览。
3. 在预览中核对日期、任务、开始时间和结束时间。取消选择不需要复制的条目；需要改变内容时，直接调整预览中的可编辑字段。
4. 点击“统一保存”提交选中的安排。保存完成后切换到下一周，或刷新页面，确认新安排已经出现在目标周。
5. 需要导入手机日历时，把“导出开始日期”和“导出结束日期”设为目标周的起止日期，点击“导出自习计划日历 (.ics)”，再按[导入 `.ics` 文件](#导入-ics-文件)中的步骤添加日程。

### 按周导出本地课程与自习

这与上面的整学期“我的课表”导出不同：它导出浏览器中手动整理或通过 CSV 导入的每周课程，以及所选周内安排的自习，不需要启动 API。要从干净环境体验，在仓库根目录运行：

```bash
cd web-h5 && npm ci && npm run dev
```

在浏览器中打开“自习计划”（页面标题为“课表空档与自习计划”），于“课程 CSV 文件”导入课程，或在“每周课程”表格中手动添加和修改。CSV 至少包含以下表头；星期 `1` 到 `7` 分别表示周一到周日，时间使用 `HH:MM`，结束时间须晚于开始时间，课程名称不能为空：

```csv
weekday,start,end,room,course
1,08:00,09:35,教学楼 A101,数据素养
```

导入 CSV 会替换浏览器中已有的每周课程。选择“选择周起始日期”后，日期会自动归到该周周一；点击“导出本周日历 (.ics)”即可下载该周周一至周日的课程和自习，文件名为 `study-plan-YYYY-MM-DD.ics`（日期为周一）。随后可按上面的 `.ics` 导入说明添加到手机或 Google 日历。

## 查询课表中的连续自习时段

在 Web H5 的“我的课表”中打开“学期预览”，选择教学周并查看周视图；在连续自习时段查询中填写起止日期、每天可安排的开始和结束时间，以及最短连续时长。结果会列出该日期范围内不与个人课程重叠、且达到最短时长的空档。查询读取当前学号的个人学期课表，不会另建一份课程表，也不代替或重复 `.ics` 导出。

例如，示例课表中周一 `09:00–10:30` 有“数据素养”，周三 `14:00–15:30` 有单周课程“星图设计”。将日期范围设为 `2026-09-07` 至 `2026-09-13`，每天可安排时间设为 `08:00–18:00`，最短连续时长设为 `90` 分钟：周一会列出 `10:30–18:00`（450 分钟），不会列出只有 60 分钟的 `08:00–09:00`。把范围切换到下一教学周 `2026-09-14` 至 `2026-09-20` 后，周三的单周课程不再占用时段，查询结果也会相应变化。切换教学周后，课程会按该周的单双周、指定周次以及停课或调课安排重新计算。

空档仅表示当前个人课表中没有课程，不代表图书馆、自习室或其他地点有空教室或座位。

## 检查课表时间冲突

如需检查某一周的课表，在 Web H5 打开“我的课表”，在“按周预览与导出”区域从“服务端教学周”选择器选定周次，再点击“预览所选周”。该周的检查结果会说明是否存在时间冲突；若该周没有课程，会明确说明所选周无课程，不会将空周与整学期无冲突混为一谈。点击“复制中文报告”即可复制所选周的检查报告，再粘贴到聊天、邮件或文档中。检查其他周时，选择目标教学周并重新预览。

课表冲突检查读取服务端保存的当前学期课表，需要先启动 API 和连接 API 的 Web H5。按上文安装依赖后，在第一个终端的仓库根目录启动 API：

```bash
python -m uvicorn server.main:app --reload --host 127.0.0.1 --port 8000
```

再打开第二个终端，启动 H5：

```bash
cd web-h5
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

在浏览器打开 Vite 显示的地址，在页面顶部填写学号（示例身份为 `demo-001`），打开“我的课表”。在“按周预览与导出”区域选择服务端教学周并点击“预览所选周”，再查看该周的“课程时间冲突”结果。冲突详情包括日期、星期、重叠时段、课程完整起止时间和地点；无冲突时会明确报告所选周无冲突，该周没有课程时会显示空周说明。点击“复制中文报告”可复制该周结果。切换教学周后重新预览即可检查其他周。

每次周检查只涵盖所选教学周内、且在学期起止日期范围内的真实上课日期；系统会根据每门课的教学周、单双周和调课安排展开日期。冲突按同一天的实际起止时刻判断：两段时间有交集才算冲突，上一节课结束时间等于下一节课开始时间的相邻课程不算冲突；当前课表没有统一的节次编号，因此不会根据第几节课推断冲突。一个冲突条目表示一对在某个日期重叠的课程，跨多个日期会分别列出。

离线演示（未设置 `VITE_API_BASE_URL`）不会进行服务端冲突检查，也不会用浏览器“自习计划”中的本地课表推断冲突，页面会提示“离线模式不提供服务端课表冲突检查；本地课表不会用于推断冲突。”

也可以直接调用 API 查询示例学号 `demo-001` 的整学期冲突；此接口示例不按 H5 中选定的教学周筛选：

```bash
curl --fail --show-error --silent \
  'http://localhost:8000/api/course-calendar/conflicts?student_id=demo-001'
```

成功响应的结构如下（`semester` 中还会返回学期名称、起止日期和时区）：

```json
{
  "semester": {
    "name": "2026 秋季学期",
    "start": "2026-09-07",
    "end": "2027-01-15",
    "time_zone": "Asia/Shanghai"
  },
  "conflict_count": 1,
  "conflicts": [
    {
      "date": "2026-09-07",
      "weekday": 1,
      "overlap_start": "09:30",
      "overlap_end": "10:00",
      "courses": [
        {"title": "课程甲", "start": "09:00", "end": "10:00", "location": "教学楼 A101"},
        {"title": "课程乙", "start": "09:30", "end": "10:30", "location": "教学楼 B202"}
      ]
    }
  ]
}
```

`conflict_count` 是 `conflicts` 条目的数量；每项的 `date` 使用 `YYYY-MM-DD`，`weekday` 使用 ISO 星期编号（周一为 `1`，周日为 `7`），`overlap_start` 和 `overlap_end` 是实际重叠时段，`courses` 列出发生重叠的课程及其完整时段和地点。整学期无冲突时 API 返回 `conflict_count: 0` 和空数组 `conflicts: []`；按周检查时，界面会针对所选周说明无冲突，若该周没有课程则单独说明为空周。学号没有当前学期课表时，API 返回 HTTP 404，`detail` 为“该学生尚未设置当前学期课表。”；API 不可用或请求失败时，页面提示“暂时无法读取服务端冲突结果，无法确认是否存在冲突。”

在仓库根目录运行以下冒烟脚本，可在临时数据库和随机端口中启动真实 FastAPI 服务并验证冲突流程。脚本会检查跨周重复冲突、相邻课程不误报、无冲突和无课程提示，以及聊天结果的课程排序和冲突展示：

```bash
python scripts/smoke_schedule_conflicts.py
```

## 查询空闲教室

在微信开发者工具中导入仓库并连接校园 API 后，从小程序首页点击“查找空闲教室”进入查询页。选择日期、开始和结束时间，可选校区及教室类型；在“最低容量”填写所需人数，留空表示不限。点击“查找可用教室”后，结果只包含座位数不少于所填人数、且整个时段都空闲的教室；系统也会避开本人课程和已登记的教室占用。

也可直接调用 API。例如，查询示例学号 `demo-001` 在 2027 年 3 月 1 日 09:00–10:00 可使用且至少有 40 个座位的教室：

```bash
curl 'http://localhost:8000/api/room-finder?student_id=demo-001&date=2027-03-01&start=09:00&end=10:00&min_capacity=40'
```

日期使用 `YYYY-MM-DD`，时刻使用 `HH:MM`；`min_capacity` 是可选参数，取值为 1–1000，省略时不按容量筛选。没有匹配结果时，小程序会提示“当前条件下没有可用教室”，并建议降低最低容量或调整校区、教室类型和空闲时段；若所选时间与本人课程冲突，也会显示冲突课程和时段，换一个时间后再查。

## 聊天命令

启动 API 后，可用 `curl` 向校园助手发送中文问题。请求需要提供演示学号，响应会返回回答和可用的结构化数据：

```bash
curl --fail --silent http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"图书馆借阅期限","student_id":"demo-001"}'

curl --fail --silent http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"请查询我本周的课表","student_id":"demo-001"}'

curl --fail --silent http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"下一节什么课","student_id":"demo-001"}'

curl --fail --silent http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"下节课在哪？","student_id":"demo-001"}'

curl --fail --silent http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"帮我搜索数据素养课程的上课时间和地点","student_id":"demo-001"}'

curl --fail --silent http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"请搜索林知远老师的课程安排","student_id":"demo-001"}'
```

课程或教师搜索只会查询请求中 `student_id` 对应的个人课表；找到匹配项时，会列出课程、教师、星期、起止时间和地点。将示例中的课程名或教师姓名换成课表中的实际名称即可；没有匹配项时，助手会说明未找到结果并建议尝试课程名、教师姓名、星期、时间或地点关键词。未填写学号时，助手会提示先提供演示学号；没有匹配资料时，会明确说明无法回答。API 的完整请求格式可在
`http://localhost:8000/docs` 查看。

也可以直接问“下一节什么课”“下节课在哪”或“今天还有下一节课吗？”。助手会根据当前日期和时间，结合当前学期的起止日期、课程星期及教学周安排查找下一次实际课程，并列出课程名称、明确日期、开始和结束时间及地点。教学周以学期开始日所在周为第 1 周（周一至周日），再按课表已有的每周、单周、双周或指定周次规则筛选；今天没有后续课程时会继续查找学期范围内的下一次课程。正在进行的课程会单独标出；课表缺少地点时会提示未提供，不会推测教室。若最早时段有重叠课程，会一并列出并提示核对冲突。

安装 API 依赖后，在仓库根目录运行下面的命令，可实跑下一节课查询：

```bash
python -m pip install -r server/requirements.txt
python scripts/smoke_next_class.py
```

该脚本会在随机本机端口启动真实 API，通过 `/api/chat` 验证助手分发、个人课表读取和回复生成，并回归周课表查询、冲突检查及 ICS 导出。测试数据和 SQLite 数据库仅写入 `$TMPDIR` 下的临时目录，脚本用注入的验证时钟覆盖当日、跨日、单双周和正在上课场景，不修改系统时钟；结束后会关闭服务并清理数据。

## API 与小程序

- `POST /api/chat` 根据校园政策资料和工具结果回答问题。示例请求如下：

  ```bash
  curl http://localhost:8000/api/chat -H 'Content-Type: application/json' \
    -d '{"message":"图书馆借阅期限","student_id":"demo-001"}'
  ```

  也可以通过真实助手入口用中文查询每周课表。请求中需提供学号；例如查询示例学号 `demo-001`：

  ```bash
  curl http://localhost:8000/api/chat -H 'Content-Type: application/json' \
    -d '{"message":"请查询我本周的课表","student_id":"demo-001"}'
  ```

  助手会按星期一至星期日、每天按开始时间升序列出安排。若查询结果为空，会明确说明未查询到符合条件的课程或考试安排；课表冲突会另行检查：有重叠时列出日期、相关课程及重叠时段，无重叠时说明未发现课表冲突，尚未设置学期课表时则说明无法检查。响应中的 `data.items` 包含课表安排；未提供学号时，助手会提示先填写演示学号。

- `POST /api/tools/{name}` 提供课程安排、教室、研讨间、失物招领和政策查询工具。更多请求格式可查看 OpenAPI 文档。
- `/api/community/posts` 支持社区帖子的标签筛选、发布、点赞和评论。
- 二手教材页面支持发布、搜索、预订和线下交接。启动 API 后，可在 `web-h5` 目录运行 `VITE_API_BASE_URL=http://localhost:8000 npm run dev`，并用 `python -m smart_campus_assistant.textbook_exchange.smoke --base-url http://localhost:8000` 验证流程。
- 导入仓库根目录至微信开发者工具即可体验小程序。聊天默认离线运行。若要连接本地 API，可在开发者工具控制台执行 `wx.setStorageSync('campusApiBase', 'http://localhost:8000')` 并重新打开聊天。物理设备需要配置获批的 HTTPS 请求域名。小程序使用固定的演示学号。

可通过 `CAMPUS_DB_PATH` 指定数据库位置，并通过 `CAMPUS_CORS_ORIGINS` 配置允许的浏览器来源。配置 `OPENAI_API_KEY` 和 `CAMPUS_CHAT_MODEL` 后可启用模型辅助的工具选择；配置 `CAMPUS_EMBEDDING_MODEL` 可启用语义检索。`OPENAI_BASE_URL` 用于选择兼容的服务提供方。演示身份使用学号模拟，实际部署需配置身份验证和访问控制。

## 生产构建与日历冒烟检查

在仓库根目录执行以下命令可完成前端 TypeScript 检查和生产构建。构建产物位于 `web-h5/dist`：

```bash
cd web-h5
npm ci
npm run build
```

若只需验证真实助手的课表 ICS 导出，可在仓库根目录运行轻量冒烟脚本：

```bash
python -m pip install -r server/requirements.txt
python scripts/smoke_schedule_ics_export.py
```

脚本会启动绑定本机回环地址的真实 API，在系统临时目录创建隔离的 SQLite 数据库和虚构测试课表，调用助手导出并核验返回的下载地址及 ICS 内容；不需要启动已有 API、Web H5 或安装浏览器。测试结束后 API 会关闭，临时目录及其中数据会自动清理，不会改动 `.campus-data/` 中的个人数据。

完整课表日历冒烟检查会启动真实的本地 API 和浏览器页面，通过界面下载 `.ics` 文件，并核对课程日期、单双周和指定周次、调课与停课、课程名称、时段、地点及时区；API 导出另核对提前 30 分钟提醒。该检查使用临时数据库和临时导出文件，不会覆盖本地演示数据。在仓库根目录执行以下命令；已有兼容的浏览器缓存或已配置下述可执行文件路径时，可跳过浏览器安装命令：

```bash
python -m pip install -r server/requirements.txt -r scripts/requirements-course-calendar-smoke.txt
cd web-h5
npm ci
npx playwright install chromium
cd ..
python scripts/smoke_course_calendar_export.py
```

运行前需有与项目 Playwright 版本兼容的 Chromium 缓存，或将 `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` 设为已安装的兼容 Chromium 或 `chrome-headless-shell` 可执行文件路径。未设置该变量时使用 Playwright 默认缓存。Python 依赖安装与脚本运行应使用同一解释器；脚本通过 `CAMPUS_PYTHON_EXECUTABLE` 将当前 Python 解释器传给 Playwright 启动 API，避免不同 Python 环境导致 API 启动失败。测试会解析下载的 `.ics`，并逐项核对真实接口课表及浏览器本地课表中的课程、时间、地点和时区，不使用 Mock 数据或跳过断言。

2026 年 12 月 16 日的真实应用验收结果为 `2 passed`：真实课表接口导出的 39 场课程，以及本地导入课表导出的 58 场课程，均通过 ICS 解析、课程内容、开始与结束时间、地点及 `Asia/Shanghai` 时区校验；仅 API 导出的 39 场课程校验了提前 30 分钟提醒，本地 58 场课程未做提醒校验。CI 基线提交 `fe45672b8f1198b5822762a585df700abb2ca8c1` 对应的 run `49644961797`（2026 年 12 月 15 日）全部成功；另一次历史失败运行的日志读取返回 HTTP 403，因此其首个失败步骤和根因仍未确认。完整验收记录见[课表日历导出验证记录](docs/course-calendar-export-validation.md)。

## CI 要求与本地复现

GitHub Actions 在推送到 `main`、针对 `main` 创建或更新拉取请求时运行，也支持手动触发。CI 使用 Ubuntu 托管运行器、Python 3.12 和 Node.js 22。前端按仓库根目录和 `web-h5` 各自的锁文件运行 `npm ci`，浏览器测试使用 `web-h5/.playwright-cache` 中的 Chromium。完整检查清单见 [CI 工作流](.github/workflows/ci.yml)。

先在仓库根目录安装 Python 依赖并运行后端基础检查和小程序类型检查。`backend` 作业的完整 Ruff 范围、专项 pytest 和冒烟用例见 [CI 工作流](.github/workflows/ci.yml)。

```bash
python -m pip install -r server/requirements-dev.txt -r scripts/requirements-course-calendar-smoke.txt
python -m ruff check server
python -m pytest -q server/tests
npm ci
npm run typecheck
```

进入 `web-h5` 运行 Vitest、CI 中的 Playwright 测试、TypeScript 检查和 Vite 生产构建。Playwright 自动启动 API 和 Vite，默认在 `web-h5/.playwright-data` 下使用按进程命名的 SQLite 文件。可通过 `CAMPUS_DB_PATH` 指定路径。

```bash
cd web-h5
npm ci
npm test
PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npx playwright install chromium
PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npm run test:browser -- \
  e2e/study-gap-planner.spec.ts e2e/course-files.spec.ts e2e/course-notes.spec.ts \
  e2e/grade-planner.spec.ts e2e/exam-study-planner.spec.ts e2e/campus-events.spec.ts \
  e2e/timetable-conflicts.spec.ts e2e/class-timetable.spec.ts
npm run build
```

构建结束后，从仓库根目录运行日历冒烟。绝对缓存路径可供脚本启动的子进程复用，作业日历预览还会复用已安装的依赖和生产构建。

```bash
cd ..
(
  export PLAYWRIGHT_BROWSERS_PATH="$PWD/web-h5/.playwright-cache"
  ASSIGNMENT_CALENDAR_PREVIEW_REUSE_PREPARED=1 bash scripts/smoke_assignment_calendar_preview.sh
  python scripts/smoke_course_calendar_export.py
  python scripts/smoke_timetable_calendar_export.py
  python scripts/smoke_campus_study_calendar.py
)
npm --prefix web-h5 run smoke:exam-itinerary
npm --prefix web-h5 run smoke:coursework-deadlines
npm --prefix web-h5 run smoke:study-sessions
```

`web` 作业在成功或失败后都会尝试上传 `assignment-calendar-preview-evidence` 和 `campus-study-calendar-evidence`，证据产物保留 7 天。推送到 `main` 或在 `main` 手动触发时，`web` 作业通过检查后上传 `web-h5/dist`，`pages` 作业在 `backend`、`miniprogram` 和 `web` 全部成功后部署该产物。

项目采用 MIT 许可证，见 [LICENSE](LICENSE)。
