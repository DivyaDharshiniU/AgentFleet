import csv
import io
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.engine import rules_config as cfg
from app.engine.models import Agent
from app.engine.parsing import REQUIRED_COLUMNS, ImportDataError
from app.engine.pipeline import run_pipeline
from app.engine.summary import build_summary, count_issues, round_half_up

AS_OF = date(2026, 12, 15)
MAILBOX = "ai-governance@kestrelridge.example"
DATA = Path(__file__).resolve().parents[2] / "data"


def to_csv(kind, rows):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=REQUIRED_COLUMNS[kind])
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in REQUIRED_COLUMNS[kind]})
    return out.getvalue().encode()


def agent_row(agent_id, **kw):
    base = dict(agent_id=agent_id, agent_name="n", description="d", owner_email="o@x.com",
                environment="Test", created_date="2026-12-01", last_modified_date="",
                last_used_date="", sensitivity_label="Public", external_sharing="No",
                authentication="SSO", write_actions="No", data_sources="Teams",
                allocated_credits="100", exported_at="2026-12-15T06:00:00Z")
    base.update(kw)
    return base


def run(agents, exemptions=()):
    files = {
        "agents": to_csv("agents", agents),
        "employees": to_csv("employees", [
            dict(employee_email="o@x.com", full_name="O", department="D", manager_email="m@x.com",
                 employment_status="Active"),
            dict(employee_email="m@x.com", full_name="M", department="D", employment_status="Active"),
        ]),
        "connectors": to_csv("connectors", [dict(connector_name="Teams", risk_tier="Low", category="c")]),
        "exemptions": to_csv("exemptions", list(exemptions)),
    }
    return run_pipeline(files, as_of=AS_OF, credit_price_usd=Decimal("0.01"), governance_mailbox=MAILBOX)


# BR-24 / BR-22 rounding
@pytest.mark.parametrize("value,expected", [
    ("2.005", "2.01"), ("2.004", "2.00"), ("2.015", "2.02"), ("38.965", "38.97"), ("0.5", "0.50"),
])
def test_br22_br24_round_half_up(value, expected):
    assert round_half_up(Decimal(value)) == Decimal(expected)


def test_br24_average_rounds_half_up():
    # scores 0 and 1 give 0.5; scores sum 1 over 8 agents is 0.125 -> 0.13 (banker's would give 0.12)
    agents = [Agent(agent_id=str(i), risk_score=1 if i == 0 else 0) for i in range(8)]
    for a in agents:
        a.stage, a.risk_band, a.queue_rank = "Active", "Low", None
    s = build_summary(agents, as_of_date=AS_OF, rows_in_file=8, duplicate_rows_removed=0,
                      issue_counts={}, exemption_issue_counts={}, valid_exemptions=0,
                      credit_price_usd=Decimal("0.01"), governance_mailbox=MAILBOX)
    assert s["average_risk_score"] == 0.13


def test_br23_issue_counts_sorted():
    counts = count_issues([["B", "A", "B"], ["C"]])
    assert list(counts.items()) == [("A", 1), ("B", 2), ("C", 1)]


# Section 8 shape
EXPECTED_KEYS = [
    "as_of_date", "rows_in_file", "duplicate_rows_removed", "agents_in_register", "stage_counts",
    "risk_band_counts", "average_risk_score", "orphaned_agents", "review_queue_size",
    "review_queue_top_10", "notifications_by_stage", "notifications_to_governance_mailbox",
    "total_allocated_credits", "reclaimable_credits", "reclaimable_usd", "issue_counts",
    "exemption_issue_counts", "valid_exemptions",
]


