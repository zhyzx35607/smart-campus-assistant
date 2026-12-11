# 星云大学校园助手

星云大学校园助手是面向虚构校园场景的开源服务平台，包含浏览器端演示、小程序和可选的 FastAPI 服务。示例中的课程、学生和校园记录均为虚构数据。浏览器端默认使用本地演示数据，无需登录或模型密钥即可体验。

[在线浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/) · [作业计划文档](smart_campus_assistant/assignment_planner/README.md) · [英文版说明](README.en.md)

## 功能

- 查询校园政策，查看课程与考试安排、空教室和研讨间。
- 在课程作业看板集中查看各课程作业，按截止时间筛选，调整优先级和完成状态。
- 为作业拆分可勾选的小步骤；看板、首页和课程详情会同步显示近期未完成作业及完成进度。
- 管理课程作业、截止日期、复习计划、考试行程和课表。
- 按课程记录课堂笔记，编辑标题、日期和正文，并按课程或关键词检索。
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

## 使用作业看板

1. 打开“课程作业”，点击“新增作业”，填写课程、标题、截止日期和时间，并选择高、中或低优先级。提交后，作业会进入相应的截止日期分组。
2. 在作业卡片中勾选完成状态；展开“执行步骤”可逐项勾选、添加或删除小步骤。看板会显示步骤进度，也可以直接标记整项作业完成。
3. 使用截止日期或课程筛选快速定位待办。首页近期未完成作业和“我的课表”中的课程详情会显示同一份数据，更新后保持同步。
4. 需要安排时间时，可从作业卡片进入“复习安排”，把作业拆成当天任务；也可以关联课程资料并从作业卡片直接打开附件。

浏览器演示可在本地直接使用，作业数据按学号保存在当前浏览器中。启动 API 并设置 `VITE_API_BASE_URL` 后，课程作业会写入本地 SQLite 数据库，便于验证前后端流程；清除站点数据或更换浏览器后，本地浏览器数据需要重新添加。

## 使用课程资料

1. 在“我的课表”的课程列表中，点击课程旁的“课程资料”；也可以直接打开导航栏中的“课程资料”，再选择课程。
2. 选择本地文件，指定“讲义”“作业附件”“复习资料”或“其他”，填写可选的简短备注，然后点击“添加资料”。同一门课程可以添加多份资料，并在列表中打开或删除。
3. 在“课程作业”中展开作业的“关联课程资料”，勾选这门课已有的一份或多份资料并保存。保存后可直接从作业卡片或课程资料列表打开相应文件；作业只能关联所属课程的资料。

文件内容、类型、备注和作业关联都保存在当前浏览器的 IndexedDB 中，刷新页面或重启浏览器后仍可使用，但不会同步到其他浏览器或设备。清除该站点的浏览器数据后，或更换浏览器、设备时，需要重新添加文件。

## 使用课堂笔记

课程笔记需要连接 API 保存。先按“快速开始”中的命令启动 API，再在另一个终端启动连接该 API 的 Web H5：

```bash
cd web-h5
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

打开页面后，在“我的课表”的课程卡片中点击“课程笔记”，即可查看该课程的笔记并新建笔记；也可以从导航栏打开“课程笔记”，选择课程后创建。填写标题、日期和正文并保存后，笔记会按日期整理。打开笔记可查看全文，也可编辑或删除。

在“课程笔记”页面选择课程或输入关键词，再点击“搜索”即可筛选。关键词匹配标题和正文。搜索结果可打开笔记，也可点击“返回课程表”跳转到对应课程。笔记按学号保存在 API 数据库中，使用同一学号即可继续查看和管理。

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
