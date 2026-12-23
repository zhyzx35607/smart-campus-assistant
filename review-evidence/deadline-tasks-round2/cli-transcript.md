# 截止事项正式 CLI 实测记录

运行目录：仓库根目录。以下命令均实际运行，分别保留退出码、完整 stdout 和 stderr。
固定 `--date` 是通知发布日期，不是运行当天或截止日期；空结果也是正常结果，退出码为 0。
来源仅使用虚构办公室及 `example.invalid`；字符位置从 1 开始、含首尾，可直接与示例正文对照。

输入：`examples/deadline_tasks/notices.json`；SHA-256：`e64dabb1e6e01e860006eb9e99f01b9b66a83a8376ca92e9dc1640c295e75f0f`。

## 1. 正式 CLI 冒烟断言

```bash
python scripts/smoke_campus_deadline_tasks.py
```

退出码：`0`。

stdout：

```text
校园截止待办 CLI 冒烟通过：真实终端/Markdown、多截止时间、原文溯源、无日期/相对日期提示、日期+关键词 OR、空结果、默认当天及旧简报兼容。
```

stderr：

```text
（空）
```

## 2. 发布日期筛选、多个截止日期及终端溯源

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2026-12-23 --tasks --format terminal
```

退出码：`0`。

stdout：

```text
校园通知截止事项（2026-12-23）
未注明年份的日期按通知发布年份识别，不推测跨年。

1. 事项标题：关于寒假实践工作坊报名、缴费及材料提交的通知｜请有意参加寒假实践工作坊的同学按以下时间办理：报名截止时间为2026年12月25日17:00
   截止时间：2026-12-25 17:00
   来源：学生事务办公室；https://example.invalid/notices/winter-workshop
   原文片段：请有意参加寒假实践工作坊的同学按以下时间办理：报名截止时间为2026年12月25日17:00
   定位：通知 ID：deadline-multiple；正文第 1-46 个字符（从 1 开始，含首尾）

2. 事项标题：关于寒假实践工作坊报名、缴费及材料提交的通知｜缴费截止时间为2026年12月26日12:00
   截止时间：2026-12-26 12:00
   来源：学生事务办公室；https://example.invalid/notices/winter-workshop
   原文片段：缴费截止时间为2026年12月26日12:00
   定位：通知 ID：deadline-multiple；正文第 48-70 个字符（从 1 开始，含首尾）

3. 事项标题：关于寒假实践工作坊报名、缴费及材料提交的通知｜材料提交截止日期为2026年12月28日
   截止时间：2026-12-28（未注明具体时间）
   来源：学生事务办公室；https://example.invalid/notices/winter-workshop
   原文片段：材料提交截止日期为2026年12月28日
   定位：通知 ID：deadline-multiple；正文第 72-91 个字符（从 1 开始，含首尾）

4. 事项标题：关于提交课程实践场地申请表的通知｜请于12月30日前提交申请表
   截止时间：2026-12-30（未注明具体时间）
   来源：教务服务办公室
   原文片段：请于12月30日前提交申请表
   定位：通知 ID：deadline-date-only；正文第 15-28 个字符（从 1 开始，含首尾）

5. 事项标题：关于校园志愿服务材料整理的通知
   截止时间：待确认（未识别到明确截止日期，请查看原文）
   来源：学生事务办公室
   原文片段：提交期限另行通知
   定位：通知 ID：deadline-no-date；正文第 25-32 个字符（从 1 开始，含首尾）

6. 事项标题：关于补充工作坊报名材料的提醒
   截止时间：待确认（未识别到明确截止日期，请查看原文）
   来源：学生事务办公室
   原文片段：请已报名工作坊的同学于明天前补交材料
   定位：通知 ID：deadline-relative；正文第 1-18 个字符（从 1 开始，含首尾）
```

stderr：

```text
（空）
```

## 3. Markdown 待办及独立原文定位

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2026-12-23 --tasks --format markdown
```

退出码：`0`。

stdout：

