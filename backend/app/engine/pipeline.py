"""Runs the rules in order: parse, clean, ownership, ladder, exemptions, score, notices, queue,
summary. Pure: no DB, web or clock access. Settings are passed in."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .cleaning import clean_agents, normalise_email, parse_valid_date
from .exemptions import process_exemptions
from .ladder import apply_ladder
from .models import Agent
from .notices import apply_notices
from .ownership import apply_ownership, build_employee_index
from .parsing import REQUIRED_COLUMNS, ImportDataError, parse_csv
from .queue import apply_queue
from .scoring import apply_scoring
from .summary import build_summary, count_issues

EMPLOYMENT_STATUSES = {"active": "Active", "on leave": "On Leave", "terminated": "Terminated"}
RISK_TIERS = {"low": "Low", "medium": "Medium", "high": "High"}


@dataclass
class PipelineResult:
    agents: list[Agent]
    employees: list[dict]
    connectors: list[dict]
    exemptions: list[dict]
    summary: dict
    stats: dict = field(default_factory=dict)


def clean_employees(rows: list[dict]) -> list[dict]:
    """Normalise directory rows for storage. Later rows replace earlier rows with the same email."""
    by_email = {}
    for row in rows:
        email = normalise_email(row.get("employee_email"))
        if not email:
            continue
        status = EMPLOYMENT_STATUSES.get((row.get("employment_status") or "").strip().lower())
        if status is None:
            raise ImportDataError(
                f"employees.csv: unrecognised employment_status for {email}: "
                f"{(row.get('employment_status') or '').strip()!r}"
            )
        term = (row.get("termination_date") or "").strip()
        by_email[email] = {
            "employee_email": email,
            "full_name": (row.get("full_name") or "").strip(),
            "department": (row.get("department") or "").strip(),
            "manager_email": normalise_email(row.get("manager_email")) or None,
            "employment_status": status,
            "termination_date": parse_valid_date(term) if term else None,
        }
    return list(by_email.values())


def clean_connectors(rows: list[dict]) -> list[dict]:
    """Catalog rows keyed by lower-cased name. Later rows replace earlier ones."""
    by_key = {}
    for row in rows:
        name = (row.get("connector_name") or "").strip()
        if not name:
            continue
        tier = RISK_TIERS.get((row.get("risk_tier") or "").strip().lower())
        if tier is None:
            raise ImportDataError(
                f"connectors.csv: unrecognised risk_tier for {name}: {(row.get('risk_tier') or '').strip()!r}"
            )
        by_key[name.lower()] = {
            "connector_key": name.lower(), "connector_name": name, "risk_tier": tier,
            "category": (row.get("category") or "").strip(),
        }
    return list(by_key.values())


def run_pipeline(files: dict[str, bytes], *, as_of: date, credit_price_usd: Decimal,
                 governance_mailbox: str) -> PipelineResult:
    """files maps 'agents', 'employees', 'connectors', 'exemptions' to CSV bytes."""
    missing = [k for k in REQUIRED_COLUMNS if k not in files]
    if missing:
        raise ImportDataError(f"missing file(s): {', '.join(missing)}")
    raw = {kind: parse_csv(kind, files[kind]) for kind in REQUIRED_COLUMNS}

    employees = clean_employees(raw["employees"])
    connectors = clean_connectors(raw["connectors"])
    employee_index = build_employee_index(employees)

    agents, duplicates = clean_agents(raw["agents"], connectors, as_of)  # BR-01 to BR-09
    for agent in agents:
        apply_ownership(agent, employee_index)  # BR-10
        apply_ladder(agent, as_of)  # BR-11 to BR-13
    exemption_counts, exemption_rows = process_exemptions(agents, raw["exemptions"], as_of)  # BR-14
    for agent in agents:
        apply_scoring(agent)  # BR-15 to BR-17
        apply_notices(agent, employee_index, governance_mailbox)  # BR-18
    apply_queue(agents)  # BR-19, BR-20

    issue_counts = count_issues(a.issues for a in agents)
    stats = {
        "rows_in_file": len(raw["agents"]),
        "duplicate_rows_removed": duplicates,
        "agents_in_register": len(agents),
        "exemption_unknown_agent": exemption_counts["EXEMPTION_UNKNOWN_AGENT"],
        "exemption_expired": exemption_counts["EXEMPTION_EXPIRED"],
        "valid_exemptions": exemption_counts["valid_exemptions"],
        "issue_counts": issue_counts,
    }
    summary = build_summary(
        agents, as_of_date=as_of, rows_in_file=stats["rows_in_file"],
        duplicate_rows_removed=duplicates, issue_counts=issue_counts,
        exemption_issue_counts=exemption_counts, valid_exemptions=exemption_counts["valid_exemptions"],
        credit_price_usd=credit_price_usd, governance_mailbox=governance_mailbox,
    )
    return PipelineResult(agents, employees, connectors, exemption_rows, summary, stats)

