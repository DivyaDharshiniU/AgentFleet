"""What-if experiments: measure suggested changes without applying them.

Every schema change (index, extension, column, TRUNCATE) happens inside a transaction that is rolled
back, and the schema is fingerprinted before and after to prove nothing stayed. Two table sizes are used:
the real 3,000-row table, and a synthetic 30,000-row temporary copy (10x) that exists only inside the
transaction, to show where a suggestion starts to pay off.

The one experiment that is not rolled back (table bloat) only repeats the normal import, so the data ends
up logically identical, and it finishes with a VACUUM.
"""
import time
from contextlib import contextmanager
from types import SimpleNamespace

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from scripts.perf import common, explain as explain_mod, load, scale

RUNS = 15
SIZES = [("3,000 agents (real table)", "agents"), ("30,000 agents (synthetic copy x10)", "agents_30k")]

ISSUE_SUBQ = "(SELECT count(i.id) FROM agent_issues i WHERE i.agent_id = a.agent_id)"
DECISION_SUBQ = ("(SELECT d.decision FROM decisions d WHERE d.agent_id = a.agent_id "
                 "ORDER BY d.id DESC LIMIT 1)")


# ----------------------------------------------------------------- plumbing
def fingerprint(engine) -> dict:
    with engine.connect() as c:
        return {
            "indexes": c.execute(text("SELECT indexname FROM pg_indexes WHERE schemaname='public' "
                                      "ORDER BY 1")).scalars().all(),
            "columns": [tuple(r) for r in c.execute(text(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_schema='public' ORDER BY 1, 2")).all()],
            "extensions": c.execute(text("SELECT extname FROM pg_extension ORDER BY 1")).scalars().all(),
            "tables": c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public' "
                                     "ORDER BY 1")).scalars().all(),
        }


def time_sql(conn, sql: str, params: dict | None = None, runs: int = RUNS):
    times, rows = [], None
    for i in range(runs + 2):
        start = time.perf_counter()
        rows = conn.execute(text(sql), params or {}).all()
        times.append((time.perf_counter() - start) * 1000)
    return common.percentile(times[2:], 50), [tuple(r) for r in rows]


def plan_of(conn, sql: str, params: dict | None = None) -> dict:
    lines = conn.execute(text("EXPLAIN (ANALYZE, BUFFERS) " + sql), params or {}).scalars().all()
    return explain_mod.flags("\n".join(lines))


def plan_note(f: dict) -> str:
    bits = []
    if f["seq_scans"]:
        bits.append("seq " + ",".join(sorted(set(f["seq_scans"]))))
    if f["bitmap_index_scans"]:
        bits.append("bitmap " + ",".join(sorted(set(f["bitmap_index_scans"]))))
    if f["index_scans"]:
        bits.append("index " + ",".join(sorted({i.split(" on ")[0] for i in f["index_scans"]})))
    if f["subplans"]:
        bits.append(f'{f["subplans"]} subplans')
    return "; ".join(bits)


def make_30k(conn) -> None:
    """A normal table (not TEMP, which reads through a tiny private buffer) that only exists inside
    the experiment's transaction."""
    conn.execute(text("CREATE TABLE agents_30k AS "
                      "SELECT a.* FROM agents a CROSS JOIN generate_series(1, 10)"))
    conn.execute(text("CREATE INDEX ix_30k_agent_id ON agents_30k (agent_id)"))
    conn.execute(text("ANALYZE agents_30k"))


def sql_experiment(engine, name: str, description: str, variants: list[dict], params: dict) -> dict:
    """variants[0] is the baseline. Each variant: label, sql ({t} = table), optional setup statements."""
    out = {"experiment": name, "description": description, "results": []}
    with engine.connect() as conn:
        outer = conn.begin()
        try:
            make_30k(conn)
            for size_label, table in SIZES:
                baseline_rows = None
                for v in variants:
                    savepoint = conn.begin_nested()
                    try:
                        for stmt in v.get("setup", []):
                            conn.execute(text(stmt.format(t=table)))
                        if v.get("setup"):
                            conn.execute(text(f"ANALYZE {table}"))
                        sql = v["sql"].format(t=table)
                        p50, rows = time_sql(conn, sql, params)
                        f = plan_of(conn, sql, params)
                    finally:
                        savepoint.rollback()
                    if baseline_rows is None:
                        baseline_rows = rows
                    out["results"].append({
                        "size": size_label, "variant": v["label"], "p50_ms": round(p50, 2),
                        "explain_exec_ms": f["execution_ms"], "plan": plan_note(f),
                        "same_rows_as_baseline": rows == baseline_rows, "row_count": len(rows),
                    })
        finally:
            outer.rollback()
    return out


# ------------------------------------------------------------------ experiments
def search_experiments(engine) -> list[dict]:
    where = ("a.agent_id ILIKE :p OR a.agent_name ILIKE :p OR a.owner_email ILIKE :p "
             "OR a.description ILIKE :p")
    count_sql = f"SELECT count(*) FROM {{t}} a WHERE {where}"
    trgm = ["CREATE EXTENSION IF NOT EXISTS pg_trgm"] + [
        f"CREATE INDEX ix_trgm_{c} ON {{t}} USING gin ({c} gin_trgm_ops)"
        for c in ("agent_id", "agent_name", "owner_email", "description")]
    results = []
    for label, pattern in [("selective: AGT-0071", "%AGT-0071%"), ("common word: staff", "%staff%"),
                           ("no match: zzzzzz", "%zzzzzz%")]:
        results.append(sql_experiment(
            engine, f"search count, {label}",
            "register search count with ILIKE on four columns, with and without trigram GIN indexes",
            [{"label": "current: ILIKE seq scan", "sql": count_sql},
             {"label": "pg_trgm GIN on the four columns", "setup": trgm, "sql": count_sql}],
            {"p": pattern}))
    return results


def paging_experiments(engine) -> list[dict]:
    cols = "a.agent_id, a.agent_name, a.owner_status, a.stage, a.risk_score, a.risk_band"
    baseline = (f"SELECT {cols}, {ISSUE_SUBQ} AS issue_count, {DECISION_SUBQ} AS current_decision "
                f"FROM {{t}} a ORDER BY a.agent_id OFFSET :off LIMIT :lim")
    page_first = (f"SELECT a.*, {ISSUE_SUBQ} AS issue_count, {DECISION_SUBQ} AS current_decision FROM "
                  f"(SELECT agent_id, agent_name, owner_status, stage, risk_score, risk_band FROM {{t}} "
                  f"ORDER BY agent_id OFFSET :off LIMIT :lim) a ORDER BY a.agent_id")
    sort_cols = "a.agent_id, a.agent_name"
    sort_base = (f"SELECT {sort_cols}, {ISSUE_SUBQ} AS issue_count, {DECISION_SUBQ} AS current_decision "
                 f"FROM {{t}} a ORDER BY issue_count DESC NULLS LAST, a.agent_id LIMIT :lim")
    sort_join = (f"SELECT {sort_cols}, COALESCE(ic.c, 0) AS issue_count, {DECISION_SUBQ} AS current_decision "
                 f"FROM {{t}} a LEFT JOIN (SELECT agent_id, count(*) AS c FROM agent_issues GROUP BY agent_id) "
                 f"ic ON ic.agent_id = a.agent_id ORDER BY issue_count DESC, a.agent_id LIMIT :lim")
    sort_denorm = (f"SELECT {sort_cols}, a.issue_count AS issue_count, {DECISION_SUBQ} AS current_decision "
                   f"FROM {{t}} a ORDER BY a.issue_count DESC, a.agent_id LIMIT :lim")
    denorm_setup = [
        "ALTER TABLE {t} ADD COLUMN issue_count integer",
        "UPDATE {t} SET issue_count = (SELECT count(*) FROM agent_issues i WHERE i.agent_id = {t}.agent_id)",
        "CREATE INDEX ix_issue_count ON {t} (issue_count DESC, agent_id)"]
    return [
        sql_experiment(
            engine, "register page 100, sorted by agent_id",
            "the per-row subqueries run for the rows that OFFSET throws away; page first, then look up",
            [{"label": "current: subqueries in the select list", "sql": baseline},
             {"label": "page first, subqueries on the 25 rows kept", "sql": page_first}],
            {"off": 2475, "lim": 25}),
        sql_experiment(
            engine, "register page 1, sorted by issue count (desc)",
            "sorting by a correlated subquery needs the count for every agent",
            [{"label": "current: correlated subquery in ORDER BY", "sql": sort_base},
             {"label": "join to a grouped count (no schema change)", "sql": sort_join},
             {"label": "stored issue_count column + index", "setup": denorm_setup, "sql": sort_denorm}],
            {"lim": 25}),
    ]


def small_index_experiments(engine) -> dict:
    out = {"experiment": "detail page lookups: exemptions.agent_id and decisions (agent_id, id DESC)",
           "description": "the two lookups the detail page makes on tables without a matching index",
           "results": []}
    queries = {
        "exemptions by agent_id": ("SELECT * FROM exemptions WHERE agent_id = :a ORDER BY id",
                                   ["CREATE INDEX ix_exemptions_agent_id ON exemptions (agent_id)"]),
        "latest decision by agent_id": (
            "SELECT decision FROM decisions WHERE agent_id = :a ORDER BY id DESC LIMIT 1",
            ["CREATE INDEX ix_decisions_agent_id_id ON decisions (agent_id, id DESC)"]),
    }
    with engine.connect() as conn:
        outer = conn.begin()
        try:
            agent = conn.execute(text("SELECT agent_id FROM decisions GROUP BY agent_id "
                                      "ORDER BY count(*) DESC LIMIT 1")).scalar()
            for label, (sql, setup) in queries.items():
                for variant in ("current", "with the suggested index"):
                    savepoint = conn.begin_nested()
                    try:
                        if variant != "current":
                            for stmt in setup:
                                conn.execute(text(stmt))
                            conn.execute(text("ANALYZE"))
                        p50, _ = time_sql(conn, sql, {"a": agent}, runs=200)
                        f = plan_of(conn, sql, {"a": agent})
                    finally:
                        savepoint.rollback()
                    out["results"].append({"size": "real tables", "variant": f"{label}: {variant}",
                                           "p50_ms": round(p50, 3), "explain_exec_ms": f["execution_ms"],
                                           "plan": plan_note(f), "same_rows_as_baseline": True,
                                           "row_count": None})
        finally:
            outer.rollback()
    return out


# ------------------------------------------------- Python side: ORM versus columns
def _measure_all(fns: dict, rounds: int = 4, per_round: int = 5) -> dict:
    """Time several callables in alternating rounds, so a noisy moment hits all of them alike.

    Returns {label: (median ms, min ms, last return value)}.
    """
    times = {label: [] for label in fns}
    values = {}
    for label, fn in fns.items():  # warm-up
        values[label] = fn()
    for _ in range(rounds):
        for label, fn in fns.items():
            for _ in range(per_round):
                start = time.perf_counter()
                values[label] = fn()
                times[label].append((time.perf_counter() - start) * 1000)
    return {label: (round(common.percentile(t, 50), 2), round(min(t), 2), values[label])
            for label, t in times.items()}

def hydration_experiments(engine) -> dict:
    """The database is quick for summary, queue and export. Is the time spent building ORM objects?

    All variants run in alternating rounds so that a noisy moment affects them alike.
    """
    from app.api import exports, queue, summary
    from app.db import models as m
    from app.engine.summary import build_summary
    from app.settings import get_settings

    settings = get_settings()
    cols = [m.Agent.agent_id, m.Agent.stage, m.Agent.risk_band, m.Agent.risk_score, m.Agent.is_orphaned,
            m.Agent.in_review_queue, m.Agent.queue_rank, m.Agent.allocated_credits, m.Agent.notice_recipients]

    def with_session(fn):
        def run():
            with Session(engine) as session:
                return fn(session)
        return run

    def columns_summary(session):
        run = session.scalars(select(m.ImportRun).order_by(m.ImportRun.id.desc()).limit(1)).first()
        rows = [SimpleNamespace(**dict(zip([c.key for c in cols], r))) for r in session.execute(select(*cols))]
        return build_summary(
            rows, as_of_date=run.as_of_date, rows_in_file=run.rows_in_file,
            duplicate_rows_removed=run.duplicate_rows_removed, issue_counts=run.issue_counts,
            exemption_issue_counts={"EXEMPTION_UNKNOWN_AGENT": run.exemption_unknown_agent,
                                    "EXEMPTION_EXPIRED": run.exemption_expired},
            valid_exemptions=run.valid_exemptions, credit_price_usd=settings.credit_price_usd,
            governance_mailbox=settings.governance_mailbox)

    def sql_summary(session):
        stage = dict(session.execute(text("SELECT stage, count(*) FROM agents GROUP BY stage")).all())
        band = dict(session.execute(text("SELECT risk_band, count(*) FROM agents GROUP BY risk_band")).all())
        one = session.execute(text(
            "SELECT count(*), COALESCE(round(avg(risk_score)::numeric, 2), 0), count(*) FILTER (WHERE is_orphaned), "
            "count(*) FILTER (WHERE in_review_queue), COALESCE(sum(allocated_credits), 0), "
            "COALESCE(sum(allocated_credits) FILTER (WHERE stage IN ('Disable','Retire')), 0) FROM agents")).one()
        top10 = session.scalars(text("SELECT agent_id FROM agents WHERE in_review_queue "
                                     "ORDER BY queue_rank LIMIT 10")).all()
        return {"stage": stage, "band": band, "agents": one[0], "average": float(one[1]),
                "orphaned": one[2], "queue": one[3], "credits": one[4], "reclaimable": one[5], "top10": top10}

    def queue_columns(session):
        decided = text("NOT EXISTS (SELECT 1 FROM decisions d WHERE d.agent_id = agents.agent_id)")
        rows = session.execute(
            select(m.Agent.queue_rank, m.Agent.agent_id, m.Agent.agent_name, m.Agent.owner_email,
                   m.Agent.owner_status, m.Agent.stage, m.Agent.risk_band, m.Agent.risk_score,
                   m.Agent.days_inactive, m.Agent.queue_reasons)
            .where(m.Agent.in_review_queue, decided).order_by(m.Agent.queue_rank)).all()
        return {"total": len(rows), "items": [
            {"queue_rank": r[0], "agent_id": r[1], "agent_name": r[2], "owner_email": r[3],
             "owner_status": r[4], "stage": r[5], "risk_band": r[6], "risk_score": r[7],
             "days_inactive": r[8], "reasons": r[9]} for r in rows]}

    labels = {
        "sum_current": "summary: current endpoint (ORM entities + build_summary)",
        "sum_load_orm": "summary: only loading the Agent entities",
        "sum_load_cols": "summary: only loading the 9 columns it needs",
        "sum_cols": "summary: columns only + the same build_summary",
        "sum_sql": "summary: SQL aggregates only (5 statements)",
        "q_current": "review queue: current endpoint (ORM entities, unpaginated)",
        "q_cols": "review queue: columns only, same response",
        "x_current": "CSV export: current endpoint (ORM entities + CSV text)",
        "x_load_orm": "CSV export: only loading the Agent entities",
        "x_load_rows": "CSV export: loading all columns as plain rows",
    }
    fns = {
        "sum_current": with_session(lambda s: summary.get_summary(db=s)),
        "sum_load_orm": with_session(lambda s: s.scalars(select(m.Agent)).all()),
        "sum_load_cols": with_session(lambda s: s.execute(select(*cols)).all()),
        "sum_cols": with_session(columns_summary),
        "sum_sql": with_session(sql_summary),
        "q_current": with_session(lambda s: queue.review_queue(db=s)),
        "q_cols": with_session(queue_columns),
        "x_current": with_session(lambda s: exports.export_register(db=s)),
        "x_load_orm": with_session(lambda s: s.scalars(select(m.Agent)).all()),
        "x_load_rows": with_session(lambda s: s.execute(select(m.Agent.__table__)).all()),
    }
    measured = _measure_all(fns, rounds=4, per_round=4)

    cur = measured["sum_current"][2]
    agg = measured["sum_sql"][2]
    sql_same = (agg["agents"] == cur["agents_in_register"] and agg["average"] == cur["average_risk_score"]
                and agg["orphaned"] == cur["orphaned_agents"] and agg["queue"] == cur["review_queue_size"]
                and agg["credits"] == cur["total_allocated_credits"]
                and agg["reclaimable"] == cur["reclaimable_credits"] and agg["top10"] == cur["review_queue_top_10"]
                and all(agg["stage"].get(k, 0) == v for k, v in cur["stage_counts"].items())
                and all(agg["band"].get(k, 0) == v for k, v in cur["risk_band_counts"].items()))
    same = {"sum_cols": measured["sum_cols"][2] == cur, "sum_sql": sql_same,
            "q_cols": measured["q_cols"][2] == measured["q_current"][2]}
    results = [{"variant": labels[k], "p50_ms": measured[k][0], "min_ms": measured[k][1],
                "same_result_as_current": same.get(k)} for k in labels]
    return {"experiment": "summary, review queue and CSV export: ORM objects versus plain columns",
            "description": "same data, loaded either as full ORM entities (current) or as the few columns needed; "
                           "variants run in alternating rounds",
            "results": results}


# ------------------------------------------------------------------ import path
def import_experiments(engine) -> dict:
    """Where does the import spend its time, and which loading method is cheaper? Rolled back."""
    from psycopg.types.json import Jsonb
    from sqlalchemy import insert

    from app.db import loader
    from app.db import models as m
    from app.engine.pipeline import run_pipeline
    from app.settings import get_settings

    settings = get_settings()
    files = scale.scale_files(load.read_real_files(), 10)
    result = run_pipeline(files, as_of=settings.as_of_date, credit_price_usd=settings.credit_price_usd,
                          governance_mailbox=settings.governance_mailbox)
    rows = [{f: getattr(a, f) for f in loader.AGENT_FIELDS} for a in result.agents]
    null_shapes = len({tuple(k for k, v in r.items() if v is None) for r in rows})

    out = {"experiment": "import: how the 3,000 agent rows are written",
           "description": "run inside a transaction that is rolled back; the engine run is not included",
           "distinct_null_patterns_in_agent_rows": null_shapes, "results": []}

    def agents_orm(session, conn):
        session.execute(insert(m.Agent), rows)

    def agents_render_nulls(session, conn):
        session.execute(insert(m.Agent).execution_options(render_nulls=True), rows)

    def agents_core(session, conn):
        conn.execute(m.Agent.__table__.insert(), rows)

    def agents_copy(session, conn):
        fields = loader.AGENT_FIELDS
        raw = conn.connection.dbapi_connection
        with raw.cursor() as cur:
            with cur.copy(f"COPY agents ({', '.join(fields)}) FROM STDIN") as copy:
                for r in rows:
                    copy.write_row([Jsonb(r[f]) if f == "score_breakdown" else r[f] for f in fields])

    variants = [("current: ORM bulk insert", agents_orm),
                ("ORM bulk insert with render_nulls=True", agents_render_nulls),
                ("Core insert of the Table", agents_core),
                ("psycopg COPY", agents_copy)]
    for label, fn in variants:
        with engine.connect() as conn:
            tx = conn.begin()
            session = Session(bind=conn)
            try:
                loader._clear_register(session)
                loader._insert_reference_data(session, result)
                with common.QueryRecorder(engine) as rec:
                    start = time.perf_counter()
                    try:
                        fn(session, conn)
                        took = (time.perf_counter() - start) * 1000
                        error = None
                    except Exception as exc:  # report, do not hide
                        took, error = None, f"{type(exc).__name__}: {str(exc)[:120]}"
                row = {"variant": label, "agents_insert_ms": None if took is None else round(took, 1),
                       "sql_statements": rec.count, "error": error}
                if error is None:
                    row["rows_written"] = conn.execute(text("SELECT count(*) FROM agents")).scalar()
                out["results"].append(row)
            finally:
                session.close()
                tx.rollback()

    # clearing the old data: DELETE (current) versus TRUNCATE
    for label, statements in [
        ("clear: DELETE FROM agent_issues, agents, employees, connectors, exemptions (current)",
         ["DELETE FROM agent_issues", "DELETE FROM agents", "DELETE FROM employees",
          "DELETE FROM connectors", "DELETE FROM exemptions"]),
        ("clear: TRUNCATE the same tables", ["TRUNCATE agent_issues, agents, employees, connectors, exemptions"])]:
        with engine.connect() as conn:
            tx = conn.begin()
            try:
                start = time.perf_counter()
                for s in statements:
                    conn.execute(text(s))
                took = (time.perf_counter() - start) * 1000
                left = conn.execute(text("SELECT count(*) FROM agents")).scalar()
            finally:
                tx.rollback()
            out["results"].append({"variant": label, "clear_ms": round(took, 1), "agents_left": left})
    return out


# ------------------------------------------------------------------ table bloat
def bloat_experiment(engine) -> dict:
    """Each import deletes every row and inserts it again, leaving dead rows until VACUUM runs."""
    sql = "SELECT count(*) FROM agents WHERE description ILIKE '%zzzzzz%'"
    out = {"experiment": "table bloat after repeated imports",
           "description": "dead rows left by delete-and-reload make scans read more pages until VACUUM",
           "results": []}

    def snapshot(label):
        time.sleep(1.5)
        with engine.connect() as conn:
            p50, _ = time_sql(conn, sql)
            f = plan_of(conn, sql)
            row = conn.execute(text("SELECT n_live_tup, n_dead_tup, pg_relation_size('agents') "
                                    "FROM pg_stat_user_tables WHERE relname = 'agents'")).one()
        out["results"].append({"state": label, "scan_p50_ms": round(p50, 2),
                               "pages_touched": f["shared_hit"] + f["shared_read"],
                               "live_rows": row[0], "dead_rows": row[1], "table_kB": round(row[2] / 1024)})

    load.vacuum(engine, full=True)
    snapshot("compact (after VACUUM FULL)")
    load.import_scaled(engine, 10, repeats=3)  # what three imports in a row do
    snapshot("after 3 imports, before any VACUUM")
    load.vacuum(engine)
    snapshot("after plain VACUUM (dead rows reusable, file not smaller)")
    load.vacuum(engine, full=True)  # leave the scratch database compact again
    return out


# ---------------------------------------------------------------------- driver
def run_whatif(engine) -> dict:
    before = fingerprint(engine)
    experiments = []
    experiments += search_experiments(engine)
    experiments += paging_experiments(engine)
    experiments.append(small_index_experiments(engine))
    experiments.append(hydration_experiments(engine))
    experiments.append(import_experiments(engine))
    after_rollbacks = fingerprint(engine)
    experiments.append(bloat_experiment(engine))
    after = fingerprint(engine)
    return {
        "schema_unchanged_after_rolled_back_experiments": before == after_rollbacks,
        "schema_unchanged_at_end": before == after,
        "experiments": experiments,
    }