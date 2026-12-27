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
