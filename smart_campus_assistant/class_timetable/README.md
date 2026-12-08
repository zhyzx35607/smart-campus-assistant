# 个人课表与手机日历

本模块把每周课程按学期日期展开为实际上课事件，列出具体日期的撞课，并生成手机日历可导入的标准 ICS 文件。预览仅报告重叠，不会自动修改或删除课表。

CSV 必须包含 `Course`、`Weekday`、`Start`、`End` 和 `Room` 列。`Teacher`、`Details URL`、`Teaching Weeks` 与 `Meeting ID` 可选；课程编号可保持 ICS 事件标识稳定，未提供时会按课程和上课时段生成稳定编号。教学周可留空表示每周上课，也可填写 `1-4;7`、`Odd` 或 `Even`。第 1 周从学期开始日期所在周的星期一开始计算，学期首尾日期和停课日期均包含在范围内。

查看简体中文命令行帮助：

```bash
python3 -m smart_campus_assistant.class_timetable --help
```

使用仓库附带的虚构学期课表，预览 2026 年秋季学期并导出到 `class-timetable.ics`：

```bash
python3 -m smart_campus_assistant.class_timetable \
  --semester-start 2026-09-07 --semester-end 2026-12-18 \
  --timezone Asia/Shanghai --output class-timetable.ics
```

也可将自己的 CSV 文件作为第一个参数传入，重复使用 `--exclude YYYY-MM-DD` 排除停课日期。`--template` 可把 CSV 空白模板写入 `--output`。样例含单双周课程，并在 2026-09-21 安排了一次用于验证预览的虚构撞课。

运行 Python 与浏览器冒烟检查：

```bash
python3 scripts/smoke_course_calendar.py
```
