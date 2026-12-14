# 首次体验示例作业日历

这里记录从无课表、无作业状态开始的首次体验流程。新 SQLite 数据库会载入 `demo-001` 的演示课表；使用 `first-use-001` 可获得没有预设课程的个人课表。按仓库根目录 [README.md](../../README.md) 中的说明启动 API 和 Web H5，并在学号栏填写 `first-use-001`。课程作业表单允许填写自己的课程名称，例如“自学课程”。

在“课程作业”页面点击“生成示例作业”，应用会通过 `POST /api/coursework/demo-samples` 载入三条示例。它们使用“示例课程”，截止日期相对于首次生成当天计算为第 2、4、7 天的 23:59（Asia/Shanghai）。页面的“仅移除示例作业”操作只清理这些示例，不会删除自己创建的作业。也可以用下面的请求检查同一流程，`8000` 替换为实际 API 地址：

```bash
curl -X POST http://127.0.0.1:8000/api/coursework/demo-samples \
  -H 'Content-Type: application/json' \
  -d '{"student_id":"first-use-001"}'

DUE_AT="$(python -c 'from datetime import datetime, timedelta; from zoneinfo import ZoneInfo; due = datetime.now(ZoneInfo("Asia/Shanghai")) + timedelta(days=1); print(due.replace(hour=23, minute=59, second=0, microsecond=0).isoformat())')"
curl -X POST http://127.0.0.1:8000/api/coursework \
  -H 'Content-Type: application/json' \
  -d "{\"student_id\":\"first-use-001\",\"course\":\"自学课程\",\"title\":\"我的第一项作业\",\"due_at\":\"${DUE_AT}\"}"

curl 'http://127.0.0.1:8000/api/coursework?student_id=first-use-001&time_zone=Asia%2FShanghai'
curl -OJ 'http://127.0.0.1:8000/api/coursework/export?student_id=first-use-001'

curl -X DELETE \
  'http://127.0.0.1:8000/api/coursework/demo-samples?student_id=first-use-001'
curl 'http://127.0.0.1:8000/api/coursework?student_id=first-use-001&time_zone=Asia%2FShanghai'
```

生成请求可重复发送，不会复制示例，也不会恢复已编辑的示例字段。导出返回 `coursework-deadlines.ics`，其中包含三条示例和刚创建的作业。删除请求只删除示例，最后一次列表请求应仍显示“我的第一项作业”。日期和标题由当前 API 的示例逻辑生成，不应把固定值复制到生产数据中。
