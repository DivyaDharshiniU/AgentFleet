"""BR-18: notice recipients."""
from typing import Optional

from . import rules_config as cfg
from .models import Agent


def _is_reachable(email: Optional[str], employees: dict[str, dict]) -> bool:
    """Reachable means in the directory with status Active or On Leave."""
    person = employees.get(email) if email else None
    if person is None:
        return False
    allowed = [s.lower() for s in cfg.REACHABLE_EMPLOYMENT_STATUSES]
    return person["employment_status"].lower() in allowed


def owner_contact(agent: Agent, employees: dict[str, dict]) -> Optional[str]:
    """Owner if Active; the owner's manager if the owner is Terminated and the manager is
    reachable; nobody if the owner is Unknown."""
    if agent.owner_status == "Active":
        return agent.owner_email
    if agent.owner_status == "Terminated":
        manager = employees.get(agent.owner_email, {}).get("manager_email")
        return manager if _is_reachable(manager, employees) else None
    return None


def manager_contact(contact: Optional[str], employees: dict[str, dict]) -> Optional[str]:
    """Manager of the owner contact, if reachable. Nobody without an owner contact."""
    if contact is None:
        return None
    manager = employees.get(contact, {}).get("manager_email")
    return manager if _is_reachable(manager, employees) else None


def recipients_for(agent: Agent, employees: dict[str, dict], mailbox: str) -> str:
    """BR-18: lower case, no repeats, sorted, ';' joined. Empty string if no notice."""
    stage = agent.stage
    if stage not in cfg.STAGES_WITH_NOTICES:
        return ""
    contact = owner_contact(agent, employees)
    people: list[Optional[str]] = []
    if stage in cfg.NOTIFY_OWNER_STAGES:
        people.append(contact)
    if stage in cfg.NOTIFY_MANAGER_STAGES:
        people.append(manager_contact(contact, employees))
    if stage in cfg.NOTIFY_MAILBOX_STAGES:
        people.append(mailbox)
    found = {p.strip().lower() for p in people if p}
    if not found:
        found = {mailbox.strip().lower()}
    return ";".join(sorted(found))


def apply_notices(agent: Agent, employees: dict[str, dict], mailbox: str) -> None:
    agent.notice_recipients = recipients_for(agent, employees, mailbox)
