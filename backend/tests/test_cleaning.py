from datetime import date

import pytest

from app.engine import cleaning as c

AS_OF = date(2026, 12, 15)
CATALOG = c.build_connector_catalog(
    [
        {"connector_name": "SharePoint", "risk_tier": "Medium"},
        {"connector_name": "Teams", "risk_tier": "Low"},
        {"connector_name": "Salesforce", "risk_tier": "High"},
    ]
)


def row(agent_id="AGT-0001", exported="2026-12-15T06:00:00Z", **kw):
    base = {
        "agent_id": agent_id, "agent_name": "A", "description": "d", "owner_email": "O@X.com ",
        "environment": "Test", "created_date": "2026-01-01", "last_modified_date": "2026-01-02",
        "last_used_date": "", "sensitivity_label": "Internal", "external_sharing": "No",
        "authentication": "SSO", "write_actions": "No", "data_sources": "Teams",
        "allocated_credits": "10", "exported_at": exported,
    }
    base.update(kw)
    return base


# BR-01
def test_br01_agent_id_trimmed_and_uppercased():
    assert c.normalise_agent_id(" agt-0042 ") == "AGT-0042"


def test_br01_email_trimmed_and_lowercased():
    assert c.normalise_email("  Jo.Doe@X.COM ") == "jo.doe@x.com"


# BR-02
def test_br02_latest_exported_at_wins_even_if_earlier_in_file():
    rows = [row(exported="2026-12-15T06:00:00Z", agent_name="new"),
            row(exported="2026-12-14T23:00:00Z", agent_name="old")]
    kept, removed = c.deduplicate(rows)
    assert removed == 1 and kept[0]["agent_name"] == "new"


def test_br02_tie_keeps_later_row():
    rows = [row(agent_name="first"), row(agent_id=" agt-0001", agent_name="second")]
    kept, removed = c.deduplicate(rows)
    assert removed == 1 and kept[0]["agent_name"] == "second"


def test_br02_rows_in_minus_removed_equals_unique_ids():
    rows = [row("AGT-1"), row("agt-1"), row("AGT-2")]
    kept, removed = c.deduplicate(rows)
    assert len(rows) - removed == len(kept) == 2


def test_br02_discarded_duplicate_reports_no_issues():
    rows = [row(sensitivity_label="junk", exported="2026-12-14T00:00:00Z"), row()]
    agents, removed = c.clean_agents(rows, [], AS_OF)
    assert removed == 1
    assert "INVALID_SENSITIVITY" not in agents[0].issues


# BR-03 / BR-04
@pytest.mark.parametrize("text,expected", [
    ("2026-11-15", date(2026, 11, 15)),
    ("2026-11-15T21:30", date(2026, 11, 15)),
    ("2026-11-15T21:30:00", date(2026, 11, 15)),
    ("2026-11-15T21:30:00Z", date(2026, 11, 15)),
    ("2026-11-15T21:30:00-05:00", date(2026, 11, 16)),  # spec example
    ("2026-11-15T01:30:00+05:00", date(2026, 11, 14)),
    ("2026-12-15", date(2026, 12, 15)),  # equal to as-of is not future
])
def test_br03_valid_dates(text, expected):
    assert c.parse_date(text, "f", AS_OF) == (expected, [])


@pytest.mark.parametrize("text", [
    "11/15/2026", "15-Nov-2026", "2026/11/15", "31/02/2026", "unknown",
    "2026-02-31", "2026-13-01", "2026-11-15T25:00:00Z", "2026-11-15 10:00",
    "2026-11-15T10:00:00.5Z", "2026-11-15T10:00:00+0500",
])
def test_br03_invalid_dates(text):
    assert c.parse_date(text, "created_date", AS_OF) == (None, ["INVALID_DATE:created_date"])


@pytest.mark.parametrize("text", ["", "   ", None])
def test_br03_blank_is_not_an_issue(text):
    assert c.parse_date(text, "f", AS_OF) == (None, [])


def test_br04_future_date_blanked_and_logged():
    assert c.parse_date("2026-12-16", "last_used_date", AS_OF) == (None, ["FUTURE_DATE:last_used_date"])