```text
# 校园通知截止事项（2026-12-23）
未注明年份的日期按通知发布年份识别，不推测跨年。

- [ ] 关于寒假实践工作坊报名、缴费及材料提交的通知｜请有意参加寒假实践工作坊的同学按以下时间办理：报名截止时间为2026年12月25日17:00
  - 截止时间：2026-12-25 17:00
  - 来源：学生事务办公室；https://example.invalid/notices/winter-workshop
  - 原文片段：请有意参加寒假实践工作坊的同学按以下时间办理：报名截止时间为2026年12月25日17:00
  - 定位：通知 ID：deadline-multiple；正文第 1-46 个字符（从 1 开始，含首尾）

- [ ] 关于寒假实践工作坊报名、缴费及材料提交的通知｜缴费截止时间为2026年12月26日12:00
  - 截止时间：2026-12-26 12:00
  - 来源：学生事务办公室；https://example.invalid/notices/winter-workshop
  - 原文片段：缴费截止时间为2026年12月26日12:00
  - 定位：通知 ID：deadline-multiple；正文第 48-70 个字符（从 1 开始，含首尾）

- [ ] 关于寒假实践工作坊报名、缴费及材料提交的通知｜材料提交截止日期为2026年12月28日
  - 截止时间：2026-12-28（未注明具体时间）
  - 来源：学生事务办公室；https://example.invalid/notices/winter-workshop
  - 原文片段：材料提交截止日期为2026年12月28日
  - 定位：通知 ID：deadline-multiple；正文第 72-91 个字符（从 1 开始，含首尾）

- [ ] 关于提交课程实践场地申请表的通知｜请于12月30日前提交申请表
  - 截止时间：2026-12-30（未注明具体时间）
  - 来源：教务服务办公室
  - 原文片段：请于12月30日前提交申请表
  - 定位：通知 ID：deadline-date-only；正文第 15-28 个字符（从 1 开始，含首尾）

- [ ] 关于校园志愿服务材料整理的通知
  - 截止时间：待确认（未识别到明确截止日期，请查看原文）
  - 来源：学生事务办公室
  - 原文片段：提交期限另行通知
  - 定位：通知 ID：deadline-no-date；正文第 25-32 个字符（从 1 开始，含首尾）

- [ ] 关于补充工作坊报名材料的提醒
  - 截止时间：待确认（未识别到明确截止日期，请查看原文）
  - 来源：学生事务办公室
  - 原文片段：请已报名工作坊的同学于明天前补交材料
  - 定位：通知 ID：deadline-relative；正文第 1-18 个字符（从 1 开始，含首尾）
```

stderr：

```text
（空）
```

## 4. 另一发布日期：不能按截止日期代替发布日期筛选

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2026-12-22 --tasks
```

退出码：`0`。

stdout：

```text
校园通知截止事项（2026-12-22）
未注明年份的日期按通知发布年份识别，不推测跨年。

1. 事项标题：关于提交假期住宿申请材料的通知｜请于2026年12月23日17:00前提交假期住宿申请材料
   截止时间：2026-12-23 17:00
   来源：住宿服务办公室
   原文片段：请于2026年12月23日17:00前提交假期住宿申请材料
   定位：通知 ID：deadline-other-published-date；正文第 1-29 个字符（从 1 开始，含首尾）
```

stderr：

```text
（空）
```

## 5. 日期与重复关键词 OR 筛选：标题、正文分别命中

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2026-12-23 --keyword '课程实践场地申请表' --keyword '缴费截止时间' --keyword '假期住宿' --tasks
```

退出码：`0`。

stdout：

```text
校园通知截止事项（2026-12-23）
未注明年份的日期按通知发布年份识别，不推测跨年。

1. 事项标题：关于寒假实践工作坊报名、缴费及材料提交的通知｜请有意参加寒假实践工作坊的同学按以下时间办理：报名截止时间为2026年12月25日17:00
   截止时间：2026-12-25 17:00
   来源：学生事务办公室；https://example.invalid/notices/winter-workshop
   原文片段：请有意参加寒假实践工作坊的同学按以下时间办理：报名截止时间为2026年12月25日17:00
   定位：通知 ID：deadline-multiple；正文第 1-46 个字符（从 1 开始，含首尾）

2. 事项标题：关于寒假实践工作坊报名、缴费及材料提交的通知｜缴费截止时间为2026年12月26日12:00
   截止时间：2026-12-26 12:00
   来源：学生事务办公室；https://example.invalid/notices/winter-workshop
   原文片段：缴费截止时间为2026年12月26日12:00
   定位：通知 ID：deadline-multiple；正文第 48-70 个字符（从 1 开始，含首尾）

3. 事项标题：关于寒假实践工作坊报名、缴费及材料提交的通知｜材料提交截止日期为2026年12月28日
   截止时间：2026-12-28（未注明具体时间）
   来源：学生事务办公室；https://example.invalid/notices/winter-workshop
   原文片段：材料提交截止日期为2026年12月28日
   定位：通知 ID：deadline-multiple；正文第 72-91 个字符（从 1 开始，含首尾）

4. 事项标题：关于提交课程实践场地申请表的通知｜请于12月30日前提交申请表
   截止时间：2026-12-30（未注明具体时间）
   来源：教务服务办公室
   原文片段：请于12月30日前提交申请表
   定位：通知 ID：deadline-date-only；正文第 15-28 个字符（从 1 开始，含首尾）
```

stderr：

```text
（空）
```

