# Canonical application API

`src/backend` is the only application API implementation. It uses the operating AWS Vision/site/file/report behavior as its baseline and includes the reviewed Copilot and additional weekly-report modules in the same app. There is no second operating API source folder.

Install the root development requirements for tests, or this directory's requirements for the API. Supply `ALO_DATABASE_URL`, account/service identities, storage and origin settings privately. The app factory is `project_app:create_app`; startup never applies migrations.

Run `python -m pytest -q tests` from the repository root. The current Vision/site lifecycle routes are part of this app. Additional Copilot and weekly-report routes require `ALO_ENABLE_COPILOT=1` and `ALO_ENABLE_WEEKLY_REPORTS=1` respectively; publishing their code does not enable GPU providers or provision private configuration. The existing operating feature settings are preserved during deployment.

SQL files are migration history, not a reset script. Compare the installed schema and apply only necessary reviewed migrations with backups. The historical main.py import/query utilities are not the authenticated production app entrypoint. See [Project guide](../../docs/public/PROJECT_GUIDE.md).
