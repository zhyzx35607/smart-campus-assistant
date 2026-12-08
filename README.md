# 星云大学 · Nebula University

Smart Campus Assistant v2.0 是一个虚构大学的开源校园服务平台。浏览器演示包含政策问答、课表和考试查询、按考试日期安排复习任务、每周自习规划、作业日程、空教室筛选、研讨间预约、失物招领和二手教材交换。学生可勾选每日复习进度，并在漏做后重新安排未完成任务。微信小程序可连接同一后端，也可独立体验本地问答。项目内的政策、人员、地点与演示记录均为虚构。

[浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/) · [English documentation](README.en.md) · [课表导入与手机日历](smart_campus_assistant/class_timetable/README.md) · [每周自习计划](smart_campus_assistant/timetable_planner/README.md) · [作业计划快速开始](smart_campus_assistant/assignment_planner/README.md)

## 浏览器与微信小程序

- H5 打开即可操作，无须登录、API 或模型密钥。离线预约及失物招领数据保存在当前浏览器。
- 本地开发 H5 时，在 `web-h5` 执行 `npm ci` 和 `npm run dev`。
- 在微信开发者工具中导入仓库根目录，使用公开配置的 `touristappid`。默认使用离线资料。在开发者工具的调试控制台执行 `wx.setStorageSync('campusApiBase', 'http://localhost:8000')` 后重新打开聊天页即可连接本地 API。开发工具可为本地联调关闭域名校验。真机需配置受信任的 HTTPS 请求域名。移除该存储项即可回到离线模式。聊天服务使用固定的演示学号。
- 学生可从个人中心打开“课表与手机日历”，导入 CSV、检查单双周和假期/考试例外，并下载带时区的整学期 `.ics`。课表保存在当前浏览器存储中；微信小程序发布方需将 GitHub Pages 域名加入 web-view 业务域名。

## 学生端考试复习计划

启动 API 和 H5 后，在页面顶部输入演示学号 `demo-001`，打开“考试复习”。从个人课程列表选择课程，填写考试日期、复习章节及各章节预计分钟数，再填写每周星期一至星期日每天可用于复习的分钟数并创建计划。系统按考试日期前的可用时间分配任务，同时显示每日总时长。如果时间不够，计划会保留未安排任务并显示缺口，学生可移除未完成任务或增加每周可用时间后重新安排。

例如，为“数据素养”期末考试（2027-01-15）创建计划，填写“数据采集与清洗”60 分钟、“数据分析”90 分钟、“可视化表达”90 分钟和“数据伦理”120 分钟，并按自己的安排填写一周七天的可用时长。创建后，首页的“今日复习”会列出当天任务。完成一项后勾选对应任务，进度会保存。某项任务过期未完成时，打开该计划并选择“重排未完成任务”，系统会保留已完成记录，只重新安排剩余任务；也可直接修改单项任务日期。刷新页面后可继续查看计划和完成状态。需要为另一门个人课程安排考试时，可重复创建独立计划。

复习计划保存在后端数据中，与每周课表及手机日历导出数据分开。此功能不会将复习任务写入 `.ics` 课表日历，也不依赖额外的通知或日历同步服务。

## 学生端考试复习计划

启动 API 和 H5 后，在页面顶部输入演示学号 `demo-001`，打开“考试复习”。从个人课程列表选择课程，填写考试日期、复习章节及各章节预计分钟数，再填写每周星期一至星期日每天可用于复习的分钟数并创建计划。系统按考试日期前的可用时间分配任务，同时显示每日总时长。如果时间不够，计划会保留未安排任务并显示缺口，学生可移除未完成任务或增加每周可用时间后重新安排。

例如，为“数据素养”期末考试（2027-01-15）创建计划，填写“数据采集与清洗”60 分钟、“数据分析”90 分钟、“可视化表达”90 分钟和“数据伦理”120 分钟，并按自己的安排填写一周七天的可用时长。创建后，首页的“今日复习”会列出当天任务。完成一项后勾选对应任务，进度会保存。某项任务过期未完成时，打开该计划并选择“重排未完成任务”，系统会保留已完成记录，只重新安排剩余任务；也可直接修改单项任务日期。刷新页面后可继续查看计划和完成状态。需要为另一门个人课程安排考试时，可重复创建独立计划。

复习计划保存在后端数据中，与每周课表及手机日历导出数据分开。此功能不会将复习任务写入 `.ics` 课表日历，也不依赖额外的通知或日历同步服务。

## 课程作业与截止时间