## 6. 同一通知拆出三个独立截止待办

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2026-12-23 --keyword '寒假实践工作坊' --tasks
```

退出码：`0`。

stdout：

```text
校园通知截止事项（2026-12-23）
未注明年份的日期按通知发布年份识别，不推测跨年。

1. 事项标题：关于寒假实践工作坊报名、缴费及材料提交的通知｜请有意参加寒假实践工作坊的同学按以下时间办理：报名截止时间为2026年12月25日17:00
   截止时间：2026-12-25 17:00
   来源：学生事务办公室；https://example.invalid/notices/winter-workshop
   原文片段：请有意参加寒假实践工作坊的同学按以下时间办理：报名截止时间为2026年12月25日17:00
   定位：通知 ID：deadline-multiple；正文第 1-46 个字符（从 1 开始，含首尾）

2. 事项标题：关于寒假实践工作坊报名、缴费及材料提交的通知｜缴费截止时间为2026年12月26日12:00
   截止时间：2026-12-26 12:00
   来源：学生事务办公室；https://example.invalid/notices/winter-workshop
   原文片段：缴费截止时间为2026年12月26日12:00
   定位：通知 ID：deadline-multiple；正文第 48-70 个字符（从 1 开始，含首尾）

3. 事项标题：关于寒假实践工作坊报名、缴费及材料提交的通知｜材料提交截止日期为2026年12月28日
   截止时间：2026-12-28（未注明具体时间）
   来源：学生事务办公室；https://example.invalid/notices/winter-workshop
   原文片段：材料提交截止日期为2026年12月28日
   定位：通知 ID：deadline-multiple；正文第 72-91 个字符（从 1 开始，含首尾）
```

stderr：

```text
（空）
```

## 7. 没有明确日期：保留待确认事项

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2026-12-23 --keyword '校园志愿服务' --tasks
```

退出码：`0`。

stdout：

```text
校园通知截止事项（2026-12-23）
未注明年份的日期按通知发布年份识别，不推测跨年。

1. 事项标题：关于校园志愿服务材料整理的通知
   截止时间：待确认（未识别到明确截止日期，请查看原文）
   来源：学生事务办公室
   原文片段：提交期限另行通知
   定位：通知 ID：deadline-no-date；正文第 25-32 个字符（从 1 开始，含首尾）
```

stderr：

```text
（空）
```

## 8. 相对日期：不擅自换算明天

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2026-12-23 --keyword '补充工作坊报名材料' --tasks
```

退出码：`0`。

stdout：

```text
校园通知截止事项（2026-12-23）
未注明年份的日期按通知发布年份识别，不推测跨年。

1. 事项标题：关于补充工作坊报名材料的提醒
   截止时间：待确认（未识别到明确截止日期，请查看原文）
   来源：学生事务办公室
   原文片段：请已报名工作坊的同学于明天前补交材料
   定位：通知 ID：deadline-relative；正文第 1-18 个字符（从 1 开始，含首尾）
```

stderr：

```text
（空）
```

## 9. 关键词空结果

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2026-12-23 --keyword '不存在的截止待办关键词' --tasks
```

退出码：`0`。

stdout：

```text
2026-12-23 没有符合条件的校园通知。
```

stderr：

```text
（空）
```

## 10. 日期空结果及 Markdown 格式

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2098-01-02 --tasks --format markdown
```

退出码：`0`。

stdout：

```text
2098-01-02 没有符合条件的校园通知。
```

stderr：

```text
（空）
```

## 11. 不传 --tasks 的旧简报兼容

```bash
python -m smart_campus_assistant.notice_digest --file examples/deadline_tasks/notices.json --date 2026-12-23
```

退出码：`0`。

stdout：

```text
校园通知（2026-12-23）
通知编号：deadline-multiple
标题：关于寒假实践工作坊报名、缴费及材料提交的通知
发布日期：2026-12-23
内容：请有意参加寒假实践工作坊的同学按以下时间办理：报名截止时间为2026年12月25日17:00；缴费截止时间为2026年12月26日12:00；材料提交截止日期为2026年12月28日。逾期办理请联系学生事务办公室核对。

通知编号：deadline-date-only
标题：关于提交课程实践场地申请表的通知
发布日期：2026-12-23
内容：需要使用课程实践场地的同学，请于12月30日前提交申请表。申请表交至教务服务办公室，具体受理安排以办公室通知为准。

通知编号：deadline-no-date
标题：关于校园志愿服务材料整理的通知
发布日期：2026-12-23
内容：请参加校园志愿服务的同学整理活动记录及相关材料，提交期限另行通知。请留意学生事务办公室后续公告。

通知编号：deadline-relative
标题：关于补充工作坊报名材料的提醒
发布日期：2026-12-23
内容：请已报名工作坊的同学于明天前补交材料，具体受理时间请向学生事务办公室核对。
```

stderr：

```text
（空）
```
