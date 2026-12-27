# Progress

Read this first after any interruption. Do not restart finished work.

## Done

- Step 0: problem PDF and plan read; data downloaded to `data/coherent-clinical-data-csv/`; line counts match the PDF table.
- Environment: Python 3.12 in `.venv`, DuckDB, FastAPI, pytest, Playwright Chromium with WebGL, ffmpeg with H.264. Each was run once.
- Module contract: `docs/ARCHITECTURE.md`.
- `pipeline/load.py`: tested on small files, not yet on the real folder.

## In progress (one subagent each)

- `docs/DATA_PROFILE.md`; `api/` and `queries/`; `privacy/`; `pipeline/drugs.py`; `verify/`; `redteam/generate.py`

## Next

- After the profile: `pipeline/units.py`, `pipeline/clean.py`, `pipeline/reconcile.py`, then `run.py`.
- Compare the answer from `verify/`, staging and release. Then `redteam/attacks.py`, invariance tests, stability report, audit.

## Notes

- DuckDB 2.0 relations have no `fetchone()`. Use `connection.execute(...).fetchone()`.

## Commands to verify

```
.venv\Scripts\python.exe -c "import duckdb; print(duckdb.connect().execute('select 1').fetchone())"
git status --short --ignored
```
