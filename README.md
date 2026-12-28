# LUMEN: Mini Clinical Data Platform

One question. One answer. And two numbers it will never show you.

Ask thousands of medical records a question. Get the answer. Never see a person.

Entry for Dumroo Hackathon 2026, Problem 3, by Urooj Aslam.

**[Explore the live application](https://lumen.uroojaslam.me/)** · **[Watch the recorded walkthrough](https://uroojaslamm.github.io/lumen-clinical-data-platform/video.html)** ·
[One-page proposal](docs/proposal.pdf) · [Demo script](docs/DEMO_SCRIPT.md)

| | What it is |
|---|---|
| [Live application](https://lumen.uroojaslam.me/) | The real app on the real pipeline output. Opens in the browser, nothing to install. Every question passes the guard, and only counts come back |
| [Recorded copy](https://uroojaslamm.github.io/lumen-clinical-data-platform/) | The same app on GitHub Pages with recorded answers from a smaller test dataset. Its numbers differ |
| On your computer | The [quick start](#quick-start) below runs everything locally |

![The answer in the web app](docs/images/answer.jpg)

## The answer

**66 patients** have type 2 diabetes, were 18 or over at their first metformin prescription, and had an HbA1c
result above 5.7% on a later day.

Three routes give the same patients: a separate check in plain Python on the raw files, the cleaned data, and the
release with pseudonyms and shifted dates. If they ever disagree, the run stops and nothing is released.

## Quick start

You need Python 3.11 or later and the four CSV files from the organisers.

Windows (PowerShell):

```
git clone https://github.com/UroojAslamm/lumen-clinical-data-platform
cd lumen-clinical-data-platform
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py --data <folder with the four CSV files> --serve
```

Linux and macOS:

```
git clone https://github.com/UroojAslamm/lumen-clinical-data-platform
cd lumen-clinical-data-platform
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py --data <folder with the four CSV files> --serve
```

The run takes about 30 to 70 seconds. It prints the report, then opens the web app at `http://127.0.0.1:8000`.
Nothing leaves your computer.

## Commands

| Command | What it does |
|---|---|
| `python run.py --data <folder>` | Runs the whole pipeline on any folder with the same four files |
| `python run.py serve` | Opens the web app on the last run |
| `python run.py query queries/examples/type_2_diabetes.yaml` | Counts any cohort from a small YAML file |
| `python run.py redteam` | Runs 17 attacks and prints each response |
| `python run.py guard-reset` | Forgets earlier answers (operator only) |

Use the Python from `.venv`, as in the quick start.

## How it works

```
4 CSV files -> check and clean -> pseudonyms, shifted dates -> leak scan -> guard -> counts
                    |
              quarantine log: every row that was removed, rejected, repaired or flagged
```

1. **Clean.** Every line is read as text, checked and brought into one form: one date format, generic drug names and
   one unit per lab test. For each file, rows read = rows kept + rejected + removed. If not, the run stops.
2. **Protect.** Patient IDs become keyed pseudonyms. All dates of a patient move by the same secret number of days, so
   the time between events stays exact. Ages over 90 are capped. Then a scanner searches every output for original
   names, IDs and addresses.
3. **Answer.** A question is a small YAML or JSON file, never SQL. The guard refuses a count under ten, a count that
   leaves out fewer than ten, and a count that differs from an earlier one by fewer than ten people.

### What happened to the given files

| File | Read | Kept | Rejected | Removed |
|---|---:|---:|---:|---:|
| patients | 3,539 | 3,539 | 0 | 0 |
| conditions | 35,874 | 35,874 | 0 | 0 |
| medications | 371,210 | 371,210 | 0 | 0 |
| observations | 1,480,409 | 1,406,403 | 0 | 74,006 |

Removed: 70,613 quality-of-life scores (two of them add up to the exact age) and very private results, 2,144 ECG images
and waveforms, and 1,249 exact copies. The [proposal](docs/proposal.pdf) lists the other rules.

## Two features to look at

- **The guard remembers.** Two harmless answers can reveal a person when you subtract them. LUMEN keeps the group behind
  each answered question and refuses a new one that is too close. In the web app, the screen freezes over.
- **The stability report.** It asks the research question again with one rule changed, and shows if the answer depends
  on that choice. Two variants are hidden, because they are too close to the official answer to be safe.

| Attack it | Ask too much |
|---|---|
| ![A blocked attack](docs/images/attack.jpg) | ![The frozen screen after a refusal](docs/images/refusal.jpg) |

## Tests

```
python -m pip install -r requirements-dev.txt
python -m pytest
ruff check . && ruff format --check .
```

There are over 800 tests. Those that need the given files look in `data/coherent-clinical-data-csv`, or in the folder
that `LUMEN_DATA` names. Without the files they are skipped and all others still run.

## Honest limits

- The release file is pseudonymized, **not anonymous**. Never share it. Researchers get counts only.
- The guard compares answers in pairs. Three or more answers, combined with care, could still isolate a person. A refusal
  also shows that a group is small or close to an earlier one, but never the number.
- Unit rules, plausibility limits and the brand name table come from general knowledge. No clinician reviewed them.
- Dates are used as written in the files, without time zone conversion.

More: [architecture](docs/ARCHITECTURE.md), [data profile](docs/DATA_PROFILE.md), [decisions](DECISIONS.md),
[AI log](AI_LOG.md), [web app](docs/WEB.md).

## Data and licences

The dataset is not in this repository. It is a CSV extract of the synthetic
[Coherent Data Set](https://registry.opendata.aws/synthea-coherent-data/) by MITRE, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The web app includes [three.js](https://threejs.org) (MIT)
and the fonts Fraunces and Instrument Sans (SIL Open Font License). Their licences are next to the files in `web/`.
