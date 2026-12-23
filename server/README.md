# Nebula University API

A synthetic, offline-first campus assistant backend. Run from the repository root with
`uvicorn server.main:app --reload`. SQLite creates its database under
`.campus-data/` by default. Set `CAMPUS_DB_PATH` to choose a separate database
and `CAMPUS_CORS_ORIGINS` to configure explicit browser origins.

The seeded demo identities are `demo-001` and `demo-002`. They are sample
records, not a real identity system. All schedule, classroom, lost-item, booking,
and community operations use SQLite. Reservation and lost-item transitions
serialize writes and use optimistic versions.

Optional OpenAI-compatible function selection and embeddings are configured with
`OPENAI_API_KEY`, `OPENAI_BASE_URL`, `CAMPUS_CHAT_MODEL`, and
`CAMPUS_EMBEDDING_MODEL`. The API starts and works without these settings.
Knowledge answers always quote the local clause corpus. Embedding vectors are
kept in memory for the lifespan of a process.

Install `server/requirements.txt` for runtime or `server/requirements-dev.txt`
for development. Run `python -m pytest -q server/tests` and
`python -m ruff check server`.

The `GET /api/notices` endpoint reads the shared `server/notices.json` source,
which is migrated from the three announcements previously rendered as static
content on the campus home page rather than maintained as a digest-only fixture.
It accepts an optional `date=YYYY-MM-DD` and repeatable `keyword` query
parameters; repeated keywords use OR matching against the notice title and
content. Omitting `date` selects the server's current date. The command-line
digest in `smart_campus_assistant.notice_digest` uses the same source and
filtering functions.
