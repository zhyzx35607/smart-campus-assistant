# 作业日历导出预览复核记录

验证日期：2026-12-14 UTC。记录及截图仅使用冒烟脚本导入的合成作业数据，不含真实学生信息。

## 真实浏览器复核步骤

在仓库根目录运行：

```sh
TMPDIR=/tmp \
ASSIGNMENT_CALENDAR_PREVIEW_OUTPUT=/tmp/assignment-calendar-preview \
PLAYWRIGHT_BROWSERS_PATH="$PWD/web-h5/.playwright-cache" \
bash scripts/smoke_assignment_calendar_preview.sh
```

脚本先安装 `web-h5` 的锁定依赖和后端运行依赖，再启动临时 SQLite 数据库上的真实 FastAPI/uvicorn 服务、Vite 应用及无头 Chromium。Chromium 从 `web-h5/.playwright-cache` 读取，经 Playwright 实际打开网页并以 `Pacific/Kiritimati`（UTC+14）时区操作界面；脚本用页面的 CSV 导入控件载入三条合成记录，而不是直接构造预览 DOM 或伪造下载文件。成功时，指定输出目录会保留日志、结果 JSON 和两份浏览器下载的 ICS 文件。

## 覆盖与结果判定

- 作业列表入口先选择并预览三项：定时截止、全天日期和缺少截止日期。脚本核对预览中的课程、当地日期、`00:30` 截止时刻、浏览器时区及定时/全天/缺日期状态。
- 对含缺日期事项的列表预览尝试导出，验证下载被禁用或点击后没有下载，并检查缺日期说明；点击“取消导出”后也验证没有下载，页面明确报告已取消。
- 调整列表选择：取消勾选缺日期项和全天项，再重新勾选全天项；断言选择数量从 3 变为 1、再变为 2，并复核调整后的课程、当地日期及时区。
- 从列表预览实际下载 ICS，读取浏览器保存的文件并解析 `VEVENT`。验证恰有两项、缺日期项未导出、课程描述正确；定时事项 `DTSTART:20300601T103000Z` 与 UTC+14 下的 `2030-06-02 00:30` 对应，全天事项仍为 `DTSTART;VALUE=DATE:20300603`。
- 再通过作业卡片上的“核对并导出此项日历”进入详情入口，实际下载并解析单项 ICS，核对标题、课程及 UTC 时间转换；同一详情入口对缺少截止日期的事项必须禁用下载并显示说明。
- 截图由上述真实浏览器运行直接生成，画面仅裁取预览面板，其中全部作业名称和课程均为显式 `SMOKE` 合成数据，不包含学生姓名、学号或账户标识。

## 可公开查看的脱敏截图

作业列表预览（含缺日期阻断状态）：

![合成数据的作业日历预览与缺日期阻断](assets/assignment-calendar-preview/preview.redacted.png)

列表批量下载后的结果与导入提示：

![合成数据的作业日历下载结果](assets/assignment-calendar-preview/download.redacted.png)
