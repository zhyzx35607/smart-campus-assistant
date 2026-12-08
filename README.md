# 星云大学校园助手

星云大学校园助手是一个虚构大学的开源校园服务演示，包含校园问答、个人课表、考试复习、个人考试行程、课程作业、空教室、自习规划、研讨间预约、学习小组、失物招领和二手教材交换。浏览器端可离线体验部分功能，连接后端后可使用个人数据保存和协作服务。项目中的学校、地点、人员和演示数据均为虚构。

[打开浏览器演示](https://zhyzx35607.github.io/smart-campus-assistant/) · [英文文档](README.en.md) · [课表导入与手机日历](smart_campus_assistant/class_timetable/README.md) · [每周自习计划](smart_campus_assistant/timetable_planner/README.md) · [作业计划快速开始](smart_campus_assistant/assignment_planner/README.md)

## 功能亮点

- 学生可为个人课程登记考试日期、开始时间、时长、地点和备注，也可手动填写考试名称。首页显示最近一场考试和剩余天数，行程列表会指出实际时间重叠的考试。
- 考试行程打印版包含日期、时间、地点、备注和学生自填的携带物品，并注明内容由本人登记、仅供个人安排参考。
- 考试复习计划可按考试日期安排章节任务，记录完成情况并重排未完成内容。课程作业按课程记录截止日期、备注和可选提交链接，首页显示今天、未来七天和已逾期事项，可筛选课程、标记完成或重新打开。
- 个人课表、自习规划和手机日历导出可单独使用。校园服务还包括政策问答、空教室查询、研讨间预约、学习小组、失物招领和二手教材交换。
- 浏览器演示使用 `demo-001` 和 `demo-002` 切换学生身份。部分离线功能保存在当前浏览器，考试行程和其他 API 数据保存在本地 SQLite 数据库。

## 安装与运行

需要 Python 3.12、Node.js 22 和支持 FTS5 的 SQLite。以下单终端命令会安装依赖并启动 API 与学生网页：

```bash
set -e
python3 -m pip install -r server/requirements.txt
npm --prefix web-h5 ci
(
  python3 -m uvicorn server.main:app --host 127.0.0.1 --port 8000 &
  api_pid=$!
  trap 'kill "$api_pid"' EXIT
  cd web-h5
  VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev
)
```

打开终端显示的网址，在学号栏使用 `demo-001`。按 Ctrl+C 会停止网页并结束 API。也可用 `docker compose up --build -d` 单独启动后端，API 文档位于 <http://localhost:8000/docs>。

不连接 API 时，网页仍可体验问答、课表和部分本地功能，考试行程按学号保存在当前浏览器。连接 API 后，考试行程的新增、修改、删除和重启后保存使用 SQLite。默认数据库位于 `.campus-data/campus.sqlite3`，可通过 `CAMPUS_DB_PATH` 指定其他位置。

## 个人考试行程示例

启动 API 和网页后，在“考试行程”中为 `demo-001` 添加以下安排：

| 日期 | 考试 | 时间 | 地点 | 携带物品 |
| --- | --- | --- | --- | --- |
| 2027-01-15 | 数据素养期末考（数据素养） | 09:00–10:30 | 晨光教学楼 302 | 2B 铅笔、橡皮、直尺 |
| 2027-01-15 | 设计作品讲评（星图设计） | 10:00–11:00 | 星轨教学楼 204 | 作品草图、色卡 |
| 2027-01-16 | 协作写作测验（协作写作） | 14:00–15:00 | 星图教学楼 101 | 笔记本、黑色签字笔 |

前两场考试时间重叠，行程列表会同时显示双方信息。编辑第二场考试，将开始时间改为 10:30 后，重叠提示会消失。首页会显示尚未开始的最近一场考试及剩余天数。点击“打印考试行程”可在浏览器打印预览中检查中文、地点和分页，携带物品按个人需要填写。

添加考试时可从已有个人课程中选择课程，也可不选课程而填写考试名称。每场考试都可以单独编辑或删除。考试日期、时间和时长用于计算区间，结束时间等于下一场开始时间时不会提示重叠。

## 其他学生功能

### 考试复习计划

打开“考试复习”，选择个人课程并填写考试日期、复习章节、每章预计分钟数和一周七天的可用时间。计划会按考前时间分配任务，并展示每日计划时长。学生可记录完成进度、调整任务日期或重排未完成任务。复习计划与考试行程分别保存。

### 课程作业

在“课程作业”中为个人课程新增、编辑或删除作业，可填写标题、截止日期和时间、备注及可选提交链接。首页按截止先后分为今天、未来七天、已逾期和已完成，可按课程筛选；完成后可重新打开，事项会回到对应的待办分组。

截止时间以设备当前时区录入和显示，连接后端时以 UTC 保存。勾选“标记完成”只表示本人记录已完成，不表示作业已在学校系统提交。校园助手不会读取学校账号、抓取作业或同步学校系统中的提交状态。没有连接后端时，课程作业保存在当前浏览器；连接后端时，作业保存在本地 SQLite 数据库。

### 课表与校园服务

个人课表可手动编辑或导入 CSV，检查单双周和例外日期，并下载带时区的整学期 `.ics`。每周自习规划可根据课表空档查找时间。其他页面提供校园问答、空教室筛选、研讨间预约、学习小组、失物招领和二手教材交换。

微信小程序默认使用离线资料。连接本地 API 时，可在开发者工具调试控制台执行 `wx.setStorageSync('campusApiBase', 'http://localhost:8000')` 后重新打开聊天页。真机运行需配置受信任的 HTTPS 请求域名，发布小程序时需配置 H5 的 web-view 业务域名。

## 后端接口与配置

- `POST /api/chat` 返回回答、来源条款和适用时的结构化工具结果。检索使用 SQLite FTS5/BM25。
- `POST /api/tools/{name}` 提供课表、教室、研讨间、失物招领和政策检索工具。
- `/api/exam-itinerary` 提供按学生隔离的个人考试行程增删改查。
- `/api/community/posts` 提供标签筛选、发帖、点赞和评论。
- 校园二手教材页面连接 API 后可发布、搜索、预约和确认交接，数据保存在 SQLite。
- `CAMPUS_CORS_ORIGINS` 接收以逗号分隔的浏览器源。设置 `OPENAI_API_KEY` 和 `CAMPUS_CHAT_MODEL` 可启用兼容模型的工具选择；设置 `CAMPUS_EMBEDDING_MODEL` 可启用向量检索与 BM25 的融合。

当前演示使用学号模拟身份，没有独立登录系统。部署方接入真实校务数据前需配置身份验证和访问控制。

## 检查

运行 CI 使用的后端与前端检查：

个人考试行程冒烟脚本会启动隔离的 API 和浏览器，真实录入考试、检查冲突提示与首页展示、生成打印 PDF，并重启 API 验证数据持久化。

```bash
python3 -m pip install -r server/requirements-dev.txt
python3 -m ruff check server smart_campus_assistant/study_groups smart_campus_assistant/class_timetable smart_campus_assistant/exam_study_planner smart_campus_assistant/coursework_deadlines smart_campus_assistant/exam_itinerary
python3 -m pytest -q server/tests
python3 -m pytest -q tests/test_textbook_exchange.py
python3 -m pytest -q smart_campus_assistant/class_timetable/test_timetable.py
python3 -m pytest -q smart_campus_assistant/exam_itinerary/test_itinerary.py
npm ci
npm run typecheck
cd web-h5
npm ci
npm test
npm run build
npm run smoke:exam-planner
cd ..
python3 scripts/smoke-coursework-deadlines.py
python3 scripts/smoke-exam-itinerary.py
```

维护者可在 GitHub 仓库设置中将 Pages 发布来源设为 GitHub Actions。`main` 分支通过 CI 后会自动部署网页演示。

[MIT 许可证](LICENSE)
