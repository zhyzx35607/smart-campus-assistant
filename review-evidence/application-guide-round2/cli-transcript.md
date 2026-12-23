# CLI 真运行记录

以下命令均在仓库根目录真实执行，退出码均为 `0`。

## 1. 应用指南冒烟脚本

```text
$ python scripts/smoke_campus_application_guide.py
校园通知办事指南 CLI 冒烟通过：双格式、完整与缺项指南、原文字符定位及输入文件完整性。

[exit_code=0]
```

## 2. 终端格式指南

```text
$ python -m smart_campus_assistant.notice_digest --guide --date 2026-12-23 --file examples/application_guide/notices.json --format terminal
1. 关于冬季学习奖助申请的通知
   通知 ID：guide-scholarship
   来源：学生资助事务办公室；https://example.invalid/notices/student-support
   通知网址：https://example.invalid/notices/student-support
申请材料
  1. 奖助申请表
     原文片段：1. 奖助申请表
     定位：通知 ID：guide-scholarship；正文第 26-33 个字符（从 1 开始，含首尾）
  2. 在读证明
     原文片段：2. 在读证明
     定位：通知 ID：guide-scholarship；正文第 35-41 个字符（从 1 开始，含首尾）
办理步骤
  1. 登录学生资助平台填写奖助申请表
     原文片段：1. 登录学生资助平台填写奖助申请表。
     定位：通知 ID：guide-scholarship；正文第 49-67 个字符（从 1 开始，含首尾）
  2. 上传在读证明并提交申请
     原文片段：2. 上传在读证明并提交申请。
     定位：通知 ID：guide-scholarship；正文第 69-83 个字符（从 1 开始，含首尾）
  3. 携原件到资助窗口核验
     原文片段：3. 携原件到资助窗口核验。
     定位：通知 ID：guide-scholarship；正文第 85-98 个字符（从 1 开始，含首尾）
办理入口
  1. https://example.invalid/forms/student-support
     原文片段：办理入口：https://example.invalid/forms/student-support
     定位：通知 ID：guide-scholarship；正文第 100-149 个字符（从 1 开始，含首尾）
  2. 学生服务大厅二层资助窗口
     原文片段：办理地点：学生服务大厅二层资助窗口
     定位：通知 ID：guide-scholarship；正文第 151-167 个字符（从 1 开始，含首尾）
截止事项
  1. 关于冬季学习奖助申请的通知｜申请截止时间为2026年12月29日17:00
     截止时间：2026-12-29 17:00
     原文片段：申请截止时间为2026年12月29日17:00
     定位：通知 ID：guide-scholarship；正文第 170-192 个字符（从 1 开始，含首尾）

2. 关于校园摄影工作坊报名的通知
   通知 ID：guide-event
   来源：校园活动服务中心；https://example.invalid/notices/photo-workshop
   通知网址：https://example.invalid/notices/photo-workshop
申请材料
  申请材料：未明确说明
办理步骤
  1. 选择参加场次
     原文片段：1. 选择参加场次。
     定位：通知 ID：guide-event；正文第 23-32 个字符（从 1 开始，含首尾）
  2. 确认报名信息
     原文片段：2. 确认报名信息。
     定位：通知 ID：guide-event；正文第 34-43 个字符（从 1 开始，含首尾）
办理入口
  办理入口：未明确说明
截止事项
  1. 关于校园摄影工作坊报名的通知｜报名截止日期为2026年12月27日
     截止时间：2026-12-27（未注明具体时间）
     原文片段：报名截止日期为2026年12月27日
     定位：通知 ID：guide-event；正文第 45-62 个字符（从 1 开始，含首尾）

3. 关于东区阅览室恢复开放的公告
   通知 ID：guide-general
   来源：图书馆服务台
申请材料
  申请材料：未明确说明
办理步骤
  办理步骤：未明确说明
办理入口
  办理入口：未明确说明
截止事项
  截止事项：未明确说明
  截止时间：待确认（未识别到明确截止日期，请查看原文）
  原文片段：东区阅览室将于2026年12月26日恢复开放
  定位：通知 ID：guide-general；正文第 1-22 个字符（从 1 开始，含首尾）

最终办理要求以官方通知为准。

[exit_code=0]
```

## 3. Markdown 格式指南

