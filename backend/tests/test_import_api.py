import pytest
from sqlalchemy import text

from app.db import loader
from tests.conftest import as_upload


def count(engine, table):
    with engine.connect() as c:
        return c.execute(text(f"SELECT count(*) FROM {table}")).scalar()


def test_import_real_data_returns_counts_and_fills_tables(client, clean_db, real_files):
    r = client.post("/api/imports", files=as_upload(real_files))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rows_in_file"] - body["duplicate_rows_removed"] == body["agents_in_register"]
    assert count(clean_db, "agents") == body["agents_in_register"]
    assert count(clean_db, "employees") == body["employees_loaded"]
    assert count(clean_db, "connectors") == body["connectors_loaded"]
    assert count(clean_db, "exemptions") == body["exemption_rows"]
    assert count(clean_db, "import_runs") == 1
    assert count(clean_db, "agent_issues") == sum(body["issue_counts"].values())


def test_import_stores_cleaned_values(client, clean_db, real_files):
    client.post("/api/imports", files=as_upload(real_files))
    with clean_db.connect() as c:
        row = c.execute(text("SELECT agent_id, risk_score, stage, notice_recipients, score_breakdown "
                             "FROM agents WHERE in_review_queue AND queue_rank = 1")).one()
    assert row.agent_id == row.agent_id.upper() and 0 <= row.risk_score <= 100
    assert sum(row.score_breakdown.values()) >= row.risk_score  # equal unless capped


def test_reimport_replaces_data_without_duplicating(client, clean_db, real_files):
    first = client.post("/api/imports", files=as_upload(real_files)).json()
    second = client.post("/api/imports", files=as_upload(real_files)).json()
    assert count(clean_db, "agents") == first["agents_in_register"] == second["agents_in_register"]
    assert count(clean_db, "exemptions") == first["exemption_rows"]
    assert count(clean_db, "import_runs") == 2


def test_reimport_keeps_decisions(client, clean_db, real_files):
    client.post("/api/imports", files=as_upload(real_files))
    with clean_db.begin() as c:
        c.execute(text("INSERT INTO decisions (agent_id, decision, reviewer) VALUES ('AGT-0001','Retire','r')"))
    client.post("/api/imports", files=as_upload(real_files))
    assert count(clean_db, "decisions") == 1


def test_failure_rolls_back_and_keeps_old_data(client, clean_db, real_files, monkeypatch):
    client.post("/api/imports", files=as_upload(real_files))
    before = count(clean_db, "agents")

    def boom(*args, **kwargs):
        raise RuntimeError("injected failure")

    monkeypatch.setattr(loader, "_insert_issues", boom)  # runs after the old data is deleted
    with pytest.raises(RuntimeError):  # TestClient re-raises server errors
        client.post("/api/imports", files=as_upload(real_files))
    assert count(clean_db, "agents") == before
    assert count(clean_db, "agent_issues") > 0
    assert count(clean_db, "import_runs") == 1


@pytest.mark.parametrize("missing", ["agents", "employees", "connectors", "exemptions"])
def test_missing_file_is_400(client, real_files, missing):
    files = {k: v for k, v in real_files.items() if k != missing}
    r = client.post("/api/imports", files=as_upload(files))
    assert r.status_code == 400 and missing in r.json()["detail"]


def test_missing_column_is_400_and_leaves_data(client, clean_db, real_files):
    client.post("/api/imports", files=as_upload(real_files))
    bad = dict(real_files, connectors=b"connector_name,risk_tier\nTeams,Low\n")
    r = client.post("/api/imports", files=as_upload(bad))
    assert r.status_code == 400 and "category" in r.json()["detail"]
    assert count(clean_db, "agents") > 0 and count(clean_db, "import_runs") == 1


def test_non_utf8_file_is_400(client, real_files):
    bad = dict(real_files, agents=b"\xff\xfe\x00bad")
    assert client.post("/api/imports", files=as_upload(bad)).status_code == 400


def test_bad_row_values_never_crash(client, clean_db, real_files):
    header = real_files["agents"].split(b"\n", 1)[0]
    junk = header + b"\n,,,,,,,,,,,,,,\n  ,x,y\nAGT-1,n,d,o,Test,zz,zz,zz,zz,zz,zz,zz,zz,zz,zz\n"
    files = dict(real_files, agents=junk)
    r = client.post("/api/imports", files=as_upload(files))
    assert r.status_code == 200, r.text
    assert r.json()["agents_in_register"] >= 1


def test_empty_agents_file_imports_empty_register(client, clean_db, real_files):
    header = real_files["agents"].split(b"\n", 1)[0] + b"\n"
    r = client.post("/api/imports", files=as_upload(dict(real_files, agents=header)))
    assert r.status_code == 200 and r.json()["agents_in_register"] == 0
    assert count(clean_db, "agents") == 0


def test_utf8_bom_is_accepted(client, real_files):
    files = dict(real_files, connectors=b"\xef\xbb\xbf" + real_files["connectors"])
    assert client.post("/api/imports", files=as_upload(files)).status_code == 200
