import pytest

from app.engine import notices as nt
from app.engine import queue as q
from app.engine import scoring as sc
from app.engine.models import Agent
from app.engine.ownership import build_employee_index

MAILBOX = "ai-governance@kestrelridge.example"


def make(**kw):
    """A zero-risk agent unless overridden."""
    base = dict(agent_id="A", description="has one", sensitivity_label="Public",
                external_sharing=False, authentication="SSO", write_actions=False,
                highest_connector_tier="None", is_orphaned=False)
    base.update(kw)
    return Agent(**base)


# BR-15 / BR-16 / BR-17
def test_br16_spec_example_scores_55_high():
    a = make(sensitivity_label="Confidential", external_sharing=True, highest_connector_tier="High")
    sc.apply_scoring(a)
    assert a.risk_score == 55 and a.risk_band == "High"


def test_br15_baseline_is_zero():
    a = make()
    sc.apply_scoring(a)
    assert a.risk_score == 0 and a.risk_band == "Low"


@pytest.mark.parametrize("field,value,points", [
    ("sensitivity_label", "Internal", 10), ("sensitivity_label", "Confidential", 25),
    ("sensitivity_label", "Highly Confidential", 40), ("external_sharing", True, 20),
    ("authentication", "Service Account", 5), ("authentication", "None", 15),
    ("write_actions", True, 10), ("highest_connector_tier", "Low", 0),
    ("highest_connector_tier", "Medium", 5), ("highest_connector_tier", "High", 10),
    ("is_orphaned", True, 15), ("description", None, 5), ("description", "", 5),
])
def test_br15_each_factor_alone(field, value, points):
    a = make(**{field: value})
    sc.apply_scoring(a)
    assert a.risk_score == points


def test_br16_cap_at_100():
    a = make(sensitivity_label="Highly Confidential", external_sharing=True, authentication="None",
             write_actions=True, highest_connector_tier="High", is_orphaned=True, description=None)
    sc.apply_scoring(a)
    assert sum(a.score_breakdown.values()) == 115
    assert a.risk_score == 100 and a.risk_band == "Critical"


@pytest.mark.parametrize("score,band", [
    (0, "Low"), (24, "Low"), (25, "Medium"), (49, "Medium"),
    (50, "High"), (74, "High"), (75, "Critical"), (100, "Critical"),
])
def test_br16_band_edges(score, band):
    assert sc.band_for_score(score) == band


def test_br17_breakdown_sums_to_score_when_uncapped():
    a = make(sensitivity_label="Internal", write_actions=True, is_orphaned=True)
    sc.apply_scoring(a)
    assert sum(a.score_breakdown.values()) == a.risk_score == 35
    assert set(a.score_breakdown) == {"sensitivity", "external_sharing", "authentication",
                                      "write_actions", "connector_tier", "orphaned",
                                      "blank_description"}


# BR-18
EMP = build_employee_index([
    {"employee_email": "owner@x.com", "manager_email": "mgr@x.com", "employment_status": "Active"},
    {"employee_email": "mgr@x.com", "manager_email": "", "employment_status": "Active"},
    {"employee_email": "gone@x.com", "manager_email": "Mgr2@x.com", "employment_status": "Terminated"},
    {"employee_email": "mgr2@x.com", "manager_email": "boss@x.com", "employment_status": "On Leave"},
    {"employee_email": "boss@x.com", "manager_email": "", "employment_status": "Active"},
    {"employee_email": "gone2@x.com", "manager_email": "exmgr@x.com", "employment_status": "Terminated"},
    {"employee_email": "exmgr@x.com", "manager_email": "", "employment_status": "Terminated"},
    {"employee_email": "orphmgr@x.com", "manager_email": "exmgr@x.com", "employment_status": "Active"},
])


def recips(stage, owner="owner@x.com", status="Active"):
    return nt.recipients_for(Agent(agent_id="A", stage=stage, owner_email=owner, owner_status=status),
                             EMP, MAILBOX)


def test_br18_notify_goes_to_owner_only():
    assert recips("Notify") == "owner@x.com"


def test_br18_warn_goes_to_owner_and_manager():
    assert recips("Warn") == "mgr@x.com;owner@x.com"


@pytest.mark.parametrize("stage", ["Disable", "Retire"])
def test_br18_disable_and_retire_include_mailbox(stage):
    assert recips(stage) == f"{MAILBOX};mgr@x.com;owner@x.com"