def test_summary_empty_register_has_all_keys_zero_filled():
    s = run([]).summary
    assert list(s) == EXPECTED_KEYS
    assert s["stage_counts"] == {k: 0 for k in cfg.STAGES}
    assert s["risk_band_counts"] == {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    assert s["notifications_by_stage"] == {"Notify": 0, "Warn": 0, "Disable": 0, "Retire": 0}
    assert s["average_risk_score"] == 0.0 and s["review_queue_top_10"] == []
    assert s["exemption_issue_counts"] == {"EXEMPTION_UNKNOWN_AGENT": 0, "EXEMPTION_EXPIRED": 0}


def test_summary_reclaimable_covers_disable_and_retire_only():
    rows = [
        agent_row("A1", last_used_date="2026-12-10", allocated_credits="1"),   # Active
        agent_row("A2", last_used_date="2026-11-10", allocated_credits="10"),  # Notify (35? 35 => Warn)
        agent_row("A3", last_used_date="2026-10-20", allocated_credits="100"),  # 56 days Disable
        agent_row("A4", last_used_date="2026-06-01", allocated_credits="1000"),  # Retire
        agent_row("A5", last_used_date="2026-06-01", allocated_credits="10000"),  # Retire, exempt
    ]
    ex = [dict(exemption_id="E1", agent_id="a5", expires_on="2027-01-01")]
    s = run(rows, ex).summary
    assert s["stage_counts"]["Exempt"] == 1
    assert s["total_allocated_credits"] == 11111
    assert s["reclaimable_credits"] == 1100
    assert s["reclaimable_usd"] == 11.0
    assert sum(s["stage_counts"].values()) == s["agents_in_register"] == 5
    assert sum(s["risk_band_counts"].values()) == 5


def test_summary_notifications_counted_by_stage_and_mailbox():
    rows = [agent_row("A1", last_used_date="2026-11-10"),   # 35 days: Warn
            agent_row("A2", last_used_date="2026-06-01", owner_email="")]  # Retire, orphan
    s = run(rows).summary
    assert s["notifications_by_stage"] == {"Notify": 0, "Warn": 1, "Disable": 0, "Retire": 1}
    assert s["notifications_to_governance_mailbox"] == 1


def test_summary_duplicates_and_exemption_counts():
    rows = [agent_row("A1"), agent_row("a1", exported_at="2026-12-14T00:00:00Z"), agent_row("A2")]
    ex = [dict(exemption_id="E1", agent_id="ZZZ", expires_on="2027-01-01"),
          dict(exemption_id="E2", agent_id="A1", expires_on="2020-01-01")]
    r = run(rows, ex)
    s = r.summary
    assert (s["rows_in_file"], s["duplicate_rows_removed"], s["agents_in_register"]) == (3, 1, 2)
    assert s["exemption_issue_counts"] == {"EXEMPTION_UNKNOWN_AGENT": 1, "EXEMPTION_EXPIRED": 1}
    assert [e["status"] for e in r.exemptions] == ["UnknownAgent", "Expired"]


# Stage 0 validation
def test_missing_file_raises():
    with pytest.raises(ImportDataError, match="missing file"):
        run_pipeline({"agents": b""}, as_of=AS_OF, credit_price_usd=Decimal("0.01"), governance_mailbox=MAILBOX)


def test_missing_column_raises():
    files = {k: to_csv(k, []) for k in REQUIRED_COLUMNS}
    files["connectors"] = b"connector_name,risk_tier\nTeams,Low\n"
    with pytest.raises(ImportDataError, match="category"):
        run_pipeline(files, as_of=AS_OF, credit_price_usd=Decimal("0.01"), governance_mailbox=MAILBOX)


# Invariants on the real data pack (no hard-coded figures)
@pytest.mark.skipif(not (DATA / "agents.csv").exists(), reason="data pack not present")
def test_invariants_on_real_data():
    files = {k: (DATA / f"{k}.csv").read_bytes() for k in REQUIRED_COLUMNS}
    r = run_pipeline(files, as_of=AS_OF, credit_price_usd=Decimal("0.01"), governance_mailbox=MAILBOX)
    s = r.summary
    n = s["agents_in_register"]
    assert sum(s["stage_counts"].values()) == n
    assert sum(s["risk_band_counts"].values()) == n
    assert s["rows_in_file"] - s["duplicate_rows_removed"] == n
    assert len({a.agent_id for a in r.agents}) == n
    assert all(0 <= a.risk_score <= 100 for a in r.agents)
    ranks = sorted(a.queue_rank for a in r.agents if a.in_review_queue)
    assert ranks == list(range(1, len(ranks) + 1)) and len(ranks) == s["review_queue_size"]
    assert list(s["issue_counts"]) == sorted(s["issue_counts"])
