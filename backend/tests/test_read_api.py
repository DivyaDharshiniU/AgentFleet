import csv
import io

import pytest
from sqlalchemy import text

from app.engine.pipeline import run_pipeline
from app.settings import get_settings
from tests.conftest import as_upload


@pytest.fixture()
def loaded(client, real_files):
    r = client.post("/api/imports", files=as_upload(real_files))
    assert r.status_code == 200
    return client


def engine_summary(real_files):
    s = get_settings()
    return run_pipeline(real_files, as_of=s.as_of_date, credit_price_usd=s.credit_price_usd,
                        governance_mailbox=s.governance_mailbox).summary


def decide(client, agent_id, decision="Retire", reviewer="Rev", note=None):
    return client.post(f"/api/agents/{agent_id}/decision",
                       json={"decision": decision, "reviewer": reviewer, "note": note})


# --- empty state
def test_empty_database_endpoints(client):
    assert client.get("/api/summary").status_code == 404
    assert client.get("/api/agents").json()["total"] == 0
    assert client.get("/api/review-queue").json() == {"total": 0, "items": []}
    assert client.get("/api/exports/register.csv").text.count("\n") == 1  # header only


# --- summary
def test_summary_equals_engine_summary(loaded, real_files):
    api = loaded.get("/api/summary").json()
    engine = engine_summary(real_files)
    assert api == engine
    assert list(api) == list(engine)  # same keys in the same order
    assert list(api["issue_counts"]) == sorted(api["issue_counts"])


def test_decision_removes_from_queue_but_summary_unchanged(loaded, real_files):
    before = loaded.get("/api/summary").json()
    queue = loaded.get("/api/review-queue").json()
    first = queue["items"][0]["agent_id"]
    assert decide(loaded, first, "Disable").status_code == 201
    after_queue = loaded.get("/api/review-queue").json()
    assert after_queue["total"] == queue["total"] - 1
    assert first not in [i["agent_id"] for i in after_queue["items"]]
    assert loaded.get("/api/summary").json() == before
    assert before["review_queue_size"] == queue["total"]  # counts decided agents too


# --- agents list
def test_agents_paging_and_total(loaded):
    page1 = loaded.get("/api/agents?page_size=50&page=1").json()
    page6 = loaded.get("/api/agents?page_size=50&page=6").json()
    n = loaded.get("/api/summary").json()["agents_in_register"]
    assert page1["total"] == n and len(page1["items"]) == min(50, n)
    assert len(page6["items"]) == max(0, min(50, n - 250))
    ids = [i["agent_id"] for p in range(1, 8)
           for i in loaded.get(f"/api/agents?page_size=50&page={p}").json()["items"]]
    assert len(ids) == len(set(ids)) == n  # no row repeated or skipped across pages


def test_agents_filters(loaded):
    body = loaded.get("/api/agents?stage=Retire&page_size=200").json()
    assert body["total"] > 0 and {i["stage"] for i in body["items"]} == {"Retire"}
    body = loaded.get("/api/agents?band=Critical&owner_status=Terminated&page_size=200").json()
    assert all(i["risk_band"] == "Critical" and i["owner_status"] == "Terminated" for i in body["items"])
    env = loaded.get("/api/agents?environment=Production&page_size=200").json()
    assert env["total"] > 0 and {i["environment"] for i in env["items"]} == {"Production"}


def test_agents_filter_totals_match_summary(loaded):
    s = loaded.get("/api/summary").json()
    for stage, n in s["stage_counts"].items():
        assert loaded.get("/api/agents", params={"stage": stage, "page_size": 1}).json()["total"] == n


def test_agents_search_and_wildcards_are_literal(loaded):
    assert loaded.get("/api/agents?q=AGT-0071").json()["total"] == 1
    assert loaded.get("/api/agents?q=agt-0071").json()["total"] == 1
    assert loaded.get("/api/agents?q=%25").json()["total"] == 0  # '%' is not a wildcard
    assert loaded.get("/api/agents?q=zzzznomatch").json()["total"] == 0


def test_agents_sorting(loaded):
    asc = loaded.get("/api/agents?sort=risk_score&order=asc&page_size=200").json()["items"]
    desc = loaded.get("/api/agents?sort=risk_score&order=desc&page_size=200").json()["items"]
    scores = [i["risk_score"] for i in asc]
    assert scores == sorted(scores)
    desc_scores = [i["risk_score"] for i in desc]
    assert desc_scores == sorted(desc_scores, reverse=True)
    assert desc_scores[0] == 100 >= max(scores)  # the highest score overall comes first
    by_issues = loaded.get("/api/agents?sort=issue_count&order=desc&page_size=5").json()["items"]
    counts = [i["issue_count"] for i in by_issues]
    assert counts == sorted(counts, reverse=True)


def test_agents_bad_params(loaded):
    assert loaded.get("/api/agents?sort=password").status_code == 400
    assert loaded.get("/api/agents?page=0").status_code == 422
    assert loaded.get("/api/agents?page_size=1000").status_code == 422
    assert loaded.get("/api/agents?order=sideways").status_code == 422


