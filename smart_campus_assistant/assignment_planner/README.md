# Assignment planner

Enter one assignment per CSV row with `title`, `deadline` (`YYYY-MM-DD`), and `estimated_minutes`. Add optional `completed_minutes` to account for work already done. The sample list at [`examples/assignments/coursework.csv`](../../examples/assignments/coursework.csv) is synthetic.

From the repository root, generate a daily plan using a 90-minute budget:

```bash
python -m smart_campus_assistant.assignment_planner examples/assignments/coursework.csv --daily-minutes 90 --out /tmp/study-plan.ics
```

The planner allocates work by earliest deadline, starts today, and never assigns more than the daily budget. It writes scheduled date reminders to the iCalendar file and prints any remaining minutes that cannot fit before their deadline as `UNSCHEDULED`. Calendar entries show the date and planned minutes; they do not claim a clock time because the daily budget does not include one.

## Use the assignment page

Start the existing H5 app from `web-h5` with `npm ci` and `npm run dev`, then select **作业计划** (Assignment plan). Import `examples/assignments/coursework.csv` or add work manually, set your daily study budget, and choose **重新安排剩余工作**. You can adjust estimates and block dates or durations, mark blocks complete, and replan. Any work that cannot fit before its deadline remains listed as unscheduled; edited dates over the daily budget or past a deadline are called out.

Choose **导出 iCalendar** to download the remaining work as all-day date reminders, then import the `.ics` file into your calendar app. Choose **打印清单** for a paper copy of the plan.
