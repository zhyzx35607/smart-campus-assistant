# CI 工作流复现记录

## 复现范围

本轮按仓库原文件 `.github/workflows/ci.yml` 的每一个 `run` 步骤在当前工作区执行，没有替换命令、跳过步骤或使用只覆盖新功能的缩减测试。最终结果文件 `workflow-results.json` 包含 backend、miniprogram 和 web 三个 job 的全部 `35` 个 `run` 步骤。

## 结果摘要

- 最终成功：`35/35`。
- 失败记录不计入最终集合：初次 `web-06` 在 `2026-12-23T04:05:55Z` 至 `04:06:02Z` 因 `127.0.0.1:8000` 被占用退出 `1`。
- 修复环境后，`web-06` 使用完全相同的 Playwright 命令于 `2026-12-23T04:16:05Z` 至 `04:17:10Z` 重跑，`9 passed (1.0m)`，退出 `0`。
- 其余 `34` 个步骤首次执行成功；每条的精确命令和完整输出见 `workflow-results.json`，便于按 `id` 复核。

## 原始命令清单

最终记录中的 `command` 字段逐字来自下列 workflow `run` 配置：

- backend：依赖安装、Ruff、`server/tests`、专项测试、通知摘要/截止事项/应用指南冒烟、房间/课表/活动冒烟，共 `19` 步。
- miniprogram：`npm ci`、`npm run typecheck`，共 `2` 步。
- web：Python 依赖、`npm ci`、单测、Playwright 浏览器安装、浏览器 E2E、构建、课程/日历/学习日历/考试行程/作业截止/学习时段冒烟，共 `14` 步。

不要以本文件的摘要替代机器记录；请使用以下命令查看完整列表：

```bash
jq -r '.[] | [.id, .working_directory, .command, (.exit_code|tostring)] | @tsv' \
  review-evidence/application-guide-round2/workflow-results.json
```

## 证据完整性

`workflow-transcript.txt` 以 `===== <id> =====` 分隔每个成功步骤，包含工作流、工作目录、环境、命令、开始时间、stdout/stderr、完成时间和 `EXIT_CODE=0`。它只排除初次失败的 `web-06`，并保留成功重跑版本，避免把一次环境占用误报为最终 CI 结果。
