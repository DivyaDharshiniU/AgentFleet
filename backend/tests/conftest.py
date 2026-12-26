"""Shared fixtures. DB tests need a Postgres: set TEST_DATABASE_URL, or use the local default."""
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

BACKEND = Path(__file__).resolve().parents[1]
TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://fleetwatch:fleetwatch@localhost:5432/fleetwatch_test",
)


def reset_schema(url: str) -> None:
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    engine.dispose()


def migrate(url: str) -> None:
    os.environ["DATABASE_URL"] = url
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session")
def db_url():
    """An empty database with the schema built by the migrations."""
    engine = create_engine(TEST_DB_URL)
    try:
        with engine.connect():
            pass
    except Exception as exc:  # no database available
        pytest.skip(f"test database not reachable: {exc.__class__.__name__}")
    finally:
        engine.dispose()
    previous = os.environ.get("DATABASE_URL")
    reset_schema(TEST_DB_URL)
    migrate(TEST_DB_URL)
    yield TEST_DB_URL
    if previous is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = previous


@pytest.fixture()
def db_engine(db_url):
    engine = create_engine(db_url)
    yield engine
    engine.dispose()


DATA_DIR = BACKEND.parent / "data"
FILE_KINDS = ("agents", "employees", "connectors", "exemptions")


@pytest.fixture()
def clean_db(db_engine):
    """Empty all tables before a test."""
    with db_engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE agent_issues, agents, employees, connectors, exemptions, decisions, import_runs "
            "RESTART IDENTITY CASCADE"))
    return db_engine


@pytest.fixture()
def client(clean_db):
    """FastAPI TestClient wired to the test database."""
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    from app.db.session import get_db
    from app.main import app

    factory = sessionmaker(bind=clean_db, expire_on_commit=False)

    def override():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def real_files():
    """The supplied data pack as {kind: bytes}."""
    return {k: (DATA_DIR / f"{k}.csv").read_bytes() for k in FILE_KINDS}


def as_upload(files: dict) -> dict:
    return {k: (f"{k}.csv", v, "text/csv") for k, v in files.items()}
