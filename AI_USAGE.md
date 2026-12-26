# AI usage

## Tools

Kiro, an AI coding agent inside the Kiro IDE (model chosen automatically by the tool), wrote most of the code
in this repository from the build spec and an implementation plan I supplied. I directed the work task by
task and approved each step.

## What the AI did

- Scaffolded the backend and front end and pinned the dependencies from a fresh install.
- Wrote the rules engine (BR-01 to BR-24), the database models and migration, the API, the React screens and
  the tests.
- Installed PostgreSQL 16 locally with `winget` and created the dev and test databases.
- Wrote the Dockerfiles, `docker-compose.yml`, the CI workflow, this README and this file.

## How the output was checked

- **Tests.** Every rule has table-driven tests, with the rule ID in the test name, covering the edge cases in
  the spec (the `-05:00` date example, the later row losing a duplicate, the 55-point score example, band and
  stage boundaries, exemption expiry on the as-of date, the mailbox fallback).
- **Independent recomputation.** `backend/scripts/independent_check.py` recomputes duplicates removed, stage
  counts, orphaned agents and the average score with pandas straight from the CSVs, sharing no engine code.
  It matched the engine on every figure.
- **Hand-checks against the data.** The exemption counts were checked row by row against `exemptions.csv`.
- **Invariants.** A test on the real data checks that stage and band counts sum to the register size, queue
  ranks have no gaps, scores are 0 to 100, and rows in minus duplicates equals agents.
- **Live runs.** The API was started against the local database, the real files were uploaded with curl, and
  the decision flow was run through the Vite proxy. `results/summary.json` is the live endpoint output and is
  byte-identical to the engine's output.
- **Mistakes found by checking.** A test fixture used the wrong dates, a sort test compared two different
  pages, and timestamps came out in the database's local time zone. All were fixed and are covered by tests.

## What was not verified

- Docker was run once, on Windows with Docker Desktop. It was not tested on Linux or macOS, and the GitHub
  Actions workflow has not run yet.
- The screens were tested with component tests and API calls, not by someone clicking through a browser,
  until the reviewer's own run.
- Where the spec was ambiguous the AI chose a reading. Each choice is listed in the README Assumptions.

## Responsibility

I am responsible for everything submitted and can explain it. The rules live in `backend/app/engine/`, and the
numbers in `rules_config.py`.
