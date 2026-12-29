"""Endpoint benchmark: latency, SQL statements, database time, response size and index use."""
import time

from sqlalchemy import text

from scripts.perf import common, load, scenarios

WARMUP = 3
RUNS = 30


def index_scans(engine) -> dict:
    """idx_scan per index. The statistics are flushed with a short delay, hence the pause."""
    time.sleep(1.5)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT relname, indexrelname, idx_scan "
                                 "FROM pg_stat_user_indexes")).all()
    return {f"{r[0]}.{r[1]}": r[2] for r in rows}


def table_seq_scans(engine) -> dict:
    time.sleep(1.5)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT relname, seq_scan, seq_tup_read, idx_scan, idx_tup_fetch "
                                 "FROM pg_stat_user_tables")).all()
    return {r[0]: {"seq_scan": r[1], "seq_tup_read": r[2], "idx_scan": r[3] or 0,
                   "idx_tup_fetch": r[4] or 0} for r in rows}


def measure(engine, client, scenario: scenarios.Scenario) -> dict:
    for _ in range(WARMUP):
        scenario.send(client)
    totals, dbs, counts, size, status = [], [], [], 0, 0
    for _ in range(RUNS):
        with common.QueryRecorder(engine) as rec, common.timed() as t:
            response = scenario.send(client)
        totals.append(t["ms"])
        dbs.append(rec.db_ms)
        counts.append(rec.count)
        size, status = len(response.content), response.status_code
    result = {
        "name": scenario.name, "group": scenario.group, "method": scenario.method,
        "path": scenario.path, "status": status, "response_bytes": size,
        "sql_statements": counts[-1],
        "db_ms_mean": round(sum(dbs) / len(dbs), 2),
        **common.summarize(totals),
    }
    result["python_ms_mean"] = round(result["mean_ms"] - result["db_ms_mean"], 2)
    if scenario.note:
        result["note"] = scenario.note
    return result


def noise_gauge(client, runs: int = 100) -> dict:
    """Time a request that never touches the database. If this changes between runs, the machine was
    busier or quieter, and all other numbers move with it."""
    ms = []
    for _ in range(runs):
        with common.timed() as t:
            client.get("/api/health")
        ms.append(t["ms"])
    return common.summarize(ms)


def run_bench(engine) -> dict:
    ids = scenarios.discover_ids(engine)
    client = load.make_client(engine)
    plan = scenarios.build_scenarios(ids)

    noise_before = noise_gauge(client)
    indexes_before, tables_before = index_scans(engine), table_seq_scans(engine)
    results = [measure(engine, client, sc) for sc in plan]
    indexes_after, tables_after = index_scans(engine), table_seq_scans(engine)
    noise_after = noise_gauge(client)

    with engine.begin() as conn:  # the write scenario leaves rows behind
        removed = conn.execute(text("DELETE FROM decisions WHERE reviewer = 'perf-bench'")).rowcount

    return {
        "scenario_ids": ids,
        "runs_per_scenario": RUNS, "warmup_runs": WARMUP,
        "noise_gauge_before": noise_before, "noise_gauge_after": noise_after,
        "results": results,
        "cleanup_removed_decision_rows": removed,
        "index_scans_during_bench": {k: indexes_after[k] - indexes_before.get(k, 0) for k in indexes_after},
        "table_scans_during_bench": {
            t: {k: tables_after[t][k] - tables_before.get(t, {}).get(k, 0) for k in tables_after[t]}
            for t in tables_after},
    }
