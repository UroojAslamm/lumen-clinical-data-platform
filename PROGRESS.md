# Progress

Read this first after any interruption. Do not restart finished work.

## Done

- Step 0: problem PDF and plan read; data downloaded to `data/coherent-clinical-data-csv/`; line counts match the PDF table.
- Environment: Python 3.12 in `.venv`, DuckDB, FastAPI, pytest, Playwright Chromium with WebGL, ffmpeg with H.264. Each was run once.

## In progress

- Nothing yet.

## Next

- Phase 1: profile the real files, as counts only, into `docs/DATA_PROFILE.md`. Then define table schemas and module interfaces.

## Notes

- DuckDB 2.0 relations have no `fetchone()`. Use `connection.execute(...).fetchone()`.

## Commands to verify

```
.venv\Scripts\python.exe -c "import duckdb; print(duckdb.connect().execute('select 1').fetchone())"
git status --short --ignored
```
