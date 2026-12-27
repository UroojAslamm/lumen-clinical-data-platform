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
- `redteam/`: 17 attacks on changed copies of given rows, 0 got through. Each takes about one second.
- All 634 tests pass. Run them in three parallel groups to save time.

## In progress

- Both audits are done and their findings are fixed, except two small agents still at work:
  `pipeline/drugs.py` with a brand table, and `tests/test_reference.py`. Then run all tests once more.
- Phase 4 is prepared: `design/DIRECTIONS.md` (direction C, inside the vessel, is chosen) and `docs/WEB.md` (contract).
  three.js and the fonts are in `web/`.

## Next

- Phase 4: build `web/scene/` and `web/js/` with two subagents, then screenshots, speed check and polish. The laptop has a weak integrated graphics chip (AMD 820M).
- For the static demo: fake or sample-based data only, clearly labelled, no patient rows.
- Phase 5: documents, video, static demo, clean-clone test.

## Notes

- DuckDB 2.0 relations have no `fetchone()`. Use `connection.execute(...).fetchone()`.

## Commands to verify

```
.venv\Scripts\python.exe run.py --data data\coherent-clinical-data-csv
.venv\Scripts\python.exe run.py redteam
.venv\Scripts\python.exe -m pytest
.venv\Scripts\ruff.exe check .
```
