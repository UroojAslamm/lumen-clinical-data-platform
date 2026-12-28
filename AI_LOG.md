# AI log

Real entries only, written during the work.

## Tools

- **Claude Code** wrote and tested the code, with one lead agent and several subagents.
- **Claude chat** was used by the entrant for ideas and planning before the build.
- **An image tool** made a concept picture. It was used as inspiration only; the final design does not copy it.

## Entries

| Date | What AI did | What it got wrong | What was changed or rejected |
|---|---|---|---|
| 27 Dec | Checked that DuckDB runs on the laptop | Used `relation.fetchone()`, which DuckDB 2.0 removed | All code uses `connection.execute(...).fetchall()` |
| 27 Dec | Drafted the module contract | The first draft let staging data be "safe to share", did not say where the guard keeps its history, and mixed up rejected patients with unknown ones | Rewritten before any module was built: private and release folders are separate, and the history location, reset and release order are defined |
| 27 Dec | Wrote an independent answer check from the PDF text alone | Nothing found so far | Kept separate from the pipeline on purpose |
| 27 Dec | Profiled the four files | Suggested converting timestamps to New York time, which contradicts the PDF | Rejected. Dates stay as written |
| 27 Dec | Wrote a generator of invented patients for the bad input tests | The PDF allows only the given data and test data created from it. The entrant noticed | Removed. Tests now change rows taken from the given files |
| 27 Dec | Wrote the first cleaning SQL | An ambiguous column name, and a decimal overflow in the unit conversion, both stopped the first runs on the real files | Fixed after running on the full data |
| 27 Dec | Ran the leak scanner on the first full release | It stopped the run on ordinary words in hand-written documents that match synthetic surnames | Hand-written files are now searched for IDs, full names, addresses and numbers, but not for single names. Pipeline outputs are still searched for everything |
| 27 Dec | Wrote the loader and cleaning step, then had a second agent try to break them | An unclosed quote swallowed the next rows without a log entry, extra columns could clash with SQL names, and `1_0` was read as 10 | Each line is now one record, extra columns get neutral names, and only plain numbers are accepted. The tests that found the bugs stay in the suite |
| 27 Dec | Wrote the ignore rules | `*.csv` also ignored the unit reference tables, so a fresh clone would have failed | The three tables are now tracked. The final check runs from a clean clone |
| 27 Dec | Wrote 17 attacks on changed copies of given rows | They showed that the pipeline and the independent check disagreed about a diagnosis without a valid date. A guess about why the attacks were slow was also wrong | One rule for both: the date must be real. Measured first, then changed each attack to clean only the affected patient |
| 27 Dec | A fresh agent attacked our own privacy | No original identity was in the release, but: the attack sample on disk held full identities of 100 patients, two quality-of-life scores added up to the exact age over 90, three allowed counts could be combined to isolate one person, and the data profile showed results of single people | The sample has no identities, the scores and six very private results are removed and logged, unused demographics are gone, the profile hides small groups, and the three-query limit is explained in writing |
| 27 Dec | A second fresh agent audited correctness and repeated the answer with its own script | The answer held, but: brand-only metformin was missed without a warning, a mistyped folder deleted the last good release, changing the research question stopped the run, and mistakes in the reference tables or in the main command were not caught by any test | A brand table, a safe swap of releases, an independent check that follows small changes of the question, a `query` command, and end-to-end tests with a hand-worked answer |
| 27 Dec | Turned brand names into generic names, and tested every unit factor by hand | The first parser returned nothing for 16 brand-only names. The brand table comes from general knowledge and was not checked against RxNorm | A reference table with 164 brands. Five deliberate mistakes in the unit tables are now caught by tests |
| 27 Dec | Sketched three designs and built a first version of the web app | Work stopped for a while because the laptop lost its internet connection | Saved in git, then continued in the cloud |
| 27 Dec | Moved the work to a Linux cloud machine and ran everything there for the first time | The organisers' link was blocked on that machine | The same four files came from the public Coherent Data Set bucket. All row counts, all rule counts and the answer were the same as on the laptop |
| 27 Dec | Checked the web app: all 17 attacks, refusals, keyboard, phone, reduced motion, no WebGL | Two attack messages were technical English from a library, and one shader gave a warning | Plain words, and a shader without the warning |
| 27 Dec | Recorded the static demo and the video | The first demo recorder stopped on decimal numbers. The cloud machine has no graphics chip, so a normal screen recording was not possible | Fixed. The video is drawn frame by frame from the real app |
| 27 Dec | Wrote the README, the proposal and the demo script | Two sentences said more than was true, for example that the attacks alone prove every rule | Corrected before publishing |
| 27 Dec | Two fresh agents audited the public files: one checked every claim, one looked for private data | No wrong number and no private record. But one rule was described as if it only concerned people over 90, a page said "only counts" although it also shows row totals, and the live run in the demo script could disturb the open web app | All three corrected. The live run now writes to its own folder |
| 27 Dec | Rebuilt the web app after the entrant's review | The first version had far too much text, nothing reacted to the mouse, and white clouds behind the text hid most of the 3D. The public link opened a flat page | One message per screen, plain words, details on demand, and a scene that reacts to scrolling and pointing |
| 28 Dec | Made a cinematic film with sound, and a proposal that shows more than it tells | The first mix had no quiet and no loud parts, and some frames were black because the browser had already emptied the 3D canvas. The AI cannot hear, so it balanced the sound with measurements only | Every scene got its own loudness, and the picture is copied in time. The entrant listens before submitting |
| 28 Dec | Three helper agents worked at the same time on the checkpoints in the vessel, the research question and the attacks | The page called the pseudonym a "secret code", which hides that the holder of the key could link it back | The page now says "keyed pseudonymous identifier" and explains why that is not anonymous |