def test_br04_future_after_utc_conversion():
    # 2026-12-15T22:00-05:00 is 2026-12-16T03:00Z, which is after as-of
    assert c.parse_date("2026-12-15T22:00:00-05:00", "f", AS_OF)[1] == ["FUTURE_DATE:f"]


def test_br04_invalid_checked_before_future():
    assert c.parse_date("2027/01/01", "f", AS_OF)[1] == ["INVALID_DATE:f"]


# BR-05
@pytest.mark.parametrize("text", ["Y", "yes", "TRUE", "1", " Yes "])
def test_br05_true(text):
    assert c.parse_bool(text, "external_sharing") == (True, [])


@pytest.mark.parametrize("text", ["N", "no", "FALSE", "0"])
def test_br05_false(text):
    assert c.parse_bool(text, "external_sharing") == (False, [])


@pytest.mark.parametrize("text", ["maybe", "", "unknown", None, "2"])
def test_br05_invalid_is_yes_with_issue(text):
    assert c.parse_bool(text, "write_actions") == (True, ["INVALID_BOOLEAN:write_actions"])


# BR-06
@pytest.mark.parametrize("text,expected", [
    ("Highly-Confidential", "Highly Confidential"), (" CONFIDENTIAL ", "Confidential"),
    ("public", "Public"), ("highly_confidential", "Highly Confidential"),
    ("highly   confidential", "Highly Confidential"), ("INTERNAL", "Internal"),
])
def test_br06_valid(text, expected):
    assert c.clean_sensitivity(text) == (expected, [])


@pytest.mark.parametrize("text", ["", "TBD", "Secret", "Restricted", None])
def test_br06_invalid_is_highly_confidential(text):
    assert c.clean_sensitivity(text) == ("Highly Confidential", ["INVALID_SENSITIVITY"])


# BR-07
@pytest.mark.parametrize("text,expected", [
    ("SSO", "SSO"), ("sso", "SSO"), ("SERVICE ACCOUNT", "Service Account"),
    ("service_account", "Service Account"), ("none", "None"),
])
def test_br07_valid(text, expected):
    assert c.clean_authentication(text) == (expected, [])


@pytest.mark.parametrize("text", ["", "OAuth", "Anonymous"])
def test_br07_invalid_is_none(text):
    assert c.clean_authentication(text) == ("None", ["INVALID_AUTHENTICATION"])


# BR-08
@pytest.mark.parametrize("text,expected", [("750", 750), ("0", 0), (" 3000 ", 3000), ("007", 7)])
def test_br08_valid(text, expected):
    assert c.clean_credits(text) == (expected, [])


@pytest.mark.parametrize("text", ["1,200", "-50", "+5", "750.5", "n/a", "", None, "１２"])
def test_br08_invalid_is_zero(text):
    assert c.clean_credits(text) == (0, ["INVALID_CREDITS"])


# BR-09
def test_br09_split_trim_dedupe_case_insensitive():
    names, tier, issues = c.clean_connectors("sharepoint ; TEAMS;; teams ;", CATALOG)
    assert names == ["SharePoint", "Teams"] and tier == "Medium" and issues == []


def test_br09_unknown_is_high_and_logged_once_each():
    names, tier, issues = c.clean_connectors("Teams;Foo;foo;Bar", CATALOG)
    assert tier == "High" and issues == ["UNKNOWN_CONNECTOR", "UNKNOWN_CONNECTOR"]


def test_br09_no_connectors_is_none_tier():
    assert c.clean_connectors("", CATALOG) == ([], "None", [])


def test_br09_low_only_tier_is_low():
    assert c.clean_connectors("Teams", CATALOG)[1] == "Low"


# whole row
def test_row_cleaning_collects_issues_and_normalises():
    a = c.clean_agent_row(
        row(agent_id=" agt-7 ", created_date="unknown", last_used_date="2027-01-01",
            external_sharing="maybe", allocated_credits="1,200", description="  "),
        CATALOG, AS_OF)
    assert a.agent_id == "AGT-7" and a.owner_email == "o@x.com" and a.description is None
    assert a.allocated_credits == 0 and a.external_sharing is True
    assert a.issues == ["INVALID_DATE:created_date", "FUTURE_DATE:last_used_date",
                        "INVALID_BOOLEAN:external_sharing", "INVALID_CREDITS"]
