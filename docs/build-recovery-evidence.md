# CI 恢复证据

## 历史提交

- 当前检出的基线为 `31631bc63c86ba4fd145bb6212eeb08f987a266a`（2026 年 12 月 18 日）。
- 历史恢复提交为 `4203d2cff53aa1f7665963122504991d0eb1d518`，提交说明为“彻底修复 CI 报红”，并标记 `Closes #7`。其父提交为 `1a98deb7fab1875a4338bb4e806f75bec4016970`。
- 恢复提交修改了 [CI 工作流](../.github/workflows/ci.yml)、[考试日历端到端测试](../web-h5/e2e/exam-itinerary.spec.ts)、[作业截止时间冒烟脚本](../scripts/smoke-coursework-deadlines.py)，还修改了小程序启动代码和 README。

## 可从提交差异确认的变化

| 位置 | 恢复提交前 | 恢复提交后 | 证据范围 |
| --- | --- | --- | --- |
| CI Web runner | `ubuntu-latest` | `ubuntu-24.04` | 只确认 runner 被固定到 24.04，提交和本地材料没有说明原 runner 上的具体失败表现。 |
| Playwright 安装步骤 | 浏览器安装和所选浏览器测试写在同一个 `run` 步骤 | 拆为两个 `run` 步骤 | 执行的安装和测试命令保留了相同的 `PLAYWRIGHT_BROWSERS_PATH` 设置。拆分本身是否对应原始失败原因无法从提交差异判断。 |
| 考试日历 ICS 断言 | 断言 `DESCRIPTION:携带学生证` | 断言 `DESCRIPTION:数据素养\\n携带学生证` | 断言现在覆盖课程名与备注组成的完整描述行。旧断言与新断言的差异可在 `web-h5/e2e/exam-itinerary.spec.ts` 的 blame 中确认。 |
| 作业截止时间流程 | 第 9 阶段结束后直接切换到作业页 | 切换前清除首页课程筛选 | 修改前后的流程差异可在 `scripts/smoke-coursework-deadlines.py` 的 blame 中确认。 |
| 小程序启动 | `onLaunch` 调用 `wx.login` 并输出登录 code | 删除该调用 | 提交没有说明此项与 CI 失败的关系。 |

## 原始失败日志状态

该仓库克隆未包含 GitHub Actions 运行日志。当前浅历史也没有保留其他失败分支或悬空提交。`gh auth status` 显示当前没有登录 GitHub；对公开 GitHub API 查询 issue `#7` 和 Actions runs 时收到 `403 rate limit exceeded`。本地没有找到可引用的 issue 正文、失败步骤名或错误输出，因此不能据此确认哪一个步骤先失败，也不能复述实际错误消息。

提交标题和差异可确认当时进行了 CI 修复。考试日历断言与冒烟流程筛选状态是提交中直接对应测试流程的修正点，实际是否命中过原始失败仍需 Actions 日志确认。

## 复现命令

下面的命令按当前 CI Web job 的顺序覆盖构建、七项浏览器 E2E、作业日历预览和各项冒烟检查，可在当前基线检查这些流程是否通过：

```bash
python -m pip install -r server/requirements.txt
python -m pip install -r scripts/requirements-course-calendar-smoke.txt
cd web-h5
npm ci
npm test
PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npx playwright install chromium
PLAYWRIGHT_BROWSERS_PATH=.playwright-cache npm run test:browser -- e2e/study-gap-planner.spec.ts e2e/course-files.spec.ts e2e/course-notes.spec.ts e2e/grade-planner.spec.ts e2e/exam-study-planner.spec.ts e2e/campus-events.spec.ts e2e/timetable-conflicts.spec.ts
npm run build
cd ..
ASSIGNMENT_CALENDAR_PREVIEW_OUTPUT="$(mktemp -d "${TMPDIR:-/tmp}/assignment-calendar-preview.XXXXXX")" \
ASSIGNMENT_CALENDAR_PREVIEW_REUSE_PREPARED=1 \
PLAYWRIGHT_BROWSERS_PATH="$PWD/web-h5/.playwright-cache" \
bash scripts/smoke_assignment_calendar_preview.sh
PLAYWRIGHT_BROWSERS_PATH="$PWD/web-h5/.playwright-cache" python scripts/smoke_course_calendar_export.py
cd web-h5
npm run smoke:exam-itinerary
npm run smoke:coursework-deadlines
npm run smoke:study-sessions
```

针对提交中修正的两条浏览器流程，可单独运行 `cd web-h5 && npm run smoke:exam-itinerary` 和 `cd web-h5 && npm run smoke:coursework-deadlines`。要在修复前代码上检查这些差异，可将 `1a98deb7fab1875a4338bb4e806f75bec4016970` 放入独立工作树后运行相同命令。这条路径尚未在该工作树中执行，原始失败运行也未在此处重放。

## 参考命令

```bash
git show --stat --oneline 4203d2cff53aa1f7665963122504991d0eb1d518
git show 4203d2cff53aa1f7665963122504991d0eb1d518^..4203d2cff53aa1f7665963122504991d0eb1d518 -- .github/workflows/ci.yml web-h5/e2e/exam-itinerary.spec.ts scripts/smoke-coursework-deadlines.py miniprogram/app.ts
git blame -L 140,154 web-h5/e2e/exam-itinerary.spec.ts
git blame -L 540,555 scripts/smoke-coursework-deadlines.py
```
