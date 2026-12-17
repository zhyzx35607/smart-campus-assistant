# 作业学习计划

首页最近待交作业和 **课程作业** 页面用于按课程记录作业、查看截止时间和更新完成状态。本文介绍的 **事项日程** 页面与 Python 命令行工具用于整理个人事项、拆分学习用时和导出日历；它们各自保存和读取数据，不会同步到首页的课程作业列表。

**事项日程** 将当前学号的清单保存在浏览器中。可添加作业或考试，填写课程、本地截止时间、预计用时、备注、优先级和检查步骤。即将截止、已逾期和已完成视图按截止时间排序；检查步骤和完成状态在刷新后保留。课程名称优先建议已有课表中的课程，也可直接填写其他课程。

勾选截止事项可将所选项目导出为包含具体时间的 `.ics` 日历事件。`demo-001` 示例学号显示虚构的初始清单。[`examples/assignments/coursework.csv`](../../examples/assignments/coursework.csv) 可从事项日程页面导入，支持可选的 `course`、`due_at`、`type`、`priority`、`notes` 字段，以及用竖线分隔的 `steps` 字段。

Python 命令行也可直接维护个人作业清单。新增、按课程筛选、修改截止日期、切换状态和导出截止提醒都写入同一个 JSON 文件；默认位置为 `~/.local/share/smart-campus-assistant/assignments.json`，也可用 `--store` 指定位置。下面的流程使用临时文件隔离数据，直接复制即可运行：

```bash
STORE="$(mktemp -d)/assignments.json"
DUE="$(python3 -c 'from datetime import date, timedelta; print(date.today() + timedelta(days=7))')"

# 空清单输出“没有符合条件的作业。”
python3 -m smart_campus_assistant.assignment_planner list --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner add \
  --title '实验报告' --course '数据结构' --deadline "$DUE" \
  --estimated-minutes 120 --store "$STORE"
ASSIGNMENT_ID="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1], encoding="utf-8"))[-1]["assignment_id"])' "$STORE")"

# --upcoming 默认查看未来 7 天，也可指定天数；范围包含今天和最后一天
python3 -m smart_campus_assistant.assignment_planner list --course '数据结构' --upcoming --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner list --upcoming 14 --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner edit "$ASSIGNMENT_ID" --deadline "$DUE" --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner done "$ASSIGNMENT_ID" --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner list --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner list --all --store "$STORE"
python3 -m smart_campus_assistant.assignment_planner export --out "$(mktemp -d)/assignments.ics" --course '数据结构' --include-completed --store "$STORE"
```

`done` 会标记完成，默认 `list` 隐藏已完成项目，`list --all` 显示完整清单。作业编号来自 `add` 输出，并会在保存和再次读取后保持不变。

旧版学习时间分配命令仍可读取 CSV 中的 `title`、`deadline`、`estimated_minutes` 和可选的 `completed_minutes` 列，按截止日期将剩余用时分配到每天的学习计划中，并显示未能安排的用时。它导出的 `.ics` 是按日期提醒的学习计划，不设置具体时间：

```bash
python -m smart_campus_assistant.assignment_planner examples/assignments/coursework.csv --daily-minutes 90 --out /tmp/study-plan.ics
```

在 `web-h5` 目录运行 `npm ci` 和 `npm run dev` 可启动界面。已有前端模型检查使用 `npm test -- --run src/assignment_planner.test.ts`；Python 模型检查在仓库根目录运行 `python -m unittest smart_campus_assistant.assignment_planner.test_assignment_planner`。

在仓库根目录运行下面的隔离冒烟脚本，可检查 CLI 的空列表提示、近期筛选、`done` 完成状态和 JSON 持久化。脚本使用临时目录，不会修改默认数据文件：

```bash
python3 scripts/smoke_assignment_planner.py
```

安装前端依赖和 Playwright Chromium 后，在仓库根目录运行 `python3 scripts/smoke-assignment-planner.py` 可检查实际浏览器流程。若 `PATH` 中有 `khal`，或通过 `KHAL_BIN` 指定了它，检查会把下载的日历导入临时 Khal 日历并核对显示的本地时间；未安装 Khal 时仍会直接核对日历事件时间。
