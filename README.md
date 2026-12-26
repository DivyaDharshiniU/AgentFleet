# Fleetwatch

Internal web app for the AI governance team. It imports four CSV exports (agents, employees, connectors,
exemptions), cleans them by business rules BR-01 to BR-24, scores each agent for risk, places it on the
inactivity ladder, works out who would be notified, and builds a prioritised review queue. Reviewers record
Keep, Disable or Retire decisions. The rules are in [BUILD_SPEC.md](BUILD_SPEC.md).

Stack: FastAPI, SQLAlchemy and Alembic on PostgreSQL 16; React, TypeScript and Vite.

## Run it

### One command (Docker)

```
docker compose up --build
```

Open http://localhost:5173 (UI) or http://localhost:8000/docs (Swagger). The backend runs
`alembic upgrade head` before it starts. Nothing is loaded automatically: use **Upload data** in the UI, or
`POST /api/imports` in Swagger, with the four files in `data/`.

Settings have defaults and can be overridden with environment variables or a `.env` file next to
`docker-compose.yml`: `POSTGRES_USER`, `POSTGRES_DB`, `AS_OF_DATE`, `CREDIT_PRICE_USD`,
`GOVERNANCE_MAILBOX`. No password is stored in the repo: the Compose database uses Postgres `trust`
authentication, which is acceptable because its port is not published and only the backend container can
reach it. Postgres prints a warning about this at start-up. Do not reuse this setup outside local use.

> Tested on Windows with Docker Desktop 4.103 (WSL 2): all three containers start, the migration runs, and
> uploading the files in `data/` through the UI proxy gives a summary identical to `results/summary.json`.
> Stop with `docker compose down` (add `-v` to delete the database volume).

### Without Docker

Needs Python 3.12, Node 22 or later and a local PostgreSQL.

```
# database (once), in psql as a superuser
#   CREATE ROLE fleetwatch LOGIN PASSWORD '<choose-your-own>' CREATEDB;
#   CREATE DATABASE fleetwatch OWNER fleetwatch;
#   CREATE DATABASE fleetwatch_test OWNER fleetwatch;   -- only needed to run the tests

# backend
cd backend
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
set PGPASSWORD=<the-password-you-chose>                                  # Linux/macOS: export
set DATABASE_URL=postgresql+psycopg://fleetwatch@localhost:5432/fleetwatch  # Linux/macOS: export
alembic upgrade head
uvicorn app.main:app --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev                       # http://localhost:5173, proxies /api to :8000
```

The default `DATABASE_URL` is `postgresql+psycopg://fleetwatch@localhost:5432/fleetwatch`, with no password.
The driver reads the password from the `PGPASSWORD` environment variable, so nothing secret is committed.

## Tests

```
cd backend && pytest -q          # needs a Postgres with an empty database named fleetwatch_test
cd frontend && npm test
```

Backend tests use `TEST_DATABASE_URL` (default
`postgresql+psycopg://fleetwatch@localhost:5432/fleetwatch_test`, password from `PGPASSWORD`). **The test database is wiped
on every run**, so never point it at data you want to keep. If no database is reachable the database tests
are skipped and the rule tests still run. CI (`.github/workflows/ci.yml`) runs both suites against a
Postgres service, then builds the front end.

Rule tests carry the rule ID in their names (for example `test_br13_stage_boundaries`).

## Architecture

```
React UI --4 CSV files--> POST /api/imports --> parse in memory --> rules engine --> one DB transaction --> PostgreSQL
React UI --read--> GET agents, review-queue, summary, exports ---------------------------------------------> PostgreSQL
React UI --decision--> POST /api/agents/{id}/decision (insert only) --------------------------------------> PostgreSQL
```

- `backend/app/engine/` holds every business rule, with no database or web imports. `rules_config.py` holds
  the numbers (stage thresholds, risk points, band cut-offs, label lists). Each rule is a function tagged
  with its BR-xx ID. `pipeline.py` runs them in order.
- `AS_OF_DATE` (default 2026-12-15), `CREDIT_PRICE_USD` (0.01) and `GOVERNANCE_MAILBOX` come from
  environment variables (`backend/app/settings.py`). The system clock is never used.
- An import replaces the register tables in one transaction and adds an `import_runs` row. A failure rolls
  back and leaves the old data. `decisions` is never touched by an import.
- `GET /api/summary` is built from the agents table and the latest import run, using the same
  `build_summary` function as the engine. It never reads decisions.
- `results/summary.json` is the output of `GET /api/summary` after importing the supplied data with no
  decisions.

## Assumptions

Where the spec is silent or ambiguous, this is what the code does.

**Import and decisions**
- There is no auto-load and no seed script. The dashboard and register show an empty-state message until
  files are uploaded. The upload comes from the UI Upload dialog or Swagger.
- Each import replaces the register data (agents, issues, employees, connectors, exemptions) and keeps decisions.
- Changing a decision is allowed. A new decision adds a row, earlier rows are kept, and the newest row is the
  current decision. There are no rules about which decision may follow which.
- A decision does not change the agent's stage or any summary number. Any decision removes the agent from
  the open queue. `review_queue_size` in the summary still counts decided agents.
- Decisions stay in the table when the agent is missing from a later export. They are hidden until the agent
  returns.
- Keep note length is counted after trimming spaces. The reviewer name is free text, not a sign-in.
- `GET /api/summary` returns 404 before the first import.

**Cleaning**
- Raw values are not stored. Only cleaned values and issue codes are kept.
- Date checks run in this order: format and calendar validity first (`INVALID_DATE`), then the future check
  (`FUTURE_DATE`). A date-time is converted to UTC before the future check, so `2026-12-15T22:00:00-05:00`
  counts as 2026-12-16 and is future.
- Date formats are strict. Fractional seconds, a space instead of `T`, a lower-case `z` and offsets without a
  colon (`+0500`) are invalid.
- Credits must be ASCII digits only. Leading zeros are accepted.
- Known connectors are stored under the spelling in `connectors.csv`. Each unknown connector gets one
  `UNKNOWN_CONNECTOR` code.
- If two directory rows or two connector rows share a key, the later row wins.
- An unparseable `exported_at` sorts as the oldest row (the spec says it is always valid).

**Ownership, ladder, exemptions**
- A directory status other than Active, On Leave or Terminated, or a connector tier other than Low, Medium or
  High, makes the whole import fail with a 400 that names the value. The real data has none.
- An exemption's `expires_on` may be in the future. Only blank, invalid or before-`AS_OF_DATE` values count as
  `EXEMPTION_EXPIRED`. `valid_exemptions` counts agents, not rows, and includes agents at Active or Data issue.

**Notices**
- A terminated manager is treated as unreachable.
- When the owner is Terminated and the owner's manager is reachable, that manager is the owner contact. The
  manager contact is then that person's own manager, if reachable.

**Queue and API**
- Queue reasons are `HIGH_RISK`, `ORPHANED`, `STAGE_DISABLE`, `STAGE_RETIRE` and `STAGE_DATA_ISSUE`.
- The engine ranks every queue member. The API hides agents with a decision.
- `average_risk_score` and `reclaimable_usd` are JSON numbers.
- Register search is a case-insensitive substring match on id, name, owner email and description.

## Out of scope

Charts, sign-in, an audit view, Kubernetes and vulnerability scanning, as agreed.