启动后端并配置浏览器版连接后，打开“课程作业”可按个人课程新增、编辑或删除作业，填写标题、截止日期时间、备注和可选提交链接。首页按今天、未来七天和已逾期分组显示待办，可按课程筛选。截止时间按录入设备的本地时区解释，API 以 UTC 时间戳保存，页面按当前设备时区显示。

勾选“完成”只记录学生在本应用中自行确认已完成，重新打开可撤销该记录。它不代表已在学校系统提交，也不会连接学校账号、抓取作业或同步教务平台；需要提交时可自行打开作业链接前往学校系统。

## 启动后端

需要 Python 3.12 和支持 FTS5 的 SQLite（标准 Python Docker 镜像已包含）。

```bash
python -m pip install -r server/requirements-dev.txt
python -m uvicorn server.main:app
```

也可运行 `docker compose up --build -d`。Compose 将数据库保存在命名卷中，默认使用 8000 端口。结束体验时运行 `docker compose down --remove-orphans`。

运行后可访问 [OpenAPI 文档](http://localhost:8000/docs)。以下示例使用公开的演示学号。

```bash
curl http://localhost:8000/api/chat -H 'Content-Type: application/json' \
  -d '{"message":"图书馆借阅期限","student_id":"demo-001"}'
```

另开终端启动学生端：

```bash
cd web-h5
npm ci
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

按页面提示在“考试复习”中创建、完成和重排计划。学生首页展示今日复习任务。复习计划使用独立的数据表保存，可通过 OpenAPI 文档查看相关接口。

- `POST /api/chat` 返回回答、来源条款以及适用时的结构化工具结果。检索使用 SQLite FTS5/BM25。缺乏证据时会明确说明。
- `POST /api/tools/{name}` 可直接调用课表、教室、研讨间、失物招领和政策检索工具。请求格式见 OpenAPI 文档。
- `/api/community/posts` 提供标签筛选、发帖、点赞和评论，内容审核使用确定性规则。
- 校园二手教材页面连接后端后，可发布和搜索教材、筛选可预约/已预约/已售教材、预约或取消，并由卖家释放预约或确认当面交接。发布记录与状态变更保存在 SQLite。演示身份沿用 `demo-001` 和 `demo-002`，没有单独的账号系统。
- 启动 API 后，在 `web-h5` 目录运行 `VITE_API_BASE_URL=http://localhost:8000 npm run dev` 可使用教材交换页面。可用 `python3 -m smart_campus_assistant.textbook_exchange.smoke --base-url http://localhost:8000` 演练发布、释放、再次预约和交接。
- `CAMPUS_DB_PATH` 用于指定数据库位置，`CAMPUS_CORS_ORIGINS` 接收以逗号分隔的浏览器源。
- 设置 `OPENAI_API_KEY` 和 `CAMPUS_CHAT_MODEL` 可启用兼容模型的工具选择。设置 `CAMPUS_EMBEDDING_MODEL` 可将向量检索与 BM25 结果通过 RRF 融合。兼容服务地址可通过 `OPENAI_BASE_URL` 配置。启用后，相关查询会发送给配置的服务。
- 当前部署使用演示学号模拟身份。接入真实校务数据前，部署方需配置身份验证与访问控制。

## 检查与发布

运行项目主要检查：

```bash
python3 -m pip install -r server/requirements-dev.txt
python3 -m ruff check server smart_campus_assistant/study_groups smart_campus_assistant/class_timetable smart_campus_assistant/exam_study_planner smart_campus_assistant/coursework_deadlines
python3 -m pytest -q server/tests
python3 -m pytest -q tests/test_textbook_exchange.py
python3 -m pytest -q smart_campus_assistant/class_timetable/test_timetable.py
npm ci
npm run typecheck
cd web-h5
npm ci
npm test
npm run build
npm run smoke:exam-planner
cd ..
python3 scripts/smoke-coursework-deadlines.py
```

浏览器冒烟测试会启动真实 API 和 H5，创建不同考试日期的计划，核对容量与缺口，完成任务后模拟逾期并主动重排，最后刷新页面检查保存状态。
课程作业冒烟测试会在两门个人课程中创建今天、未来七天和逾期事项，检查首页分组、课程筛选、链接、编辑删除、完成与服务重启后的状态恢复。

维护者在仓库 **Settings → Pages → Build and deployment** 中将来源选择为 **GitHub Actions**。通过全部 CI 检查的 `main` 推送会自动部署 H5。

维护者在仓库 **Settings → Pages → Build and deployment** 中将来源选择为 **GitHub Actions**。通过全部 CI 检查的 `main` 推送会自动部署 H5。

[MIT License](LICENSE)
