# 星云大学校园助手

星云大学校园助手是面向虚构校园场景的开源服务平台，包含浏览器端演示、小程序和可选的 FastAPI 服务。示例中的课程、学生和校园记录均为虚构数据。

[在线浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/) · [作业计划文档](smart_campus_assistant/assignment_planner/README.md) · [英文版说明](README.en.md)

## 功能

- 查询校园政策，查看课程与考试安排、空教室和研讨间。
- 管理课程作业、截止日期、复习安排、考试复习计划、考试行程和课表；复习安排可拆分为按日期执行、逐项勾选的任务。
- 发布失物招领、学习小组和二手教材信息。
- 按课程归档本地讲义、作业附件和复习资料，添加资料类型及备注，并将资料关联到作业。
- 使用微信小程序浏览示例信息，或连接可选的校园 API。

## 快速开始

浏览器演示无需登录、后端服务或模型密钥。在线体验可直接打开[浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/)。本地运行前端时，在仓库根目录执行：

```bash
cd web-h5
npm ci && npm run dev
```

随后打开终端显示的本地网址。若要启动 API，请使用 Python 3.12 和启用 FTS5 的 SQLite，在仓库根目录执行：

```bash
python -m pip install -r server/requirements-dev.txt
python -m uvicorn server.main:app --reload
```

需要连接本地 API 时，在另一个终端运行 `cd web-h5` 后执行 `VITE_API_BASE_URL=http://localhost:8000 npm run dev`。API 文档地址为 `http://localhost:8000/docs`。也可使用 `docker compose up --build -d` 启动 API，结束后运行 `docker compose down --remove-orphans`。

## 使用课程资料

1. 在“我的课表”的课程列表中，点击课程旁的“课程资料”；也可以直接打开导航栏中的“课程资料”，再选择课程。
2. 选择本地文件，指定“讲义”“作业附件”“复习资料”或“其他”，填写可选的简短备注，然后点击“添加资料”。同一门课程可以添加多份资料，并在列表中打开或删除。
3. 在“课程作业”中展开作业的“关联课程资料”，勾选这门课已有的一份或多份资料并保存。保存后可直接从作业卡片或课程资料列表打开相应文件；作业只能关联所属课程的资料。

文件内容、类型、备注和作业关联都保存在当前浏览器的 IndexedDB 中，刷新页面或重启浏览器后仍可使用，但不会同步到其他浏览器或设备。清除该站点的浏览器数据后，或更换浏览器、设备时，需要重新添加文件。

## 复习安排

启动 API 和 `web-h5` 后，在页面顶部的学号栏选择演示账号，打开“复习安排”。从已有的个人课表课程、课程作业、课表考试或个人考试中选择一项作为来源；考试日期或作业截止日期等基础资料会从已有记录读取，无需在复习安排里重新录入。给每个阶段填写任务名称、安排日期和预计分钟数，可以添加或移除阶段，然后点击“创建复习计划”。

例如，使用 `demo-001` 时可选择已有的“数据素养期末考”（2027-01-15），将复习拆成“整理重点”（2027-01-10，30 分钟）、“完成练习”（2027-01-12，45 分钟）和“查漏补缺”（2027-01-14，30 分钟）。创建后可按日期浏览当天任务，并逐项勾选或取消完成状态。首页“近期复习安排”会显示未来七天的任务并可直接勾选；打开“我的课表”，也可从“按日期查看复习任务”入口进入复习安排。

安排及完成状态保存在 API 使用的 SQLite 数据库中；重启 API 时继续使用同一数据库（默认路径为 `.campus-data/campus.sqlite3`），记录会保留。演示账号仅用于体验，实际部署应接入适当的身份认证。

“考试复习”是另一个独立工具：它让学生选择课程、填写考试日期和复习章节，再按每周可用时间自动拆分章节。它与这里按已有课程、作业或考试逐项设置阶段日期的“复习安排”相互独立。

## API 与小程序

- `POST /api/chat` 根据校园政策资料和工具结果回答问题。示例请求如下：

  ```bash
  curl http://localhost:8000/api/chat -H 'Content-Type: application/json' \
    -d '{"message":"图书馆借阅期限","student_id":"demo-001"}'
  ```

- `POST /api/tools/{name}` 提供课程安排、教室、研讨间、失物招领和政策查询工具。更多请求格式可查看 OpenAPI 文档。
- `/api/community/posts` 支持社区帖子的标签筛选、发布、点赞和评论。
- 二手教材页面支持发布、搜索、预订和线下交接。启动 API 后，可在 `web-h5` 目录运行 `VITE_API_BASE_URL=http://localhost:8000 npm run dev`，并用 `python -m smart_campus_assistant.textbook_exchange.smoke --base-url http://localhost:8000` 验证流程。
- 导入仓库根目录至微信开发者工具即可体验小程序。聊天默认离线运行。若要连接本地 API，可在开发者工具控制台执行 `wx.setStorageSync('campusApiBase', 'http://localhost:8000')` 并重新打开聊天。物理设备需要配置获批的 HTTPS 请求域名。小程序使用固定的演示学号。

可通过 `CAMPUS_DB_PATH` 指定数据库位置，并通过 `CAMPUS_CORS_ORIGINS` 配置允许的浏览器来源。配置 `OPENAI_API_KEY` 和 `CAMPUS_CHAT_MODEL` 后可启用模型辅助的工具选择；配置 `CAMPUS_EMBEDDING_MODEL` 可启用语义检索。`OPENAI_BASE_URL` 用于选择兼容的服务提供方。演示身份使用学号模拟，实际部署需配置身份验证和访问控制。

## 检查

```bash
python -m ruff check server
python -m pytest -q server/tests
npm ci && npm run typecheck
cd web-h5
npm ci
npm test
npm run build
```

项目采用 MIT 许可证，见 [LICENSE](LICENSE)。
