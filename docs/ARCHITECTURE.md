# Architecture and interfaces

The contract between modules. Change it here first, then in the code.

## Flow

```
data folder            staging (private)          release (safe)             answers
4 CSV files  ->  text tables, parsed, cleaned  ->  pseudonyms, shifted  ->  API: counts only,
                 every rejected row logged         dates, no identifiers     10 or more, guarded
                                |                          |
                        quarantine log              leak scan must pass
                                |                          |
                       reconciliation             second opinion must agree
```

`python run.py --data <folder>` runs every step in order and exits with a non-zero code if a step fails.

## Folders

| Folder | Responsibility |
|---|---|
| `pipeline/` | Read, validate, clean and normalize the four files |
| `privacy/` | Pseudonyms, date shifting, release tables, leak scanner |
| `api/` | Query schema, cohort SQL builder, disclosure guard, HTTP endpoints |
| `queries/` | Cohort queries as small YAML files, including the research question |
| `verify/` | Independent answer in plain Python, sharing no code with the other folders |
| `redteam/` | Test folders made from the given files, and attacks |
| `web/` | Browser interface, no build step |
| `tests/` | pytest suite: small unit tests, and checks on the given data folder |

## Output folder (`out/`, git-ignored)

| Path | Content |
|---|---|
| `out/private/staging.duckdb` | Cleaned rows with original IDs and dates. Deleted at the end of a run |
| `out/private/guard.duckdb` | Cohorts behind answered queries, as pseudonyms. Kept between runs |
| `out/release/lumen.duckdb` | Release tables. Researchers reach them only through the API |
| `out/release/quarantine.csv` | One line per rejected, removed, repaired or flagged row |
| `out/release/report.json` | Reconciliation, rule counts, answer, waterfall, stability, checks |

The secret key is `.lumen/secret.key`, created on the first run and git-ignored. `LUMEN_KEY_FILE` can point elsewhere.

## Tables

Staging and release tables have the same names and columns, so one SQL builder serves both.
In staging, `pid` is the original ID and dates are real. In release, `pid` is a pseudonym and dates are shifted.

| Table | Columns |
|---|---|
| `patients` | `pid, birth_date, death_date, gender, race, ethnicity, marital` |
| `conditions` | `pid, start_date, stop_date, code, description, age` |
| `medications` | `pid, start_date, stop_date, code, description, ingredients, age` |
| `observations` | `pid, obs_date, code, description, value_num, value_text, unit, age` |
| `quarantine` | `file, row_number, rule, action, reason` |

- `age` is completed years on the real date of the event, computed before shifting. In release, 90 means "90 or over".
- `ingredients` is a sorted list of lower-case generic names.
- `value_num` is `DECIMAL(18,6)`, so a comparison with 5.7 is exact.
- `row_number` counts data records from 1, without the header.
- `action` is `rejected`, `removed`, `repaired` or `flagged`. `reason` is one fixed sentence per rule and never holds a raw value.
- In release, `birth_date` is blank for anyone who reaches 90, because it would reveal the exact age.

## Reconciliation

For each file: `rows read = rows kept + rows rejected + rows removed`. Repaired and flagged rows are kept.
A mismatch stops the run. `verify/` counts the records again with its own reader.

## Python interfaces

```python
# pipeline
load_folder(con, folder: Path) -> dict[str, int]      # creates raw_<file> text tables, returns records read
clean(con, today: date) -> None                       # creates staging tables and quarantine from raw_<file>
reconcile(con, records_read) -> list[dict]            # raises ReconciliationError on a mismatch
ingredients(description: str) -> tuple[str, ...]      # generic names from a drug description

# privacy
load_key(path: Path) -> bytes
pseudonym(key: bytes, patient_id: str) -> str         # "P-" and 20 characters, never shaped like a UUID
shift_days(key: bytes, patient_id: str) -> int        # never 0
build_release(staging_con, release_path: Path, key: bytes) -> None
scan(identifiers: Identifiers, paths: list[Path]) -> list[Hit]   # an empty list means clean

# api
load_spec(path: Path) -> CohortSpec
cohort(con, spec: CohortSpec) -> set[str]             # patient set, internal only
Guard(path, dataset_id, population: set[str]).release(label: str, pids: set[str]) -> Answered | Refused
create_app(release_dir: Path, private_dir: Path) -> FastAPI

# verify
second_opinion(folder: Path) -> dict                  # {"answer": int, "records": {file: int}}

# redteam
sample(source: Path, out: Path, patients: int, seed: int) -> None   # copies all rows of some patients
rewrite(source: Path, out: Path, ...) -> None         # shuffles, duplicates, renames IDs or shifts dates
run_attacks(sample: Path) -> list[AttackResult]       # changes one field of a given row, runs the real code
```

`clean` works on any DuckDB connection. The Attack vials in the web app use this to send a tiny in-memory
dataset through the same validation code as the real files. Test rows are never invented: each one is a row from
the given files with one field changed. The sample stays in `out/private/`, because it holds original IDs.

## Cohort query

```yaml
title: Research question
diagnosis: {code: "44054006"}
drug: {ingredient: metformin, form: any}          # form: any | single_ingredient
min_age_at_drug_start: 18                         # 0 to 90
lab: {code: "4548-4", op: ">", value: 5.7, when: after_first_drug}
```

`lab.op` is one of `> >= < <=`. `lab.when` is `any`, `after_first_drug` or `same_day_or_after_first_drug`.
At least one of `diagnosis`, `drug` and `lab` is required. Unknown fields are refused. All values are bound parameters.

## Disclosure guard

Every number that leaves the system passes through `Guard.release`: API answers, the waterfall and the stability report.
It refuses when any of these is true:

1. the count is under 10, including 0;
2. the rest of the population is 1 to 9 people;
3. either set difference with an earlier answered cohort is 1 to 9 people.

The run releases the research answer first, then the waterfall, then the stability variants, so the guard can only
hide the less important number. Repeating an answered query is always allowed. An operator can clear the history
with `python run.py guard-reset`.

## HTTP

| Method and path | Purpose |
|---|---|
| `GET /api/report` | Contents of `report.json` |
| `GET /api/options` | Diagnoses, drugs and numeric labs with at least 10 patients, as names and codes without counts |
| `POST /api/count` | Body: a cohort query. Returns `{"status": "answered", "count": n}` or `{"status": "refused", "rule", "message"}` |
| `GET /api/attacks` | Names and descriptions of the attacks |
| `POST /api/attacks/{name}` | Runs one attack and returns `{input, outcome, rule, reason}` |

There is no endpoint that returns rows, and no free SQL.