# --- agent detail
def test_agent_detail_fields(loaded):
    d = loaded.get("/api/agents/agt-0071").json()
    assert d["agent_id"] == "AGT-0071"
    assert sum(d["score_breakdown"].values()) >= d["risk_score"]
    assert isinstance(d["issues"], list) and isinstance(d["notice_recipients"], list)
    assert d["decisions"] == [] and d["current_decision"] is None
    assert d["exemptions"] and d["exemptions"][0]["status"] in ("Valid", "Expired")
    assert d["owner"] is None or "department" in d["owner"]


def test_agent_detail_issue_count_matches_list(loaded):
    items = loaded.get("/api/agents?page_size=200&sort=issue_count&order=desc").json()["items"]
    top = items[0]
    detail = loaded.get(f"/api/agents/{top['agent_id']}").json()
    assert len(detail["issues"]) == top["issue_count"] > 0


def test_agent_detail_404(loaded):
    assert loaded.get("/api/agents/AGT-9999").status_code == 404


# --- decisions
def test_second_decision_adds_row_keeps_first_and_latest_is_current(loaded):
    assert decide(loaded, "AGT-0071", "Keep", "Alice", "needed for audit season").status_code == 201
    r = decide(loaded, "agt-0071", "Retire", "Bob")
    body = r.json()
    assert [d["decision"] for d in body["decisions"]] == ["Retire", "Keep"]  # newest first
    assert body["current_decision"]["reviewer"] == "Bob"
    detail = loaded.get("/api/agents/AGT-0071").json()
    assert len(detail["decisions"]) == 2 and detail["current_decision"]["decision"] == "Retire"
    row = loaded.get("/api/agents?q=AGT-0071").json()["items"][0]
    assert row["current_decision"] == "Retire"


@pytest.mark.parametrize("note", [None, "", "short", "   9 chars  ", "         x"])
def test_keep_with_short_note_rejected(loaded, clean_db, note):
    r = decide(loaded, "AGT-0071", "Keep", "Rev", note)
    assert r.status_code == 422
    with clean_db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM decisions")).scalar() == 0


def test_keep_with_ten_character_note_accepted(loaded):
    assert decide(loaded, "AGT-0071", "Keep", "Rev", "0123456789").status_code == 201


def test_reviewer_required_and_decision_validated(loaded):
    assert decide(loaded, "AGT-0071", "Retire", "   ").status_code == 422
    assert decide(loaded, "AGT-0071", "Delete", "Rev").status_code == 422
    assert decide(loaded, "AGT-9999", "Retire", "Rev").status_code == 404


def test_decisions_survive_reimport_and_hide_when_agent_absent(loaded, real_files, clean_db):
    decide(loaded, "AGT-0071", "Retire")
    loaded.post("/api/imports", files=as_upload(real_files))
    assert loaded.get("/api/agents/AGT-0071").json()["current_decision"]["decision"] == "Retire"
    assert "AGT-0071" not in [i["agent_id"] for i in loaded.get("/api/review-queue").json()["items"]]
    # re-import without that agent: decision stays in the table but is hidden
    lines = real_files["agents"].decode().splitlines()
    kept = [l for l in lines if "AGT-0071" not in l.upper()]
    loaded.post("/api/imports", files=as_upload(dict(real_files, agents="\n".join(kept).encode())))
    assert loaded.get("/api/agents/AGT-0071").status_code == 404
    with clean_db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM decisions WHERE agent_id='AGT-0071'")).scalar() == 1
    # and it reappears when the agent returns
    loaded.post("/api/imports", files=as_upload(real_files))
    assert len(loaded.get("/api/agents/AGT-0071").json()["decisions"]) == 1


# --- queue
def test_queue_is_in_rank_order_and_matches_summary_top10(loaded):
    items = loaded.get("/api/review-queue").json()["items"]
    ranks = [i["queue_rank"] for i in items]
    assert ranks == sorted(ranks) and ranks[0] == 1
    top10 = loaded.get("/api/summary").json()["review_queue_top_10"]
    assert [i["agent_id"] for i in items[:10]] == top10
    assert all(i["reasons"] for i in items)


# --- CSV export
def test_csv_export_content(loaded):
    r = loaded.get("/api/exports/register.csv")
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text)))
    s = loaded.get("/api/summary").json()
    assert len(rows) == s["agents_in_register"]
    assert [x["agent_id"] for x in rows] == sorted(x["agent_id"] for x in rows)
    assert all(x["exported_at"].endswith("Z") for x in rows)  # UTC whatever the DB time zone
    first = next(x for x in rows if x["agent_id"] == "AGT-0071")
    assert first["stage"] in s["stage_counts"] and 0 <= int(first["risk_score"]) <= 100
    points = sum(int(first[c]) for c in first if c.startswith("points_"))
    assert min(points, 100) == int(first["risk_score"])
    assert sum(1 for x in rows if x["is_orphaned"] == "true") == s["orphaned_agents"]
    assert sum(int(x["allocated_credits"]) for x in rows) == s["total_allocated_credits"]


def test_csv_export_neutralises_formula_cells(client, real_files):
    lines = real_files["agents"].decode().splitlines()
    row = lines[1].split(",")
    row[1] = "=HYPERLINK(1)"
    files = dict(real_files, agents="\n".join([lines[0], ",".join(row)]).encode())
    client.post("/api/imports", files=as_upload(files))
    rows = list(csv.DictReader(io.StringIO(client.get("/api/exports/register.csv").text)))
    assert rows[0]["agent_name"] == "'=HYPERLINK(1)"
