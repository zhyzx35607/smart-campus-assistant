# 校园办事指南第二轮复核证据

## 范围与提交

- 任务：从校园通知整理办理材料与操作步骤。
- 当前提交：`fcc6519`（`feat(continuous_business_upgrades): 从校园通知提取截止日期并生成待办清单` 的后续提交）。
- 父提交：`291575c`。
- 相对父提交的完整补丁：`parent-diff.patch`；该文件由 `git diff --binary --unified=0 291575c HEAD` 生成，包含本次提交涉及的全部 10 个文件。
- 差异统计：`1568` 行新增、`57` 行删除；补丁文件大小和 SHA-256 见同目录的 `parent-diff.patch` 校验记录。

## 完整差异清单

| 文件 | 变化 |
| --- | ---: |
| `.github/workflows/ci.yml` | `2` 行新增 |
| `README.md` | `92` 行新增、`30` 行删除 |
| `examples/application_guide/notices.json` | `30` 行新增 |
| `scripts/smoke_campus_application_guide.py` | `273` 行新增 |
| `server/main.py` | `14` 行新增、`1` 行删除 |
| `server/tests/test_notice_application_guide.py` | `103` 行新增 |
| `smart_campus_assistant/notice_digest/__init__.py` | `17` 行新增、`1` 行删除 |
| `smart_campus_assistant/notice_digest/__main__.py` | `46` 行新增、`25` 行删除 |
| `smart_campus_assistant/notice_digest/application_guide.py` | `537` 行新增 |
| `smart_campus_assistant/notice_digest/test_application_guide.py` | `454` 行新增 |

`parent-diff.patch` 是可逆的完整二进制补丁，不只包含下述重点文件；复核时可运行：

```bash
git apply --unidiff-zero --check --reverse review-evidence/application-guide-round2/parent-diff.patch
```

## 重点实现

- **工作流**：`.github/workflows/ci.yml:12` 的 backend job 将 `notice_digest` 纳入 Ruff 检查，并运行应用指南单测和真实冒烟脚本；最终复现命令、环境、退出码和输出见 `workflow-results.json` 与 `workflow-transcript.txt`。
- **保守提取**：`smart_campus_assistant/notice_digest/application_guide.py:73` 定义明确的材料/步骤标题；`smart_campus_assistant/notice_digest/application_guide.py:187` 只从标题下的编号条目提取；`smart_campus_assistant/notice_digest/application_guide.py:267` 只接受明确的申请、报名、提交或办理标签来识别入口。
- **来源定位**：`smart_campus_assistant/notice_digest/application_guide.py:386` 将 `excerpt`、`start`、`end` 一起序列化；`smart_campus_assistant/notice_digest/application_guide.py:416` 将定位渲染为通知 ID 与正文 1 起始、含首尾范围，且 `excerpt == notice.content[start:end]`。
- **分别提示缺项**：`smart_campus_assistant/notice_digest/application_guide.py:53`、`:57`、`:61` 为材料、步骤、入口分别计算状态；终端/Markdown 渲染在 `:462` 和 `:495` 分别输出 `未明确说明`。
- **截止事项复用**：`smart_campus_assistant/notice_digest/application_guide.py:15` 复用 `DeadlineTask` 与 `extract_deadline_tasks`，指南只组合已有截止任务和新增材料/步骤/入口证据。
- **CLI**：`smart_campus_assistant/notice_digest/__main__.py:43` 增加互斥的 `--guide`，`:54` 增加 `--format terminal|markdown`，`:91` 调用指南提取和渲染。
- **服务入口**：`server/main.py:129` 提供 `GET /api/notices/{notice_id}/guide`，`:131` 从共享通知来源按 ID 查找，`:133` 对不存在的通知返回 404，`:134` 返回结构化指南。
- **README**：`README.md:188` 说明提取边界，`:218` 说明截止事项和缺项提示，`:232` 说明 HTTP 接口，`:254` 要求提交前回查官方原文。

## 复核结论

| 复核重点 | 证据 |
| --- | --- |
| 仅提取明确要求 | 明确标题 + 编号条目规则；非办理标签链接不会变成入口；测试覆盖普通参考链接、历史链接和未办理链接。 |
| 分别提示缺项 | `guide-event` 缺材料和入口，`guide-general` 缺材料、步骤、入口，CLI 实际输出逐项显示 `未明确说明`。 |
| 来源位置准确 | 每个提取项带 `excerpt/start/end`；单元测试验证切片重建；真实 CLI 输出展示通知 ID 和 1 起始范围。 |
| 复用截止事项 | `ApplicationGuide.deadline_tasks` 类型为 `DeadlineTask` 元组，调用既有 `extract_deadline_tasks`；CLI 同时展示截止日期、原文片段和定位。 |
| 输入文件不变 | CLI 冒烟前后 SHA-256 均为 `90a863ebf63087809c0b51cc339336ca5be066b007cc2f05a7808c517a4eca1e`，详见 `cli-transcript.md` 和 `security-checks.md`。 |

## CLI 真运行记录

`cli-transcript.md` 保留以下四个真实命令及退出码 `0`：

1. `python scripts/smoke_campus_application_guide.py`
2. `python -m smart_campus_assistant.notice_digest --guide ... --format terminal`
3. `python -m smart_campus_assistant.notice_digest --guide ... --format markdown`
4. `python -m smart_campus_assistant.notice_digest --guide ... --keyword 新生 --format terminal`

其中完整指南、缺项指南、来源字符范围、Markdown 输出和空筛选结果均已记录；示例输入中的链接均为 `example.invalid`。

## CI 真运行记录

- `workflow-results.json` 是从 `.github/workflows/ci.yml` 的原始命令记录合并得到的 35 条最终成功结果，每条包含 job step、工作目录、环境、精确命令、UTC 开始/结束时间、退出码、输出 SHA-256 和完整输出。
- `workflow-transcript.txt` 按相同顺序保留 35 条成功命令的可读 transcript。
- 初次 `web-06` 因 `127.0.0.1:8000` 已被占用而失败；该条未计入最终结果。停止占用服务后使用完全相同命令重跑，`web-06-success.json` 显示 `9 passed` 且退出码 `0`，最终集合为 `35/35` 成功。

## 脱敏与可逆性

- 按指定原命令运行的完整 gitleaks 报告见 `gitleaks-report.json`；它命中一条父提交历史中的 `web-h5/src/main.ts:64` `plannerStorageKey` 误报，该文件不在本次差异中。
- 对 `291575c..HEAD` 新增行的专项 gitleaks 报告见 `gitleaks-diff-report.json`，结果为 `[]`、退出码为 `0`，未发现本次引入的 secret。
- `security-scan-files.txt` 记录扫描文件清单、新增 URL 检查和 `git diff --check` 结果；新增示例链接仅使用 `example.invalid`，本地说明中的 `localhost`/`127.0.0.1` 仅用于命令示例。
- `security-checks.md` 汇总完整/专项 secret 检查、输入哈希、补丁反向校验和工作区检查。
