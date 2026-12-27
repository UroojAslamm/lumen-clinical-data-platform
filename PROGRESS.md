# Progress

Read this first after any interruption. Do not restart finished work.

Deadline: 28 December 2026, 5:30 PM Dubai time. Everything must be ready by 12:00 PM Dubai time that day.

## Done

- **Phases 1 to 3** are complete: `pipeline/`, `privacy/`, `api/`, `queries/`, `verify/`, `redteam/`, `run.py`.
  Two independent audits (correctness, privacy) are done and their findings are fixed.
- Last full test run: 803 tests passed. `tests/test_web.py` was added later: 9 passed.
- Last full run on the given files: every row reconciled, the leak scan was clean, and the raw files, the cleaned data
  and the shifted release gave the same patients.
- `docs/DATA_PROFILE.md`, `docs/ARCHITECTURE.md`, `docs/WEB.md`, `design/DIRECTIONS.md`, `DECISIONS.md`, `AI_LOG.md`.
- GitHub Pages is on and serves `docs/`. It shows only a placeholder.

## In progress: Phase 4, web app

A first version works: `web/scene/` (three.js) and `web/js/` run together against the real API, and all six chapters
render on the laptop's AMD 820M chip. Both parts were still being polished when the work moved. Still to do:

- Look at every chapter at 1920x1080, 1366x768 and 390x844, and fix what looks cheap or overlaps.
- Not yet checked by the lead: the frost, each attack in the browser, changed questions, refused questions, keyboard
  use, reduced motion, no WebGL, phone layout, and frame times.
- One shader warning: `f_strandPosition` may be used uninitialized.
- Stop at the time box: Phase 4 may take 5 hours in total and began at 20:55 Dubai time on 27 December.

## Next: Phase 5, submission package

- `README.md`: setup, the one command, tests, red team, screenshots. Test it from a clean clone, on Windows and Linux.
- `docs/proposal.pdf`: exactly one page, under 5 MB. Design, rules with affected row counts, limits, what was left out
  and why, and the AI log.
- `AI_LOG.md`: real entries only. Keep it up to date.
- `docs/DEMO_SCRIPT.md`: 3 minutes, scene by scene, exact words and commands. The answer first, then the attacks.
- Demo video under 3 minutes, recorded with a headless browser, with captions, on GitHub Pages with a player page.
- Static walkthrough on GitHub Pages (`data-mode="static"`, see `docs/WEB.md`): test data only, clearly labelled, no
  patient rows.
- `docs/FINALS_PREP.md` and `SUBMIT.md` are git-ignored on purpose. In a cloud session they are lost when it ends, so
  send them to the entrant as files.
- Own feature to present: the differencing guard and the answer stability report.
- At the end: audit again, run all tests, check a clean clone, check both public links.

## Rules that stay in force

- Only the given data and test data created from it. No invented patients.
- Never commit data, keys, outputs or patient rows. Never write the expected answer or a patient ID into code or tests.
- The guard hides two stability variants. Never write their numbers in a public file.
- No force-push. Do not touch other repositories. The entrant submits the form.
- No further questions to the entrant: choose the safest option and record it in `DECISIONS.md`.

## Moving to another computer or a cloud session

Not in git, and not needed from the laptop: `data/`, `out/`, `.lumen/secret.key`, `.venv/`. Create them again:

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt && playwright install chromium
mkdir -p data && curl -L -c cookies.txt -b cookies.txt -A "Mozilla/5.0" -o data/data.zip "<link from the problem PDF>&download=1"
unzip data/data.zip -d data && rm cookies.txt
python run.py --data data/coherent-clinical-data-csv
```

- The zip has 44,870,871 bytes. Lines including headers: conditions 35,875, medications 371,211, observations 1,480,410,
  patients 3,540.
- A new key gives new pseudonyms and an empty guard history. The answer stays the same.
- The code has run only on Windows so far. Check on Linux: key and folder permissions (`privacy/keys.py`), fonts, and
  headless WebGL. A cloud machine has no graphics chip, so its frame times say nothing about real speed.
- The problem PDF and the entrant's build plan are not in the repository. Ask for them only if they are missing.

## Commands

On Windows use `.venv\Scripts\python.exe` instead of `python`.

```
python run.py --data data/coherent-clinical-data-csv
python run.py serve
python run.py query queries/examples/type_2_diabetes.yaml
python run.py redteam
python -m pytest
ruff check . && ruff format --check .
```

- Test the web app on a copy of `out/` (`run.py serve --out <copy>`), so experiments do not fill the real guard history.
- DuckDB 2.0 relations have no `fetchone()`. Use `connection.execute(...).fetchone()`.
