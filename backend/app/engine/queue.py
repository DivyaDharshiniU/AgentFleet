"""BR-19 and BR-20: review queue membership, reasons and order.

Decisions (BR-21) are not applied here. The queue is built from the imported data only.
"""
from . import rules_config as cfg
from .models import Agent

REASON_HIGH_RISK = "HIGH_RISK"
REASON_ORPHANED = "ORPHANED"


def stage_reason(stage: str) -> str:
    return "STAGE_" + stage.upper().replace(" ", "_")


def queue_reasons(agent: Agent) -> list[str]:
    """BR-19: every reason that applies. Exempt agents still qualify on risk or orphaned."""
    reasons = []
    if agent.risk_band in cfg.QUEUE_BANDS:
        reasons.append(REASON_HIGH_RISK)
    if agent.is_orphaned:
        reasons.append(REASON_ORPHANED)
    if agent.stage in cfg.QUEUE_STAGES:
        reasons.append(stage_reason(agent.stage))
    return reasons


def sort_key(agent: Agent):
    """BR-20: band (Critical first), score desc, days inactive desc (None last), id A-Z."""
    no_days = agent.days_inactive is None
    return (
        cfg.BAND_ORDER.index(agent.risk_band),
        -agent.risk_score,
        no_days,
        0 if no_days else -agent.days_inactive,
        agent.agent_id,
    )


def apply_queue(agents: list[Agent]) -> None:
    """BR-19 and BR-20: set reasons, membership and rank 1..N with no gaps."""
    for agent in agents:
        agent.queue_reasons = queue_reasons(agent)
        agent.in_review_queue = bool(agent.queue_reasons)
        agent.queue_rank = None
    members = sorted((a for a in agents if a.in_review_queue), key=sort_key)
    for rank, agent in enumerate(members, start=1):
        agent.queue_rank = rank
