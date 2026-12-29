"""Tests for the performance harness helpers (scripts/perf). They need no database."""
import pytest

from app.engine.parsing import REQUIRED_COLUMNS
from app.engine.pipeline import run_pipeline
from app.settings import get_settings
from scripts.perf import common, scale
from tests.conftest import DATA_DIR

FILES = {k: (DATA_DIR / f"{k}.csv").read_bytes() for k in REQUIRED_COLUMNS}


# --- safety guard
@pytest.mark.parametrize("name", ["fleetwatch", "fleetwatch_test", "postgres", "perf_old"])
def test_guard_rejects_non_perf_databases(name):
    with pytest.raises(common.PerfSafetyError):
        common.assert_perf_database(f"postgresql+psycopg://u@localhost/{name}")


def test_guard_accepts_perf_database():
    url = "postgresql+psycopg://u@localhost/fleetwatch_perf"
    assert common.assert_perf_database(url) == url


def test_default_url_is_a_perf_database():
    common.assert_perf_database(common.DEFAULT_PERF_URL)


# --- statistics
def test_percentile_known_values():
    values = [10, 20, 30, 40, 50]
    assert common.percentile(values, 0) == 10
    assert common.percentile(values, 50) == 30
    assert common.percentile(values, 100) == 50
    assert common.percentile(values, 25) == 20
    assert common.percentile([7], 95) == 7


def test_percentile_interpolates_and_ignores_order():
    assert common.percentile([4, 1, 3, 2], 50) == 2.5


def test_summarize_fields():
    s = common.summarize([1.0, 2.0, 3.0, 4.0, 100.0])
    assert s["n"] == 5 and s["p50_ms"] == 3.0 and s["max_ms"] == 100.0
    assert s["p95_ms"] > s["p50_ms"]


# --- ID remapping
@pytest.mark.parametrize("value,copy,expected", [
    ("AGT-0042", 0, "AGT-0042"),
    ("AGT-0042", 1, "AGT-1042"),
    ("AGT-0042", 9, "AGT-9042"),
    (" agt-0042 ", 2, " agt-2042 "),  # spaces and case are kept
    ("AGT-0999", 1, "AGT-1999"),
])
def test_remap_agent_id(value, copy, expected):
    assert scale.remap_agent_id(value, copy) == expected


def test_remap_refuses_numbers_that_could_collide():
    with pytest.raises(ValueError):
        scale.remap_agent_id("AGT-1500", 1)


def test_remap_without_digits_stays_distinct():
    assert scale.remap_agent_id("odd", 3) == "odd-3"


# --- the scaled data must behave exactly like N copies of the real data
def _summary(files):
    s = get_settings()
    return run_pipeline(files, as_of=s.as_of_date, credit_price_usd=s.credit_price_usd,
                        governance_mailbox=s.governance_mailbox).summary


def _times(value, n):
    if isinstance(value, dict):
        return {k: _times(v, n) for k, v in value.items()}
    return value * n


def test_one_copy_is_the_real_data():
    assert _summary(scale.scale_files(FILES, 1)) == _summary(FILES)


def test_ten_copies_give_exactly_ten_times_the_counts():
    real, scaled = _summary(FILES), _summary(scale.scale_files(FILES, 10))
    multiplied = ["rows_in_file", "duplicate_rows_removed", "agents_in_register", "orphaned_agents",
                  "review_queue_size", "total_allocated_credits", "reclaimable_credits",
                  "notifications_to_governance_mailbox", "valid_exemptions"]
    for key in multiplied:
        assert scaled[key] == real[key] * 10, key
    for key in ["stage_counts", "risk_band_counts", "notifications_by_stage", "issue_counts",
                "exemption_issue_counts"]:
        assert scaled[key] == _times(real[key], 10), key
    assert scaled["average_risk_score"] == real["average_risk_score"]
    assert scaled["reclaimable_usd"] == pytest.approx(real["reclaimable_usd"] * 10)


def test_scaled_agent_ids_are_unique_across_copies():
    from app.engine.cleaning import normalise_agent_id
    result = run_pipeline(scale.scale_files(FILES, 10), as_of=get_settings().as_of_date,
                          credit_price_usd=get_settings().credit_price_usd,
                          governance_mailbox=get_settings().governance_mailbox)
    ids = [normalise_agent_id(a.agent_id) for a in result.agents]
    assert len(ids) == len(set(ids))
