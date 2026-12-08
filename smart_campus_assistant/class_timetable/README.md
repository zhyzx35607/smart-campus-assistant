# Semester class timetable

The module imports a CSV, expands it to actual semester dates, flags dated overlaps, and writes an ICS calendar with local wall times and an IANA timezone definition.

The required CSV columns are `Course`, `Weekday`, `Start`, `End`, and `Room`. `Teaching Weeks` is optional: leave it blank for every week, use ranges such as `1-4;7`, or use `Odd` / `Even` for alternating weeks. Week 1 is the Monday-to-Sunday week containing the semester start date. Semester boundaries and excluded dates are inclusive.

Run the included semester example with:

```bash
python -m smart_campus_assistant.class_timetable \
  --semester-start 2026-09-07 --semester-end 2026-12-18 \
  --timezone Asia/Shanghai --exclude 2026-10-05 --output class-timetable.ics
```

Pass a CSV path as the first argument to import another file. Run with `--template` to write a blank CSV header to `--output`.

## Browser walkthrough record

On 2026-12-04, the browser smoke walkthrough used Chromium against the Vite app started from `web-h5` with `npm run dev -- --host 127.0.0.1`. It followed the app navigation through **我的课表** and imported the original [semester sample](sample_timetable.csv).

1. The six CSV fields were mapped in the import form. The semester was set to 2026-09-07 through 2026-12-18, 16 teaching weeks, and `Asia/Shanghai`. The preview showed the first Monday meeting on 2026-09-07 and reported no overlaps in the imported sample.
2. A temporary Monday meeting from 09:30 to 10:00 produced an overlap warning for 15 teaching dates starting on 2026-09-07. It was deleted after checking the warning. The Physics Seminar room was edited to East Hall 110, and its even-week selection remained intact.
3. The exception date 2026-10-05 was added as a national holiday. Week 5 showed the date without either Monday course. After reload, the edited room and exclusion were still present.
4. The downloaded calendar contained 58 events with `Asia/Shanghai` timezone-aware start and end values and a `VTIMEZONE` definition. The odd-week lab appeared on 2026-09-09, 2026-09-23, 2026-10-07, 2026-10-21, 2026-11-04, 2026-11-18, 2026-12-02, and 2026-12-16. The even-week seminar appeared on 2026-09-17, 2026-10-01, 2026-10-15, 2026-10-29, 2026-11-12, 2026-11-26, and 2026-12-10. No event used the excluded date.

The TypeScript calendar suite, production build, and Ruff lint check passed. The web package has no separate JavaScript lint script. The changed web source passed Gitleaks scanning, and a review of the downloaded calendar found only course, room, date, time, and timezone fields with no student identifiers or contact details. The full web test command also encountered a 15-second timeout in the unrelated assignment-planner flow, while that flow passed on a targeted rerun.
