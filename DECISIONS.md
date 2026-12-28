# Decisions

Choices made while building LUMEN, with the reason for each. Newest at the bottom.

| # | Decision | Reason |
|---|---|---|
| 1 | The problem PDF was compared with the build plan. No conflict was found. Where they ever disagree, the PDF wins. | The PDF is the official specification. |
| 2 | Solo entry. The project is named LUMEN and the documents name Urooj Aslam. | Entrant's answer. |
| 3 | The web app does not copy the concept image. Three different directions are sketched first, and the boldest one that runs smoothly is built. It stays medical, bright and elegant, with no dark mode or neon. | Entrant's answer. It replaces the concept description in Phase 4 of the plan. |
| 4 | Phase 4 may take up to 5 hours, but only after Phases 1 to 3 pass. | Entrant's answer. Correctness, privacy and code quality carry most of the score. |
| 5 | The dataset, the problem PDF, keys and all pipeline outputs are git-ignored from the first commit. | They must never reach the public repository. |
| 6 | GitHub Pages serves the `docs/` folder of `main`. | One branch and no build workflow. No patient row is ever published there. See 22. |
| 7 | The build uses more, smaller subagents than the plan's limit of three: about six at once, with only one allowed to load large files into memory. | Entrant's request during the build. Free memory on the laptop is the limiting factor. |
| 8 | `docs/FINALS_PREP.md` and `SUBMIT.md` are git-ignored. The entrant gets them as files. | They are private preparation notes, and the repository is public. |
| 9 | No invented patients. Bad inputs and test folders are made from the given CSV files, by copying rows and changing one field. The fake-patient generator in the plan was written, then removed before it was committed. | The PDF says to use only the given data and test data created from it. The entrant asked for the same. |
| 10 | Dates are the first 10 characters as written. No time zone conversion, although the profile suggests that timestamps are UTC and condition dates are local. | The PDF says to use the calendar dates as written in the files. |
| 11 | Total protein of 20 g/dL or more, and globulin under 10 g/L, get a corrected unit label. | The labelled value cannot occur in a living person, and the two groups of values do not overlap. Each corrected row is logged. |
| 12 | ECG images and waveforms (results longer than 1,000 characters) are removed and logged. | They are unique to one patient, so they act like an identifier, and they cannot be counted. |
| 13 | One line is one record. A line with an unclosed quote is rejected and logged. | The given files have no line breaks inside fields. This way one bad quote cannot swallow the rows after it. |
| 14 | An HbA1c outside 0.1% to 25% is rejected as impossible. Under 4% or over 20% is kept and flagged. | Values such as 48 "%" are in the wrong unit. Low values are common in this synthetic data, so removing them would change the data silently. |
| 15 | Lab values are compared to six decimals. | A rounding artefact such as 5.7000000000000002 must not count as above 5.7. |
| 16 | Quality-of-life scores and six very private results, such as HIV status, are removed and logged. See `pipeline/reference/withheld_tests.csv`. | The privacy audit showed that two of the scores add up to the exact age, also over 90. The others are not needed for any count. |
| 17 | Race, ethnicity and marital status are not released. | No query uses them, and together with the other fields they single out most patients. |
| 18 | The attack sample on disk has no names, addresses or ID numbers, and its IDs are new. | The privacy audit found full identities in the first version. The attacks never needed them. |
| 19 | The guard compares pairs of queries. Three or more combined queries are explained, not blocked. | The PDF asks for a written explanation. Refusing every small overlap would refuse most honest questions after a few queries. |
| 20 | A lab test that is not in our unit table gets its most common unit in the file as the standard. Rows in another unit are rejected and logged. | One unit per test must also hold in a folder with new tests, and we never guess a conversion. |
| 21 | Any metformin row includes rows that give only a brand name, such as Glucophage. | The PDF says "any metformin row". The given files have no such row, but another folder might. |
| 22 | The public demo is recorded on a test folder made from the given files: 1,500 patients with new random IDs, no identities, and some rows repeated. It holds only the report, counts that passed the guard, and attack results. The page says so. | The plan asked for fake data on the public page, but the entrant asked for no invented data. This follows both: test data, made only from the given files, without a single patient row. |
| 23 | The video shows the real run on the given files, with counts only. | The answer is part of the submission, and every number in the video has passed the guard. |
| 24 | On the cloud machine the four files came from the public Coherent Data Set bucket. | The organisers' link was blocked there. Row counts, rule counts and the answer are the same as with the organisers' files. |
| 25 | The web app shows one message per screen, and details open on demand. Text, pearls, walls and rings react to the pointer, and the flight is longer. The public link opens the app itself, and the video has its own page. | The entrant found the first version too wordy, hard to understand for a first-time visitor, and without visible depth. |
| 26 | The film and the proposal share one hook: one answer, and two numbers that stay hidden. The film has a score and sound effects, all calculated by `tools/film/score.py`. | The entrant asked for a cinematic film and a proposal with less text. The hook leads to our own feature, the guard with a memory. No music or sound from others means no licence question. |
| 27 | The page shows its text and a photograph of the scene first. The 3D scene is prepared in the background and fades in. Whoever stops scrolling between two texts is carried to the next one. three.js is a small build with only the parts in use. | The entrant waited long for the first screen, and the page could rest on half a text. |
| 28 | The live application runs at lumen.uroojaslam.me on the full output, and GitHub Pages keeps the recorded copy. Both say which one they are. | Judges must never take a recording for the real thing, or the other way round. |
| 29 | Four named checkpoints stand along the vessel, the answer is reached filter by filter, and all attacks can be launched at once. Counts between the filters are shown only for the official question, whose steps the report has already published. | The entrant wanted the architecture, the question and the attacks to be impossible to misunderstand. Asking the guard for every step of a new question would use up its memory. |
