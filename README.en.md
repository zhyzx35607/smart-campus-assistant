# Nebula University · 星云大学

Smart Campus Assistant v2.0 is an open-source campus services platform for a fictional university. The browser demo provides policy Q&A, course and exam schedules, classroom availability, study-room reservations, instructor office-hour appointments, lost and found, and deadline-based assignment planning. The WeChat mini program can use the same API or answer sample questions offline. All bundled campus information and records are fictional.

[Browser demo](https://zhyzx35607.github.io/smart-campus-assistant/) · [Office-hour appointments](smart_campus_assistant/office_hours/README.md) · [Assignment planner quickstart](smart_campus_assistant/assignment_planner/README.md) · [中文文档](README.md)

## Browser and WeChat

- The browser demo runs without a login, backend, or model key. Offline reservations and lost-and-found records are stored in your browser.
- To develop the website locally, run `npm ci` and `npm run dev` in `web-h5`.
- Import the repository root into WeChat DevTools using the configured `touristappid`. Chat works offline by default. To use the local API, run `wx.setStorageSync('campusApiBase', 'http://localhost:8000')` in the DevTools console and reopen chat. DevTools can disable domain validation for local testing. Physical devices require an approved HTTPS request domain. Delete the storage entry to restore offline mode. Chat uses a fixed demo student ID.

## API

Use Python 3.12 with FTS5-enabled SQLite. The Docker image includes FTS5.

```bash
python -m pip install -r server/requirements-dev.txt
python -m uvicorn server.main:app
```

Alternatively, run `docker compose up --build -d`. Compose persists the database in a named volume and listens on port 8000 by default. Run `docker compose down --remove-orphans` when you finish.

Open the [OpenAPI documentation](http://localhost:8000/docs) or try a sample question.

```bash
curl http://localhost:8000/api/chat -H 'Content-Type: application/json' \
  -d '{"message":"图书馆借阅期限","student_id":"demo-001"}'
```

- `POST /api/chat` returns answers based on policy clauses and structured tool results where applicable. SQLite FTS5 ranks results with BM25, and the assistant explicitly declines questions when evidence is unavailable.
- `POST /api/tools/{name}` exposes schedule, classroom, study room, lost-and-found, and policy tools. See OpenAPI for request schemas.
- `/api/community/posts` supports tag filtering, publishing, likes, and comments with deterministic moderation.
- The textbook exchange page uses the same campus API to publish and search books, filter available/reserved/sold listings, reserve or cancel, and release or confirm an in-person handover. Listings and transitions persist in SQLite. It reuses `demo-001` and `demo-002`; it does not add a separate account system.
- The office-hours page lets instructors publish course appointments and review upcoming bookings. Students can filter slots by course, book or cancel, and see their upcoming appointments. Slots and bookings persist in SQLite when the API is enabled; the H5 also supports an offline browser demo.
- After starting the API, run `VITE_API_BASE_URL=http://localhost:8000 npm run dev` in `web-h5` to use the exchange page. Run `python -m smart_campus_assistant.textbook_exchange.smoke --base-url http://localhost:8000` to exercise listing, release, re-reservation, and handover.
- Run `python -m smart_campus_assistant.office_hours.smoke --base-url http://localhost:8000` to exercise instructor slot creation, student booking, review, and cancellation against the API.
- `CAMPUS_DB_PATH` selects the database. `CAMPUS_CORS_ORIGINS` accepts a comma-separated list of browser origins.
- Set `OPENAI_API_KEY` and `CAMPUS_CHAT_MODEL` to enable model-based tool selection. `CAMPUS_EMBEDDING_MODEL` enables semantic retrieval fused with BM25 using reciprocal rank fusion. `OPENAI_BASE_URL` selects a compatible provider. Enabled features send relevant queries to that provider.
- The demo simulates identity using student IDs. Deployments with real campus data need authentication and access controls.

## Verification and deployment

```bash
python -m ruff check server
python -m pytest -q server/tests
python -m pytest -q tests/test_textbook_exchange.py
npm ci
npm run typecheck
cd web-h5
npm ci
npm test
npm run build
```

A maintainer selects **GitHub Actions** as the source in **Settings → Pages → Build and deployment**. Subsequent successful `main` workflows publish the H5 site.

[MIT License](LICENSE)
