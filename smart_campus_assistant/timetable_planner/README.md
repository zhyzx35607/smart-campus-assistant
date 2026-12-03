# Find Study Time Around Your Classes

The H5 study planner works offline in your browser. It does not connect to a university system. Import a weekly timetable, correct any rows, choose a study duration and preferred daily window, then add a suggested block and export your calendar.

## CSV format

Use a UTF-8 comma-separated file with this header row and one row per recurring class:

```csv
weekday,start,end,room,course
1,09:00,10:30,North Hall 101,Calculus I
```

`weekday` is `1` for Monday through `7` for Sunday. `start` and `end` use 24-hour `HH:MM` time; `end` must be later than `start`. `room` and `course` are text. The [synthetic sample timetable](sample_timetable.csv) has no personal or university data.

## Quickstart and end-to-end demonstration

From the repository root, start the existing H5 app:

```bash
cd web-h5
npm ci
npm run dev
```

Open the local Vite URL (normally `http://localhost:5173/`) and select **自习计划** (Study planner). Use the import control to choose `smart_campus_assistant/timetable_planner/sample_timetable.csv`. Review the weekly calendar and edit a class row if you need to correct its course, room, day, or time. Manual rows can also be added or removed in the planner.

In **查找自习时间** (Find Study Time), request **90 minutes** and set the preferred daily window to **09:00–18:00**. Choose a suggested opening from the results and add it to your week. The new study session should appear alongside your classes. Export the calendar and open the downloaded `.ics` file in a calendar reader; it contains this week's classes and the study session you just added, with local times converted for the calendar reader's timezone.

The sample has open 90-minute blocks within the chosen window, including Monday 10:30–12:00. Since classes repeat weekly, import the CSV again after making a fresh copy if you want to reset the demonstration.