@pytest.mark.parametrize("stage", ["Active", "Exempt", "Data issue"])
def test_br18_no_notice_for_other_stages(stage):
    assert recips(stage) == ""


def test_br18_terminated_owner_goes_to_reachable_manager_on_leave():
    # contact is the (On Leave) manager mgr2; their manager boss is the manager contact
    assert recips("Warn", "gone@x.com", "Terminated") == "boss@x.com;mgr2@x.com"


def test_br18_terminated_owner_with_terminated_manager_falls_back_to_mailbox():
    assert recips("Notify", "gone2@x.com", "Terminated") == MAILBOX


def test_br18_unknown_owner_notify_falls_back_to_mailbox():
    assert recips("Notify", None, "Unknown") == MAILBOX


def test_br18_unknown_owner_warn_falls_back_to_mailbox():
    assert recips("Warn", "nobody@x.com", "Unknown") == MAILBOX


def test_br18_unknown_owner_disable_is_just_mailbox_without_repeats():
    assert recips("Disable", None, "Unknown") == MAILBOX


def test_br18_unreachable_manager_dropped():
    assert recips("Warn", "orphmgr@x.com") == "orphmgr@x.com"


def test_br18_output_lower_case_with_mixed_case_mailbox():
    a = Agent(agent_id="A", stage="Disable", owner_status="Unknown")
    assert nt.recipients_for(a, EMP, "Gov@X.com") == "gov@x.com"


# BR-19 / BR-20
def scored(agent_id, band="Low", score=0, days=None, stage="Active", orphaned=False):
    return Agent(agent_id=agent_id, risk_band=band, risk_score=score, days_inactive=days,
                 stage=stage, is_orphaned=orphaned)


@pytest.mark.parametrize("kw,reason", [
    (dict(band="High"), ["HIGH_RISK"]),
    (dict(band="Critical"), ["HIGH_RISK"]),
    (dict(orphaned=True), ["ORPHANED"]),
    (dict(stage="Disable"), ["STAGE_DISABLE"]),
    (dict(stage="Retire"), ["STAGE_RETIRE"]),
    (dict(stage="Data issue"), ["STAGE_DATA_ISSUE"]),
])
def test_br19_each_reason_alone(kw, reason):
    a = scored("A", **kw)
    q.apply_queue([a])
    assert a.in_review_queue and a.queue_reasons == reason


@pytest.mark.parametrize("kw", [dict(band="Medium"), dict(stage="Notify"), dict(stage="Warn"), dict(stage="Active")])
def test_br19_not_in_queue(kw):
    a = scored("A", **kw)
    q.apply_queue([a])
    assert not a.in_review_queue and a.queue_rank is None and a.queue_reasons == []


def test_br19_exempt_but_high_stays_in():
    a = scored("A", band="High", stage="Exempt")
    q.apply_queue([a])
    assert a.in_review_queue and a.queue_reasons == ["HIGH_RISK"]


def test_br19_exempt_low_not_orphaned_stays_out():
    a = scored("A", stage="Exempt")
    q.apply_queue([a])
    assert not a.in_review_queue


def test_br19_multiple_reasons_recorded():
    a = scored("A", band="Critical", stage="Retire", orphaned=True)
    q.apply_queue([a])
    assert a.queue_reasons == ["HIGH_RISK", "ORPHANED", "STAGE_RETIRE"]


def test_br20_order_band_score_days_then_id():
    agents = [
        scored("E", "High", 60, 10), scored("D", "Critical", 80, 5), scored("C", "Critical", 90, 5),
        scored("B", "High", 60, 50), scored("A", "High", 60, None), scored("Z", "High", 60, 10),
        scored("F", "Low", 5, 1, orphaned=True),
    ]
    q.apply_queue(agents)
    ranked = sorted((a for a in agents if a.in_review_queue), key=lambda a: a.queue_rank)
    assert [a.agent_id for a in ranked] == ["C", "D", "B", "E", "Z", "A", "F"]


def test_br20_ranks_are_1_to_n_without_gaps():
    agents = [scored(f"A{i}", "High", i, i) for i in range(5)] + [scored("X")]
    q.apply_queue(agents)
    ranks = sorted(a.queue_rank for a in agents if a.in_review_queue)
    assert ranks == [1, 2, 3, 4, 5]
