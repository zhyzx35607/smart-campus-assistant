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
