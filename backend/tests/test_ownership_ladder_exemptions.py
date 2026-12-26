from datetime import date

import pytest

from app.engine import exemptions as ex
from app.engine import ladder as ld
from app.engine import ownership as ow
from app.engine.models import Agent

AS_OF = date(2026, 12, 15)

EMPLOYEES = ow.build_employee_index([
    {"employee_email": "active@x.com", "manager_email": "", "employment_status": "Active"},
    {"employee_email": "leave@x.com", "manager_email": "", "employment_status": "On Leave"},
    {"employee_email": "gone@x.com", "manager_email": "", "employment_status": "Terminated"},
    {"employee_email": "weird@x.com", "manager_email": "", "employment_status": "Contractor"},
])


# BR-10
@pytest.mark.parametrize("email,status,issues,orphaned", [
    ("active@x.com", "Active", [], False),
    ("leave@x.com", "Active", [], False),
    ("gone@x.com", "Terminated", ["OWNER_TERMINATED"], True),
    ("", "Unknown", ["OWNER_MISSING"], True),
    (None, "Unknown", ["OWNER_MISSING"], True),
    ("nobody@x.com", "Unknown", ["OWNER_NOT_FOUND"], True),
    ("weird@x.com", "Unknown", ["OWNER_NOT_FOUND"], True),
])
def test_br10_owner_status_branches(email, status, issues, orphaned):
    a = Agent(agent_id="A", owner_email=email)
    ow.apply_ownership(a, EMPLOYEES)
    assert (a.owner_status, a.issues, a.is_orphaned) == (status, issues, orphaned)


def test_br10_email_case_and_spaces_do_not_matter():
    a = Agent(agent_id="A", owner_email="  ACTIVE@X.com ")
    ow.apply_ownership(a, EMPLOYEES)
    assert a.owner_status == "Active"


# BR-11
def test_br11_later_of_used_and_modified_spec_example():
    assert ld.last_activity_date(date(2026, 11, 10), date(2026, 11, 20), None) == date(2026, 11, 20)


def test_br11_created_fallback_only_when_both_blank():
    assert ld.last_activity_date(None, None, date(2026, 1, 1)) == date(2026, 1, 1)
    assert ld.last_activity_date(None, date(2026, 5, 5), date(2026, 6, 6)) == date(2026, 5, 5)


def test_br11_no_usable_dates_is_data_issue():
    a = Agent(agent_id="A")
    ld.apply_ladder(a, AS_OF)
    assert a.stage == "Data issue" and a.days_inactive is None and a.issues == ["NO_USABLE_DATES"]


# BR-12
def test_br12_same_day_is_zero():
    assert ld.days_inactive(AS_OF, AS_OF) == 0


def test_br12_spec_example_is_25_days_and_active():
    a = Agent(agent_id="A", last_used_date=date(2026, 11, 10), last_modified_date=date(2026, 11, 20))
    ld.apply_ladder(a, AS_OF)
    assert a.days_inactive == 25 and a.stage == "Active"


# BR-13
@pytest.mark.parametrize("days,stage", [
    (0, "Active"), (29, "Active"), (30, "Notify"), (33, "Notify"), (34, "Warn"),
    (36, "Warn"), (37, "Disable"), (89, "Disable"), (90, "Retire"), (400, "Retire"),
])
def test_br13_stage_boundaries(days, stage):
    assert ld.stage_for_days(days) == stage


def test_br13_created_fallback_sets_stage():
    a = Agent(agent_id="A", created_date=date(2026, 9, 1))
    ld.apply_ladder(a, AS_OF)
    assert a.days_inactive == 105 and a.stage == "Retire"


# BR-14
def staged(agent_id, stage):
    return Agent(agent_id=agent_id, stage=stage)


def exm(agent_id, expires):
    return {"agent_id": agent_id, "expires_on": expires}


def test_br14_expiry_on_as_of_is_valid():
    a = staged("A", "Disable")
    counts = ex.apply_exemptions([a], [exm("a", "2026-12-15")], AS_OF)
    assert a.stage == "Exempt" and counts["valid_exemptions"] == 1


def test_br14_expiry_one_day_before_is_expired():
    a = staged("A", "Disable")
    counts = ex.apply_exemptions([a], [exm("A", "2026-12-14")], AS_OF)
    assert a.stage == "Disable" and counts["EXEMPTION_EXPIRED"] == 1 and counts["valid_exemptions"] == 0


@pytest.mark.parametrize("expires", ["", "   ", "garbage", "31/02/2026"])
def test_br14_blank_or_invalid_expiry_is_expired(expires):
    a = staged("A", "Warn")
    counts = ex.apply_exemptions([a], [exm("A", expires)], AS_OF)
    assert a.stage == "Warn" and counts["EXEMPTION_EXPIRED"] == 1


def test_br14_unknown_agent_counted_and_ignored():
    a = staged("A", "Warn")
    counts = ex.apply_exemptions([a], [exm("AGT-9", "2027-01-01")], AS_OF)
    assert counts["EXEMPTION_UNKNOWN_AGENT"] == 1 and a.stage == "Warn"


def test_br14_latest_valid_expiry_wins_and_expired_row_counted():
    a = staged("A", "Retire")
    counts = ex.apply_exemptions(
        [a], [exm("A", "2027-03-01"), exm("A", "2027-05-01"), exm("A", "2026-01-01")], AS_OF)
    assert a.exemption_expires_on == date(2027, 5, 1)
    assert counts == {"EXEMPTION_UNKNOWN_AGENT": 0, "EXEMPTION_EXPIRED": 1, "valid_exemptions": 1}


@pytest.mark.parametrize("stage", ["Active", "Data issue"])
def test_br14_active_and_data_issue_unchanged_but_exemption_counted(stage):
    a = staged("A", stage)
    counts = ex.apply_exemptions([a], [exm("A", "2027-01-01")], AS_OF)
    assert a.stage == stage and counts["valid_exemptions"] == 1


@pytest.mark.parametrize("stage", ["Notify", "Warn", "Disable", "Retire"])
def test_br14_ladder_stages_become_exempt(stage):
    a = staged("A", stage)
    ex.apply_exemptions([a], [exm("A", "2027-01-01")], AS_OF)
    assert a.stage == "Exempt"
