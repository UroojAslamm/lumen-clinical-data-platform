# Progress

Read this first after any interruption. Do not restart finished work.

## Done

- Step 0: problem PDF and plan read; data downloaded to `data/coherent-clinical-data-csv/`; line counts match the PDF table.
- Environment: Python 3.12 in `.venv`, DuckDB, FastAPI, pytest, Playwright Chromium with WebGL, ffmpeg with H.264. Each was run once.
- Module contract: `docs/ARCHITECTURE.md`.
- Phase 1 code: `pipeline/` (load, clean, reconcile, drugs, rules, reference tables) runs on the given folder, and every row reconciles.
- `verify/`: independent answer. It gives the same patients as the cleaned tables.
- `docs/DATA_PROFILE.md`.
- `api/`, `queries/`, `privacy/`, `run.py`: the full run passes on the given folder in about 45 seconds. The raw files, cleaned data and shifted release give the same patients, and the leak scan is clean.

## In progress (one subagent each)

- `redteam/` (rows from the given files, one field changed); `tests/test_clean.py`

## Next

- Run `python run.py --data ...` with the real `redteam/sample.py`, then `python run.py redteam`, all tests, audit. Then Phase 4.

## Notes

- DuckDB 2.0 relations have no `fetchone()`. Use `connection.execute(...).fetchone()`.

## Commands to verify

```
.venv\Scripts\python.exe -c "import duckdb; print(duckdb.connect().execute('select 1').fetchone())"
git status --short --ignored
```
