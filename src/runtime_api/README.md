# Application API and database

FastAPI/SQLAlchemy application code and PostgreSQL migration history. Current API modules were compared with a deployed read-only snapshot on 2026-12-03; older import/admin utilities are retained separately in this directory. No credentials or operating database contents are included.

Install `src/runtime_api/requirements.txt`; supply `ALO_DATABASE_URL` from your private environment. Add `src/runtime_api`, `src/portal`, `src/vision` and `src/reporting` to PYTHONPATH when running the full application. `project_app:create_app` is an app factory; it does not create tables or run migrations on startup.

SQL 001–015 is ordered migration history, not a one-command reset script. Existing databases need a schema comparison and only unapplied migrations, with a verified backup and rollback plan. Some historical migrations consolidate data or remove compatibility views. Never rerun the sequence against production blindly.

`src/portal` contains the session/role/CSRF gateway. Account stores, API identities, tokens, DB configuration, uploads, model weights and live data are supplied privately. Public checkout setup and tested limits: [Project guide](../../docs/public/PROJECT_GUIDE.md).
