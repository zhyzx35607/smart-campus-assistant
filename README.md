# 星云大学校园助手

Smart Campus Assistant 是面向虚构大学的开源校园服务平台。浏览器端可体验校园政策问答、课程与考试查询、个人课表、空教室筛选、研讨间预约、失物招领、课程自习小组、二手教材交换和作业规划。微信小程序可连接同一后端，也可离线体验问答。项目内的政策、人员、地点和演示记录均为虚构。

[浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/) · [英文文档](README.en.md) · [个人课表与手机日历](smart_campus_assistant/class_timetable/README.md) · [每周自习计划](smart_campus_assistant/timetable_planner/README.md) · [作业计划快速开始](smart_campus_assistant/assignment_planner/README.md)

## 快速启动浏览器版

需要 Node.js 22。执行以下命令后，在终端显示的本地地址打开校园助手。

```bash
cd web-h5
npm ci
npm run dev
```

浏览器版的演示功能无需登录、后端或模型密钥。离线预约和失物招领记录保存在当前浏览器中。

## 个人课表与手机日历

在页面导航中打开“我的课表”，导入 CSV 或手动维护课程，设置学期日期、教学周数和校区时区。预览会按教学周、单双周和例外日期展开具体上课日期，并列出同日时间重叠的课程，不会自动删除或修改原课表。可按单门课程或整学期下载标准 `.ics` 文件，文件包含课程名称、教室、教师和课程详情链接，可导入手机或桌面日历。课表保存在当前浏览器中。仓库提供包含单双周与一次撞课的虚构学期样例和端到端冒烟脚本：

```bash
python3 scripts/smoke_course_calendar.py
```

也可运行 `python3 -m smart_campus_assistant.class_timetable --help` 查看简体中文命令行说明。

微信小程序发布方需将 GitHub Pages 域名加入 `web-view` 业务域名。

## 启动后端

需要 Python 3.12 和支持 FTS5 的 SQLite，标准 Python Docker 镜像已包含 FTS5。

```bash
python3 -m pip install -r server/requirements-dev.txt
python3 -m uvicorn server.main:app
```

也可使用 Docker Compose 启动：

```bash
docker compose up --build -d
```

Compose 默认使用 8000 端口，并将数据库保存在命名卷中。体验结束后运行 `docker compose down --remove-orphans`。

启动后可访问 [OpenAPI 文档](http://localhost:8000/docs)，或发送一条示例查询：

```bash
curl http://localhost:8000/api/chat -H 'Content-Type: application/json' \
  -d '{"message":"图书馆借阅期限","student_id":"demo-001"}'
```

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
python3 -m ruff check server smart_campus_assistant/study_groups smart_campus_assistant/class_timetable
python3 -m pytest -q server/tests
python3 -m pytest -q tests/test_textbook_exchange.py
python3 -m pytest -q smart_campus_assistant/class_timetable/test_timetable.py
npm ci
npm run typecheck
cd web-h5
npm ci
npm test
npm run build
```

维护者可在仓库 **Settings → Pages → Build and deployment** 中选择 **GitHub Actions** 作为发布来源。`main` 分支的 CI 检查通过后会自动部署浏览器版。

[MIT 许可证](LICENSE)
