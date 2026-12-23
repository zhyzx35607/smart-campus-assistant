# 校园通知截止待办：第二轮审阅证据

功能前基线为 `5e93531`，第一轮提交为 `572a27d`。本目录用于回应第二轮关于完整差异、正式 CLI 实测和既有测试是否被削弱的审阅意见。

## 完整差异

- `feature-source.patch`：从 `5e93531` 到本轮最终源码的完整差异，包含工作流、`pytest.ini`、示例、正式 CLI、截止事项实现、单元测试、冒烟脚本与根 README。
- `round2-source.patch`：从 `572a27d` 到本轮最终源码的完整差异，重点展示六个既有冒烟／浏览器相关文件的恢复。
- 以上两个快照仅排除本证据目录，避免补丁包含自身；本目录的完整内容随本轮提交一并提供，并非从 Git 差异隐藏。补丁采用零行未变更上下文（`--unified=0`），保留全部新增／删除内容，同时避免空白上下文行成为补丁文件自身的尾随空格。

检出本轮提交后，在仓库根目录可查看**包含全部证据文件在内**的完整差异：

```bash
git diff --stat 5e93531 HEAD
git diff --binary 5e93531 HEAD
git diff --binary 572a27d HEAD
```

源码快照的生成命令（提交前执行，读取实际工作区）为：

```bash
git diff --binary --unified=0 5e93531 -- . ':!review-evidence/deadline-tasks-round2' > review-evidence/deadline-tasks-round2/feature-source.patch
git diff --binary --unified=0 572a27d -- . ':!review-evidence/deadline-tasks-round2' > review-evidence/deadline-tasks-round2/round2-source.patch
git apply --unidiff-zero --check --reverse review-evidence/deadline-tasks-round2/feature-source.patch
git apply --unidiff-zero --check --reverse review-evidence/deadline-tasks-round2/round2-source.patch
```

## 未削弱既有测试

第一轮为了适配本地外部 Chromium 改动了若干旧脚本，其中移除了浏览器自动安装。本轮撤销这些与业务功能无关的调整。以下文件均与功能前基线 `5e93531` **逐字节一致**：

- `scripts/smoke-coursework-deadlines.py`
- `scripts/smoke-exam-itinerary.py`
- `scripts/smoke-study-sessions.py`
- `scripts/smoke_assignment_calendar_preview.sh`
- `web-h5/package.json`
- `web-h5/playwright.study-sessions.config.ts`

因此原有浏览器安装逻辑、断言、执行范围、失败退出行为和 Playwright 启动配置均保留，不以外部浏览器替代仓库固定版本。

`.github/workflows/ci.yml` 相对基线只新增以下两条命令，既有 job、步骤、环境和顺序不变：

```bash
python -m pytest -q smart_campus_assistant/notice_digest/test_deadlines.py
python scripts/smoke_campus_deadline_tasks.py
```

`pytest.ini` 只新增仓库根目录的导入路径：

```ini
[pytest]
pythonpath = .
```

没有新增 `testpaths`、`addopts`、忽略／排除目录、测试名称筛选、`skip` 或 `xfail`。所有基线已有测试和冒烟脚本内容均保持不变；核对命令及退出码见 `test-integrity.md`。

## 正式 CLI 证据

`cli-transcript.md` 保留实际执行的 **11 条命令、各自退出码、完整 stdout 和 stderr**。测试输入为仓库中的 `examples/deadline_tasks/notices.json`，而非隐藏的本地数据。

| 场景 | 实测记录 |
| --- | --- |
| 正式入口冒烟断言 | 第 1 项，执行 `python scripts/smoke_campus_deadline_tasks.py`，内部通过子进程调用 `python -m smart_campus_assistant.notice_digest` |
| 发布日期筛选及终端、Markdown 输出 | 第 2–4 项；前一天发布、当天截止的通知不会混入当天发布清单 |
| 日期与重复关键词 OR，标题／正文分别命中 | 第 5 项 |
| 同一通知三个独立截止事项 | 第 2、3、6 项；每项均有独立来源、原文片段和字符定位 |
| 无明确日期、相对日期 | 第 7、8 项；保留待确认事项，不伪造日期或具体时刻 |
| 关键词空结果、发布日期空结果 | 第 9、10 项；给出明确提示，正常退出 |
| 不带 `--tasks` 的旧简报兼容 | 第 11 项 |

例如通知 `deadline-multiple` 的三个截止时间为 `2026-12-25 17:00`、`2026-12-26 12:00`、`2026-12-28（未注明具体时间）`，原文分别定位到正文第 `1–46`、`48–70`、`72–91` 个字符。字符位置从 1 开始、含首尾；冒烟逐项验证 `content[start - 1:end] == excerpt`，并核对来源与输入完全一致。

来源办公室均为虚构示例，链接仅为 `https://example.invalid/...`。没有链接时保留来源名称；输入未提供来源时退回到输入文件路径及通知 ID，不虚构发布机构。冒烟还覆盖带空格文件路径、动态当天筛选和来源回退。

## 工作流原命令与脱敏检查

- `workflow-run.md`：按 `.github/workflows/*.yml` 原样执行的 **33/33 条 shell 命令全部通过**，包含实际环境、执行方式、逐条命令与退出码。
- `workflow-transcript.txt`：上述全部命令的完整合并 stdout/stderr；`workflow-results.json` 另提供机器可读结果、输出起始行及原始日志 SHA-256。
- `security-checks.md`：提交范围的默认规则 Gitleaks 扫描与示例脱敏校验；`gitleaks-report.json` 和 `security-scan-files.txt` 分别保存扫描报告与范围。

后端主测试 `214 passed`、新增截止事项测试 `37 passed`、H5 单测 `73 passed`、主浏览器测试 `9 passed`，全部既有真实浏览器冒烟也通过。复习安排冒烟原有的 create／restart 分阶段执行各通过一项，另一阶段的用例按原逻辑跳过，并未遗漏任何阶段。已有的弃用、颜色环境及依赖审计告警保留在完整输出中，没有将其隐藏或修改锁文件。

GitHub 的 checkout、缓存、上传及 Pages 部署等 `uses:` 动作不是本地 shell 命令，不将它们伪称为已本地部署。
