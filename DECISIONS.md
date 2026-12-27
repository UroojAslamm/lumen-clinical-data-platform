# Decisions

Choices made while building LUMEN, with the reason for each. Newest at the bottom.

| # | Decision | Reason |
|---|---|---|
| 1 | The problem PDF was compared with the build plan. No conflict was found. Where they ever disagree, the PDF wins. | The PDF is the official specification. |
| 2 | Solo entry. The project is named LUMEN and the documents name Urooj Aslam. | Entrant's answer. |
| 3 | The web app does not copy the concept image. Three different directions are sketched first, and the boldest one that runs smoothly is built. It stays medical, bright and elegant, with no dark mode or neon. | Entrant's answer. It replaces the concept description in Phase 4 of the plan. |
| 4 | Phase 4 may take up to 5 hours, but only after Phases 1 to 3 pass. | Entrant's answer. Correctness, privacy and code quality carry most of the score. |
| 5 | The dataset, the problem PDF, keys and all pipeline outputs are git-ignored from the first commit. | They must never reach the public repository. |
| 6 | GitHub Pages serves the `docs/` folder of `main`. | One branch and no build workflow. Only generated fake data is ever published there. |
| 7 | The build uses more, smaller subagents than the plan's limit of three: about six at once, with only one allowed to load large files into memory. | Entrant's request during the build. Free memory on the laptop is the limiting factor. |
| 8 | `docs/FINALS_PREP.md` and `SUBMIT.md` stay on the laptop and are git-ignored. | They are private preparation notes, and the repository is public. |
