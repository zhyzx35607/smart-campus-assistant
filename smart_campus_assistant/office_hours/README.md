# Instructor office hours

Run the API with `python -m uvicorn server.main:app`, then exercise publishing a
future slot, booking it as a student, and cancelling the appointment:

```bash
python -m smart_campus_assistant.office_hours.smoke --base-url http://localhost:8000
```

The workflow uses a unique course and instructor on each run, and the public
demo student `demo-001`.
