"""Database performance harness. Measures only: it changes no application code or schema.

Usage (from the backend folder, with PGPASSWORD set for the fleetwatch role):
    python scripts/perf/run.py setup               create the scratch database fleetwatch_perf
    python scripts/perf/run.py load --copies 10    import 10 x the real data (3,000 agents)
    python scripts/perf/run.py bench               endpoint latency, query counts, index use
    python scripts/perf/run.py explain             EXPLAIN (ANALYZE, BUFFERS) for each read query
    python scripts/perf/run.py whatif              try suggested changes in rolled-back transactions
    python scripts/perf/run.py all                 the whole sequence for 1 and 10 copies

The database name must end in _perf (PERF_DATABASE_URL overrides the default).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.perf import common, load  # noqa: E402


def cmd_setup(args):
    url = common.perf_url()
    common.ensure_database(url)
    engine = common.perf_engine(url)
    print("database ready:", engine.url.render_as_string(hide_password=True))
    info = common.machine_info(engine)
    print(json.dumps(info, indent=2))


def cmd_load(args):
    engine = common.perf_engine()
    imported = load.import_scaled(engine, args.copies)
    import time
    time.sleep(1.5)  # let the statistics catch up before reading dead-row counts
    after_import = load.dead_tuples(engine)
    load.vacuum(engine, full=True)  # baseline starts compact; the bloat effect is measured separately (whatif)
    seeded = load.seed_decisions(engine)
    load.analyze(engine)
    sizes = load.table_sizes(engine)
    out = {"agents": agent_count(engine), "import": imported, "decisions": seeded,
           "state_right_after_imports_before_vacuum": after_import, "sizes": sizes}
    save(f"load-{out['agents']}-agents.json", out)
    print(json.dumps({k: out[k] for k in ("import", "decisions")}, indent=2))
    for name in ("agents", "agent_issues", "exemptions"):
        d = after_import[name]
        print(f'before vacuum: {name:<13} live={d["live"]:>6} dead={d["dead"]:>6} size={d["table_bytes"]/1024:.0f} kB')
    for t in sizes["tables"]:
        print(f'{t["name"]:<14} rows={t["rows"]:>6}  table={t["table_bytes"]/1024:>8.0f} kB  '
              f'indexes={t["index_bytes"]/1024:>8.0f} kB')
    return out


def agent_count(engine) -> int:
    from sqlalchemy import text
    with engine.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM agents")).scalar()


def save(name: str, payload: dict) -> Path:
    common.DOCS_PERF.mkdir(parents=True, exist_ok=True)
    path = common.DOCS_PERF / name
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    return path


def print_bench(results: list[dict]) -> None:
    print(f'{"scenario":<38}{"p50 ms":>9}{"p95 ms":>9}{"SQL":>5}{"db ms":>9}{"py ms":>9}{"bytes":>10}')
    for r in results:
        print(f'{r["name"]:<38}{r["p50_ms"]:>9.1f}{r["p95_ms"]:>9.1f}{r["sql_statements"]:>5}'
              f'{r["db_ms_mean"]:>9.1f}{r["python_ms_mean"]:>9.1f}{r["response_bytes"]:>10}')


def cmd_bench(args):
    from scripts.perf import bench
    engine = common.perf_engine()
    n = agent_count(engine)
    out = bench.run_bench(engine)
    out["agents"] = n
    out["environment"] = common.machine_info(engine)
    print_bench(out["results"])
    nb, na = out["noise_gauge_before"], out["noise_gauge_after"]
    print(f'noise gauge (no-database request) p50: before {nb["p50_ms"]} ms, after {na["p50_ms"]} ms')
    path = save(f"bench-{n}-agents.json", out)
    print("saved", path)
    return out


def cmd_explain(args):
    from scripts.perf import explain
    engine = common.perf_engine()
    n = agent_count(engine)
    out = explain.run_explain(engine)
    common.DOCS_PERF.mkdir(parents=True, exist_ok=True)
    (common.DOCS_PERF / f"explain-{n}-agents.txt").write_text(out["text"], encoding="utf-8")
    save(f"explain-{n}-agents.json", {"agents": n, "plans": out["plans"]})
    print(f'{"scenario":<36}{"exec ms":>9}{"plan ms":>9}  notes')
    for p in out["plans"]:
        notes = []
        if p["seq_scans"]:
            notes.append("seq:" + ",".join(sorted(set(p["seq_scans"]))))
        if p["index_scans"]:
            notes.append("idx:" + ",".join(sorted(set(p["index_scans"]))))
        if p["bitmap_index_scans"]:
            notes.append("bitmap:" + ",".join(p["bitmap_index_scans"]))
        if p["rows_removed_by_filter"]:
            notes.append(f'filtered={p["rows_removed_by_filter"]}')
        if p["subplans"]:
            notes.append(f'subplans={p["subplans"]}')
        if p["disk_sort"]:
            notes.append("DISK SORT")
        print(f'{p["scenario"]:<36}{p["execution_ms"]:>9.2f}{p["planning_ms"]:>9.2f}  {" ".join(notes)}')


def cmd_whatif(args):
    from scripts.perf import whatif
    engine = common.perf_engine()
    n = agent_count(engine)
    out = whatif.run_whatif(engine)
    out["agents"] = n
    save(f"whatif-{n}-agents.json", out)
    print("schema unchanged after rolled-back experiments:", out["schema_unchanged_after_rolled_back_experiments"])
    print("schema unchanged at the end:", out["schema_unchanged_at_end"])
    for exp in out["experiments"]:
        print("\n##", exp["experiment"])
        for r in exp["results"]:
            print("  ", {k: v for k, v in r.items() if v is not None})


def cmd_all(args):
    """The reference run: the real data (300 agents), then the scaled data (3,000 agents)."""
    cmd_setup(args)
    for copies in (1, 10):
        print(f"\n========== {copies * 300} agents ==========")
        args.copies = copies
        cmd_load(args)
        cmd_bench(args)
        cmd_explain(args)
        if copies == 10:
            cmd_whatif(args)


COMMANDS = {"setup": cmd_setup, "load": cmd_load, "bench": cmd_bench, "explain": cmd_explain,
            "whatif": cmd_whatif, "all": cmd_all}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=sorted(COMMANDS))
    parser.add_argument("--copies", type=int, default=10, help="copies of the real data (10 = 3,000 agents)")
    args = parser.parse_args(argv)
    COMMANDS[args.command](args)


if __name__ == "__main__":
    main()
