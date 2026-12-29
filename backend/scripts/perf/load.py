"""Load scaled data into the scratch database through the real import endpoint."""
import random

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from scripts.perf import common, scale

DECISION_SHARE = 0.30   # share of agents that get at least one decision
REPEAT_SHARE = 0.10     # share of those that get a second and third decision
SEED = 20261215


def read_real_files() -> dict[str, bytes]:
    return {k: (common.DATA_DIR / f"{k}.csv").read_bytes() for k in scale.FILE_KINDS}


def make_client(engine):
    """In-process API client whose database sessions use the scratch engine."""
    from fastapi.testclient import TestClient

    from app.db.session import get_db
    from app.main import app

    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override
    return TestClient(app)


def upload(client, files: dict[str, bytes]):
    return client.post("/api/imports", files={k: (f"{k}.csv", v, "text/csv") for k, v in files.items()})


def import_scaled(engine, copies: int, repeats: int = 3) -> dict:
    """Import `copies` x the real data `repeats` times (each import replaces the last)."""
    files = scale.scale_files(read_real_files(), copies)
    client = make_client(engine)
    times, counts, dbs = [], [], []
    body = {}
    for _ in range(repeats):
        with common.QueryRecorder(engine) as rec, common.timed() as t:
            response = upload(client, files)
        assert response.status_code == 200, response.text
        body = response.json()
        times.append(t["ms"])
        counts.append(rec.count)
        dbs.append(rec.db_ms)
    return {
        "copies": copies,
        "csv_bytes": {k: len(v) for k, v in files.items()},
        "import_ms": common.summarize(times),
        "sql_statements_per_import": counts[-1],
        "db_ms_per_import": round(dbs[-1], 1),
        "result": {k: body[k] for k in ("rows_in_file", "duplicate_rows_removed", "agents_in_register",
                                        "employees_loaded", "connectors_loaded", "exemption_rows")},
    }


def analyze(engine) -> None:
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("ANALYZE"))


def vacuum(engine, full: bool = False) -> None:
    """VACUUM (ANALYZE) makes dead rows reusable. FULL also rewrites the tables so the files shrink."""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("VACUUM (FULL, ANALYZE)" if full else "VACUUM (ANALYZE)"))


def dead_tuples(engine) -> dict:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT relname, n_live_tup, n_dead_tup, "
                                 "pg_relation_size(relid) AS table_bytes FROM pg_stat_user_tables "
                                 "ORDER BY relname")).mappings().all()
    return {r["relname"]: {"live": r["n_live_tup"], "dead": r["n_dead_tup"],
                           "table_bytes": r["table_bytes"]} for r in rows}


def seed_decisions(engine) -> dict:
    """Give about 30% of agents a decision and a few of those more than one. Scratch database only."""
    common.assert_perf_database(str(engine.url.render_as_string(hide_password=False)))
    rng = random.Random(SEED)
    with engine.begin() as conn:
        ids = [r[0] for r in conn.execute(text("SELECT agent_id FROM agents ORDER BY agent_id"))]
        conn.execute(text("DELETE FROM decisions"))
        rows = []
        for agent_id in ids:
            if rng.random() >= DECISION_SHARE:
                continue
            extra = 2 if rng.random() < REPEAT_SHARE else 0
            for i in range(1 + extra):
                kind = rng.choice(["Keep", "Disable", "Retire"])
                note = "kept for the quarterly audit cycle" if kind == "Keep" else None
                rows.append({"a": agent_id, "d": kind, "n": note, "r": f"reviewer{rng.randint(1, 8)}"})
        if rows:
            conn.execute(text("INSERT INTO decisions (agent_id, decision, note, reviewer) "
                              "VALUES (:a, :d, :n, :r)"), rows)
    agents_with = len({r["a"] for r in rows})
    return {"decision_rows": len(rows), "agents_with_a_decision": agents_with, "agents": len(ids)}


def table_sizes(engine) -> dict:
    with engine.connect() as conn:
        tables = conn.execute(text("""
            SELECT c.relname AS name, c.reltuples::bigint AS est_rows,
                   pg_relation_size(c.oid) AS table_bytes, pg_indexes_size(c.oid) AS index_bytes,
                   pg_total_relation_size(c.oid) AS total_bytes
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind = 'r' ORDER BY c.relname""")).mappings().all()
        counts = {t["name"]: conn.execute(text(f'SELECT count(*) FROM "{t["name"]}"')).scalar() for t in tables}
        indexes = conn.execute(text("""
            SELECT relname AS table, indexrelname AS index, idx_scan, pg_relation_size(indexrelid) AS bytes
            FROM pg_stat_user_indexes ORDER BY relname, indexrelname""")).mappings().all()
    return {
        "tables": [{**dict(t), "rows": counts[t["name"]]} for t in tables],
        "indexes": [dict(i) for i in indexes],
    }
