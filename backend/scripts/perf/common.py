"""Shared helpers for the database performance harness.

Nothing here changes the application. The harness only ever touches a scratch database whose
name ends in "_perf", because loading data empties the register tables.
"""
import os
import platform
import statistics
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
DATA_DIR = REPO / "data"
DOCS_PERF = REPO / "docs" / "perf"

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# The password comes from the PGPASSWORD environment variable, as for the app.
DEFAULT_PERF_URL = "postgresql+psycopg://fleetwatch@localhost:5432/fleetwatch_perf"


class PerfSafetyError(RuntimeError):
    """Raised when asked to run against a database that is not a scratch perf database."""


def perf_url() -> str:
    return os.environ.get("PERF_DATABASE_URL", DEFAULT_PERF_URL)


def assert_perf_database(url: str) -> str:
    """Refuse any database whose name does not end in _perf."""
    name = make_url(url).database or ""
    if not name.endswith("_perf"):
        raise PerfSafetyError(
            f"refusing to run against database {name!r}: the name must end in '_perf' "
            "because the harness empties the register tables"
        )
    return url


def ensure_database(url: str) -> None:
    """Create the scratch database if missing, then build the schema with the real migration."""
    assert_perf_database(url)
    parsed = make_url(url)
    admin = create_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"),
                              {"n": parsed.database}).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{parsed.database}"'))
    admin.dispose()

    from alembic import command
    from alembic.config import Config

    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        cfg = Config(str(BACKEND / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND / "alembic"))
        command.upgrade(cfg, "head")
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous


def perf_engine(url: str | None = None) -> Engine:
    return create_engine(assert_perf_database(url or perf_url()), pool_pre_ping=True)


# ---------------------------------------------------------------- statistics
def percentile(values: list[float], p: float) -> float:
    """Linear-interpolation percentile, p in 0..100."""
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * p / 100
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def summarize(ms: list[float]) -> dict:
    return {
        "n": len(ms),
        "p50_ms": round(percentile(ms, 50), 2),
        "p95_ms": round(percentile(ms, 95), 2),
        "min_ms": round(min(ms), 2),
        "max_ms": round(max(ms), 2),
        "mean_ms": round(statistics.fmean(ms), 2),
    }


# ----------------------------------------------------------- query recording
class QueryRecorder:
    """Counts the SQL an operation runs and how long the database spent on it."""

    def __init__(self, engine: Engine):
        self.engine = engine
        self.queries: list[dict] = []
        self._starts: list[float] = []
        self._active = False

    def _before(self, conn, cursor, statement, parameters, context, executemany):
        if self._active:
            self._starts.append(time.perf_counter())

    def _after(self, conn, cursor, statement, parameters, context, executemany):
        if self._active and self._starts:
            took = time.perf_counter() - self._starts.pop()
            self.queries.append({"statement": statement, "parameters": parameters,
                                 "ms": took * 1000, "executemany": executemany})

    def __enter__(self):
        event.listen(self.engine, "before_cursor_execute", self._before)
        event.listen(self.engine, "after_cursor_execute", self._after)
        self.queries.clear()
        self._active = True
        return self

    def __exit__(self, *exc):
        self._active = False
        event.remove(self.engine, "before_cursor_execute", self._before)
        event.remove(self.engine, "after_cursor_execute", self._after)

    @property
    def count(self) -> int:
        return len(self.queries)

    @property
    def db_ms(self) -> float:
        return sum(q["ms"] for q in self.queries)


@contextmanager
def timed():
    """Yields a dict that gets 'ms' filled in when the block ends."""
    box: dict = {}
    start = time.perf_counter()
    try:
        yield box
    finally:
        box["ms"] = (time.perf_counter() - start) * 1000


# --------------------------------------------------------------- environment
def machine_info(engine: Engine) -> dict:
    settings = ["server_version", "shared_buffers", "work_mem", "effective_cache_size",
                "random_page_cost", "max_connections", "jit"]
    with engine.connect() as conn:
        pg = {s: conn.execute(text(f"SHOW {s}")).scalar() for s in settings}
    return {
        "postgres": pg,
        "os": platform.platform(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count(),
    }
