"""BR-22, BR-24 and the section 8 summary.

build_summary only reads attributes, so it works on engine Agents and on DB rows.
Reviewer decisions (BR-21) never reach this module.
"""
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from . import rules_config as cfg


def round_half_up(value: Decimal) -> Decimal:
    """Round to MONEY_DECIMAL_PLACES places, halves going up."""
    return value.quantize(Decimal(1).scaleb(-cfg.MONEY_DECIMAL_PLACES), rounding=ROUND_HALF_UP)


def count_issues(issue_lists: Iterable[Iterable[str]]) -> dict[str, int]:
    """BR-23: counts per issue code, keys sorted A to Z."""
    counts = Counter(code for issues in issue_lists for code in issues)
    return {code: counts[code] for code in sorted(counts)}


def build_summary(agents, *, as_of_date, rows_in_file: int, duplicate_rows_removed: int,
                  issue_counts: dict[str, int], exemption_issue_counts: dict[str, int],
                  valid_exemptions: int, credit_price_usd: Decimal, governance_mailbox: str) -> dict:
    agents = list(agents)
    n = len(agents)
    stage_counts = {s: 0 for s in cfg.STAGES}
    band_counts = {b: 0 for b in reversed(cfg.BAND_ORDER)}
    notifications = {s: 0 for s in cfg.STAGES_WITH_NOTICES}
    to_mailbox = 0
    mailbox = governance_mailbox.lower()
    for a in agents:
        stage_counts[a.stage] += 1
        band_counts[a.risk_band] += 1
        if a.notice_recipients:
            notifications[a.stage] += 1
            if mailbox in a.notice_recipients.split(";"):
                to_mailbox += 1

    queue = sorted((a for a in agents if a.in_review_queue), key=lambda a: a.queue_rank)
    total_credits = sum(a.allocated_credits for a in agents)
    reclaimable = sum(a.allocated_credits for a in agents if a.stage in cfg.STAGES_RECLAIMABLE)
    average = round_half_up(Decimal(sum(a.risk_score for a in agents)) / Decimal(n)) if n else Decimal("0.00")

    return {
        "as_of_date": as_of_date.isoformat(),
        "rows_in_file": rows_in_file,
        "duplicate_rows_removed": duplicate_rows_removed,
        "agents_in_register": n,
        "stage_counts": stage_counts,
        "risk_band_counts": band_counts,
        "average_risk_score": float(average),
        "orphaned_agents": sum(1 for a in agents if a.is_orphaned),
        "review_queue_size": len(queue),
        "review_queue_top_10": [a.agent_id for a in queue[: cfg.REVIEW_QUEUE_TOP_N]],
        "notifications_by_stage": notifications,
        "notifications_to_governance_mailbox": to_mailbox,
        "total_allocated_credits": total_credits,
        "reclaimable_credits": reclaimable,
        "reclaimable_usd": float(round_half_up(Decimal(reclaimable) * credit_price_usd)),
        "issue_counts": dict(sorted(issue_counts.items())),
        "exemption_issue_counts": {
            "EXEMPTION_UNKNOWN_AGENT": exemption_issue_counts.get("EXEMPTION_UNKNOWN_AGENT", 0),
            "EXEMPTION_EXPIRED": exemption_issue_counts.get("EXEMPTION_EXPIRED", 0),
        },
        "valid_exemptions": valid_exemptions,
    }
