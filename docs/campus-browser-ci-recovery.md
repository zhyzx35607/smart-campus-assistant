# 校园浏览器 CI 恢复记录

## 基线运行

官方 GitHub Actions 在 **2026-12-18 01:29:27 UTC** 为 PR #66 启动了 CI run **#172**（run ID `50201535944`）。运行页显示提交前缀 `31631bc` 和成功状态；PR checks 页嵌入的 PR head SHA 为 `31631bc63c86ba4fd145bb6212eeb08f987a266a`，与本地基线 HEAD 一致。页面中的 job 状态为 backend、miniprogram、web 成功，pages 跳过。

- [Actions run #172](https://github.com/zhyzx35607/smart-campus-assistant/actions/runs/50201535944)
- [PR #66 checks](https://github.com/zhyzx35607/smart-campus-assistant/pull/66/checks)

这只证明上述基线提交对应运行的页面结果，不覆盖本工作区此后产生的任何修改，也不能代替对最终提交 SHA 的 CI 核验。

## 历史失败与后续成功

| 运行 | 提交与结果 | 可确认内容 | 不能确认的内容 |
| --- | --- | --- | --- |
| [CI #64 run `50177032263`](https://github.com/zhyzx35607/smart-campus-assistant/actions/runs/50177032263) | `c11fb50e71725504286861b32b860bc2d9562c55`；2026-12-17 22:50:41 UTC 创建；web job 失败 | job 页面将失败定位到 step 11，即 `PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npm run test:browser -- e2e/study-gap-planner.spec.ts e2e/course-files.spec.ts e2e/course-notes.spec.ts e2e/grade-planner.spec.ts e2e/exam-study-planner.spec.ts e2e/campus-events.spec.ts e2e/timetable-conflicts.spec.ts`。浏览器缓存和 Chromium 安装步骤成功；之后的 build/smoke 步骤被跳过。 | 实际失败的测试、断言、错误输出及根因；不能仅凭失败步骤推断是哪一个 spec 导致失败。 |
| [CI run `50186563829`](https://github.com/zhyzx35607/smart-campus-assistant/actions/runs/50186563829) | `b23baf1a6a713deff88b5dd2a5b4918d4d3f11a2`；2026-12-17 23:48:45 UTC；backend、miniprogram、web 成功，pages 跳过 | 此提交是失败提交 `c11fb50…` 的后续提交。它只修改 `web-h5/playwright.config.ts`，在 Playwright 进程和 API webServer 环境中设置同一 `TZ` 值。 | 该窄幅差异与随后的全绿运行相关，但因失败日志不可读，不能确认为历史失败的根因或唯一修复原因。 |

历史失败 job 页面：[web job `154739738724`](https://github.com/zhyzx35607/smart-campus-assistant/actions/runs/50177032263/job/154739738724)。

## 访问边界

- 本次检查时 `gh auth status` 显示未登录。未读取或记录任何 token 值。
- 2026-12-18 03:02 UTC 对匿名 GitHub REST API 的相关查询均因 HTTP 403 rate limit exceeded 失败；响应显示匿名额度剩余为 0。不能把该限流响应误称为仓库权限拒绝。
- GitHub Actions HTML 页面可读取运行与步骤状态，但历史 job 页面要求登录才能查看日志。因此本记录不声称已读到完整失败日志。
- 先前对 Actions log 下载接口得到 HTTP 403 `Must have admin rights to Repository.`；这是该日志接口的拒绝结果，与本次 REST API 限流是不同的访问边界。
- 官方页面响应及 API 响应的原始本地留档仅存在于本次验证环境的临时目录，不是仓库内的持久化证据附件。

## 核验要求

对后续提交应使用其**完整 commit SHA**重新检查官方 Actions run/check 状态。基线 `31631bc63c86ba4fd145bb6212eeb08f987a266a` 的成功结果、历史 `b23baf1…` 的成功结果及本地复现，都不能外推为其他 SHA 的官方 CI 通过证明。
