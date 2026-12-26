"""BR-14: exemptions."""
from datetime import date
from typing import Optional

from . import rules_config as cfg
from .cleaning import normalise_agent_id, parse_valid_date
from .models import Agent


def classify_exemption(expires_raw, as_of: date) -> tuple[bool, Optional[date]]:
    """Return (is_valid, expiry date). Blank, invalid or before as-of is not valid.

    An expiry equal to as-of is still valid. Future expiry dates are expected here.
    """
    text = (expires_raw or "").strip()
    expiry = parse_valid_date(text) if text else None
    if expiry is None or expiry < as_of:
        return False, expiry
    return True, expiry


def process_exemptions(agents: list[Agent], exemption_rows: list[dict], as_of: date):
    """BR-14. Updates agents in place. Returns (counts, classified rows).

    counts is {"EXEMPTION_UNKNOWN_AGENT", "EXEMPTION_EXPIRED", "valid_exemptions"}, where
    valid_exemptions is the number of agents with at least one valid exemption.
    Each classified row has a status of Valid, Expired or UnknownAgent.
    """
    by_id = {a.agent_id: a for a in agents}
    unknown = expired = 0
    latest: dict[str, date] = {}
    classified: list[dict] = []
    for row in exemption_rows:
        agent_id = normalise_agent_id(row.get("agent_id"))
        record = {
            "exemption_id": (row.get("exemption_id") or "").strip(),
            "agent_id": agent_id,
            "reason": (row.get("reason") or "").strip(),
            "approved_by": (row.get("approved_by") or "").strip(),
            "expires_on": None,
            "status": "Valid",
        }
        classified.append(record)
        if agent_id not in by_id:
            unknown += 1
            record["status"] = "UnknownAgent"
            continue
        valid, expiry = classify_exemption(row.get("expires_on"), as_of)
        record["expires_on"] = expiry
        if not valid:
            expired += 1
            record["status"] = "Expired"
            continue
        if agent_id not in latest or expiry > latest[agent_id]:
            latest[agent_id] = expiry
    for agent_id, expiry in latest.items():
        agent = by_id[agent_id]
        agent.exemption_expires_on = expiry
        if agent.stage in cfg.STAGES_EXEMPTABLE:
            agent.stage = cfg.EXEMPT_STAGE
    counts = {
        "EXEMPTION_UNKNOWN_AGENT": unknown,
        "EXEMPTION_EXPIRED": expired,
        "valid_exemptions": len(latest),
    }
    return counts, classified


def apply_exemptions(agents: list[Agent], exemption_rows: list[dict], as_of: date) -> dict:
    """BR-14 counts only. See process_exemptions."""
    return process_exemptions(agents, exemption_rows, as_of)[0]
