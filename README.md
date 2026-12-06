# 星云大学 · Nebula University

Smart Campus Assistant v2.0 是一个虚构大学的开源校园服务平台。浏览器演示包含政策问答、课表和考试查询、空教室筛选、研讨间预约、教师答疑预约、失物招领，以及按截止日期规划作业。微信小程序可连接同一后端，也可独立体验本地问答。项目内的政策、人员、地点与演示记录均为虚构。

[浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/) · [English documentation](README.en.md) · [教师答疑预约](smart_campus_assistant/office_hours/README.md) · [课表导入与手机日历](smart_campus_assistant/class_timetable/README.md) · [每周自习计划](smart_campus_assistant/timetable_planner/README.md) · [作业计划快速开始](smart_campus_assistant/assignment_planner/README.md)

## 浏览器与微信小程序

- H5 打开即可操作，无须登录、API 或模型密钥。离线预约及失物招领数据保存在当前浏览器。
- 本地开发 H5 时，在 `web-h5` 执行 `npm ci` 和 `npm run dev`。
- 在微信开发者工具中导入仓库根目录，使用公开配置的 `touristappid`。默认使用离线资料。在开发者工具的调试控制台执行 `wx.setStorageSync('campusApiBase', 'http://localhost:8000')` 后重新打开聊天页即可连接本地 API。开发工具可为本地联调关闭域名校验。真机需配置受信任的 HTTPS 请求域名。移除该存储项即可回到离线模式。聊天服务使用固定的演示学号。
- 学生可从个人中心打开“课表与手机日历”，导入 CSV、检查单双周和假期/考试例外，并下载带时区的整学期 `.ics`。课表保存在当前浏览器存储中；微信小程序发布方需将 GitHub Pages 域名加入 web-view 业务域名。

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

- `POST /api/chat` 返回回答、来源条款以及适用时的结构化工具结果。检索使用 SQLite FTS5/BM25。缺乏证据时会明确说明。
- `POST /api/tools/{name}` 可直接调用课表、教室、研讨间、失物招领和政策检索工具。查阅 OpenAPI 获取请求格式。
- `/api/community/posts` 提供标签筛选、发帖、点赞与评论。合规过滤使用确定性规则。
- 校园二手教材页连接该 API 后可发布与搜索教材、筛选可预约/已预约/已售教材、预约或取消，并由卖家释放预约或确认当面交接。发布、预约和交接状态保存在 SQLite；演示身份沿用 `demo-001` 和 `demo-002`，没有另建账号系统。
- 教师答疑页连接同一 API 后，教师可发布课程答疑时段并查看预约，学生可按课程筛选、预约或取消，并查看自己的近期预约。无需邮件协调，时段和预约保存在 SQLite；H5 离线演示也可在当前浏览器内体验。
- 启动 API 后，在 `web-h5` 运行 `VITE_API_BASE_URL=http://localhost:8000 npm run dev` 可使用教材交换页。可用 `python -m smart_campus_assistant.textbook_exchange.smoke --base-url http://localhost:8000` 演练发布、释放、再次预约和交接。
- 可用 `python -m smart_campus_assistant.office_hours.smoke --base-url http://localhost:8000` 演练教师发布、学生预约、查看与取消。
- `CAMPUS_DB_PATH` 覆盖数据库位置，`CAMPUS_CORS_ORIGINS` 接收逗号分隔的浏览器源。
- 设置 `OPENAI_API_KEY` 以及 `CAMPUS_CHAT_MODEL` 可启用兼容模型的工具选择。设置 `CAMPUS_EMBEDDING_MODEL` 可将向量检索与 BM25 结果通过 RRF 融合。兼容服务可使用 `OPENAI_BASE_URL`。启用后相应的查询会发送给配置的服务。
- 此部署以演示学号模拟身份。使用实际校务数据前需由部署方接入身份验证与访问控制。

## 验证与发布

```bash
python -m ruff check server
python -m pytest -q server/tests
python -m pytest -q tests/test_textbook_exchange.py
npm ci
npm run typecheck
cd web-h5
npm ci
npm test
npm run build
```

维护者在仓库 **Settings → Pages → Build and deployment** 中将来源选择为 **GitHub Actions**。通过全部 CI 检查的 `main` 推送会自动部署 H5。

[MIT License](LICENSE)
