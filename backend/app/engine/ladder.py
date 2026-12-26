"""BR-11 to BR-13: last activity, days inactive and stage."""
from datetime import date
from typing import Optional

from . import rules_config as cfg
from .models import Agent


def last_activity_date(used: Optional[date], modified: Optional[date], created: Optional[date]) -> Optional[date]:
    """BR-11: later of last_used and last_modified; else created; else None."""
    candidates = [d for d in (used, modified) if d is not None]
    if candidates:
        return max(candidates)
    return created


def days_inactive(last_activity: date, as_of: date) -> int:
    """BR-12: whole days between as-of date and last activity."""
    return (as_of - last_activity).days


def stage_for_days(days: int) -> str:
    """BR-13: thresholds come from rules_config.STAGE_THRESHOLDS."""
    for minimum, stage in cfg.STAGE_THRESHOLDS:
        if days >= minimum:
            return stage
    return cfg.STAGE_THRESHOLDS[-1][1]


def apply_ladder(agent: Agent, as_of: date) -> None:
    """BR-11 to BR-13: set last_activity_date, days_inactive and stage."""
    last = last_activity_date(agent.last_used_date, agent.last_modified_date, agent.created_date)
    agent.last_activity_date = last
    if last is None:
        agent.days_inactive = None
        agent.stage = cfg.DATA_ISSUE_STAGE
        agent.issues.append("NO_USABLE_DATES")
        return
    agent.days_inactive = days_inactive(last, as_of)
    agent.stage = stage_for_days(agent.days_inactive)
