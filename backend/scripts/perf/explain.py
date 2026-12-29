"""Capture the SQL each read endpoint runs and explain it with EXPLAIN (ANALYZE, BUFFERS).

EXPLAIN ANALYZE really executes the query, so only SELECT statements are explained.
"""
import re

from scripts.perf import common, load, scenarios

SKIP_GROUPS = {"control", "write"}


def capture(engine, client, scenario) -> list[dict]:
    with common.QueryRecorder(engine) as rec:
        scenario.send(client)
    seen, unique = set(), []
    for q in rec.queries:
        sql = " ".join(q["statement"].split())
        if not sql.upper().startswith("SELECT") or sql in seen:
            continue
        seen.add(sql)
        unique.append({"statement": q["statement"], "parameters": q["parameters"]})
    return unique


def explain_one(engine, statement: str, parameters) -> str:
    with engine.connect() as conn:
        rows = conn.exec_driver_sql("EXPLAIN (ANALYZE, BUFFERS) " + statement, parameters).all()
    return "\n".join(r[0] for r in rows)


def flags(plan: str) -> dict:
    """Pull out the facts worth reading: scans, sorts, filtered rows, sub-plans, timing."""
    seq = re.findall(r"Seq Scan on (\w+)", plan)
    idx = re.findall(r"Index (?:Only )?Scan(?: Backward)? using (\w+) on (\w+)", plan)
    bitmap = re.findall(r"Bitmap Index Scan on (\w+)", plan)
    removed = [int(n) for n in re.findall(r"Rows Removed by Filter: (\d+)", plan)]
    sorts = re.findall(r"Sort Method: ([\w\s]+?)\s+(?:Memory|Disk):\s*(\d+)kB", plan)
    exec_ms = re.search(r"Execution Time: ([\d.]+) ms", plan)
    plan_ms = re.search(r"Planning Time: ([\d.]+) ms", plan)
    return {
        "seq_scans": seq,
        "index_scans": [f"{i} on {t}" for i, t in idx],
        "bitmap_index_scans": bitmap,
        "rows_removed_by_filter": sum(removed),
        "sorts": [{"method": m.strip(), "kb": int(k)} for m, k in sorts],
        "disk_sort": any("external" in m for m, _ in sorts),
        "subplans": len(re.findall(r"SubPlan \d+", plan)),
        "execution_ms": float(exec_ms.group(1)) if exec_ms else None,
        "planning_ms": float(plan_ms.group(1)) if plan_ms else None,
        "shared_hit": max([int(n) for n in re.findall(r"shared hit=(\d+)", plan)] or [0]),  # nodes repeat their children
        "shared_read": max([int(n) for n in re.findall(r"shared read=(\d+)", plan)] or [0]),
    }


def run_explain(engine) -> dict:
    ids = scenarios.discover_ids(engine)
    client = load.make_client(engine)
    out, text_parts = [], []
    for sc in scenarios.build_scenarios(ids):
        if sc.group in SKIP_GROUPS or sc.name.endswith(".missing"):
            continue
        sc.send(client)  # warm the caches
        for i, q in enumerate(capture(engine, client, sc), start=1):
            plan = explain_one(engine, q["statement"], q["parameters"])
            f = flags(plan)
            out.append({"scenario": sc.name, "statement_no": i, **f})
            text_parts.append(f"=== {sc.name}  (statement {i})\n{' '.join(q['statement'].split())}\n"
                              f"parameters: {q['parameters']}\n\n{plan}\n")
    return {"plans": out, "text": "\n".join(text_parts)}