```text
$ python -m smart_campus_assistant.notice_digest --guide --date 2026-12-23 --file examples/application_guide/notices.json --format markdown
## 关于冬季学习奖助申请的通知
- 通知 ID：guide-scholarship
- 来源：学生资助事务办公室；https://example.invalid/notices/student-support
### 申请材料
- [ ] 奖助申请表
  - 原文片段：1. 奖助申请表
  - 定位：通知 ID：guide-scholarship；正文第 26-33 个字符（从 1 开始，含首尾）
- [ ] 在读证明
  - 原文片段：2. 在读证明
  - 定位：通知 ID：guide-scholarship；正文第 35-41 个字符（从 1 开始，含首尾）
### 办理步骤
- [ ] 登录学生资助平台填写奖助申请表
  - 原文片段：1. 登录学生资助平台填写奖助申请表。
  - 定位：通知 ID：guide-scholarship；正文第 49-67 个字符（从 1 开始，含首尾）
- [ ] 上传在读证明并提交申请
  - 原文片段：2. 上传在读证明并提交申请。
  - 定位：通知 ID：guide-scholarship；正文第 69-83 个字符（从 1 开始，含首尾）
- [ ] 携原件到资助窗口核验
  - 原文片段：3. 携原件到资助窗口核验。
  - 定位：通知 ID：guide-scholarship；正文第 85-98 个字符（从 1 开始，含首尾）
### 办理入口
- [ ] https://example.invalid/forms/student-support
  - 原文片段：办理入口：https://example.invalid/forms/student-support
  - 定位：通知 ID：guide-scholarship；正文第 100-149 个字符（从 1 开始，含首尾）
- [ ] 学生服务大厅二层资助窗口
  - 原文片段：办理地点：学生服务大厅二层资助窗口
  - 定位：通知 ID：guide-scholarship；正文第 151-167 个字符（从 1 开始，含首尾）
### 截止事项
- [ ] 关于冬季学习奖助申请的通知｜申请截止时间为2026年12月29日17:00
  - 截止时间：2026-12-29 17:00
  - 原文片段：申请截止时间为2026年12月29日17:00
  - 定位：通知 ID：guide-scholarship；正文第 170-192 个字符（从 1 开始，含首尾）

## 关于校园摄影工作坊报名的通知
- 通知 ID：guide-event
- 来源：校园活动服务中心；https://example.invalid/notices/photo-workshop
### 申请材料
申请材料：未明确说明
### 办理步骤
- [ ] 选择参加场次
  - 原文片段：1. 选择参加场次。
  - 定位：通知 ID：guide-event；正文第 23-32 个字符（从 1 开始，含首尾）
- [ ] 确认报名信息
  - 原文片段：2. 确认报名信息。
  - 定位：通知 ID：guide-event；正文第 34-43 个字符（从 1 开始，含首尾）
### 办理入口
办理入口：未明确说明
### 截止事项
- [ ] 关于校园摄影工作坊报名的通知｜报名截止日期为2026年12月27日
  - 截止时间：2026-12-27（未注明具体时间）
  - 原文片段：报名截止日期为2026年12月27日
  - 定位：通知 ID：guide-event；正文第 45-62 个字符（从 1 开始，含首尾）

## 关于东区阅览室恢复开放的公告
- 通知 ID：guide-general
- 来源：图书馆服务台
### 申请材料
申请材料：未明确说明
### 办理步骤
办理步骤：未明确说明
### 办理入口
办理入口：未明确说明
### 截止事项
截止事项：未明确说明
截止时间：待确认（未识别到明确截止日期，请查看原文）
原文片段：东区阅览室将于2026年12月26日恢复开放
定位：通知 ID：guide-general；正文第 1-22 个字符（从 1 开始，含首尾）

最终办理要求以官方通知为准。

[exit_code=0]
```

## 4. 关键词无结果

```text
$ python -m smart_campus_assistant.notice_digest --guide --date 2026-12-23 --keyword 新生 --file examples/application_guide/notices.json --format terminal
2026-12-23 没有符合条件的校园通知。

[exit_code=0]
```

## 输入文件完整性

- 文件：`examples/application_guide/notices.json`
- 执行前 SHA-256：`90a863ebf63087809c0b51cc339336ca5be066b007cc2f05a7808c517a4eca1e`
- 执行后 SHA-256：`90a863ebf63087809c0b51cc339336ca5be066b007cc2f05a7808c517a4eca1e`
