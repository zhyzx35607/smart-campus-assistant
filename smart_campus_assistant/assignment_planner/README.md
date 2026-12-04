# Coursework planner

The H5 app's **作业计划** tab keeps coursework for the current student in browser storage. Add an assignment or exam with its course, local deadline, effort estimate, notes, priority, and optional checklist. The upcoming, overdue, and completed views keep deadlines in date order; checklist steps and completion state survive reloads. Course names are suggested from the existing course schedule when available, and other courses can be entered directly.

Select deadline checkboxes to export only those items as timed `.ics` calendar events. The fictional starter list appears for the `demo-001` example profile. [`examples/assignments/coursework.csv`](../../examples/assignments/coursework.csv) has the same optional `course`, `due_at`, `type`, `priority`, `notes`, and pipe-separated `steps` fields and can be imported from the assignment page.

The Python command-line planner remains available for dividing remaining effort into daily study blocks:

```bash
python -m smart_campus_assistant.assignment_planner examples/assignments/coursework.csv --daily-minutes 90 --out /tmp/study-plan.ics
```

Run the app from `web-h5` with `npm ci` and `npm run dev`. Focused model checks run with `npm test -- --run src/assignment_planner.test.ts`; the real-app browser flow runs with `python3 scripts/smoke-assignment-planner.py` from the repository root after installing the web dependencies and Playwright Chromium. If `khal` is available on `PATH` (or provided through `KHAL_BIN`), the smoke imports the downloaded calendar into a temporary Khal calendar and checks its displayed local time; it still checks the event time directly when Khal is unavailable.
