"""BR-10: owner status and orphaned flag."""
from . import rules_config as cfg
from .cleaning import normalise_email
from .models import Agent


def build_employee_index(employee_rows: list[dict]) -> dict[str, dict]:
    """Map normalised email -> employee row with trimmed values and normalised emails."""
    index = {}
    for row in employee_rows:
        email = normalise_email(row.get("employee_email"))
        if not email:
            continue
        index[email] = {
            "employee_email": email,
            "manager_email": normalise_email(row.get("manager_email")) or None,
            "employment_status": (row.get("employment_status") or "").strip(),
        }
    return index


def owner_status_for(owner_email, employees: dict[str, dict]) -> tuple[str, list[str]]:
    """BR-10. Returns (status, issue codes).

    A directory status that is not Active, On Leave or Terminated is treated as
    not found, since the owner cannot be classified.
    """
    email = normalise_email(owner_email)
    if not email:
        return "Unknown", ["OWNER_MISSING"]
    person = employees.get(email)
    if person is None:
        return "Unknown", ["OWNER_NOT_FOUND"]
    status = person["employment_status"].lower()
    if status in [s.lower() for s in cfg.REACHABLE_EMPLOYMENT_STATUSES]:
        return "Active", []
    if status == cfg.TERMINATED_STATUS.lower():
        return "Terminated", ["OWNER_TERMINATED"]
    return "Unknown", ["OWNER_NOT_FOUND"]


def apply_ownership(agent: Agent, employees: dict[str, dict]) -> None:
    """BR-10: set owner_status and is_orphaned, and log the issue."""
    status, issues = owner_status_for(agent.owner_email, employees)
    agent.owner_status = status
    agent.is_orphaned = status in ("Terminated", "Unknown")
    agent.issues.extend(issues)
