# Render: isolated v3 forecast release

Do not run the legacy seasonal Alembic migration or bootstrap training against
live PostgreSQL to fix missing columns: those paths remove existing rows.
The serving app also skips the destructive CSV loader in production.

1. Build after installing the existing requirements:

       python -m app.scripts.build_forecast_catalog

   This requires a fresh checkout and trains regression models against a
   separate SQLite catalog inside the ignored models directory. It never
   connects to the serving database. The build fails unless all 471 expected
   models are present. No binary model files should be committed.

2. Before a live deploy, confirm a DB backup or recovery point. In the Render
   environment run the preview and review the listed column additions:

       python -m app.scripts.repair_forecast_schema

   For the approved deploy, keep the current seasonal-results secret-file
   setup, check that app/data/models/release-v3/READY exists, run the same script
   with --apply, and set FIELD_FORECAST_CATALOG=1 for the existing uvicorn start
   command. Preview/apply must use the explicit serving DATABASE_URL. The helper
   adds columns but does not delete, backfill, or stamp an Alembic revision.
   Do not run the old migrations blindly after this repair.

3. Wait for Render Live, verify /api/models/status is ready (471/471), and run
   a normal Dashboard forecast for Rice / Rangpur / Boro. Confirm history saves
   to the serving database and the UI identifies regression v3. The separate
   Seasonal Yield report is not a substitute for this check.
