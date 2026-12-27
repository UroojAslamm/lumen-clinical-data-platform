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
- Run the tests in three parallel groups to save time.

## In progress

- Both audits are done and fixed. All 803 tests pass. Phases 1 to 3 are complete.
- Phase 4 is prepared: `design/DIRECTIONS.md` (direction C, inside the vessel, is chosen) and `docs/WEB.md` (contract).
  three.js and the fonts are in `web/`.

- Web app state (27 Dec, 22:00): `web/scene/` and `web/js/` both work together against the real API. All six chapters
  render on the AMD 820M. Two subagents (scene, interface) were still polishing when the API had errors. If they are
  gone: check every chapter by screenshot, test the frost, attacks, phone layout, keyboard and frame times.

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
