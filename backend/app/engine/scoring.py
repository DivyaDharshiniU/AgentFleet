"""BR-15 to BR-17: risk points, score, band and per-factor breakdown."""
from . import rules_config as cfg
from .models import Agent


def score_breakdown(agent: Agent) -> dict[str, int]:
    """BR-15 and BR-17: points per factor. All factors are always present."""
    return {
        "sensitivity": cfg.SENSITIVITY_POINTS[agent.sensitivity_label],
        "external_sharing": cfg.EXTERNAL_SHARING_POINTS if agent.external_sharing else 0,
        "authentication": cfg.AUTHENTICATION_POINTS[agent.authentication],
        "write_actions": cfg.WRITE_ACTIONS_POINTS if agent.write_actions else 0,
        "connector_tier": cfg.CONNECTOR_TIER_POINTS[agent.highest_connector_tier],
        "orphaned": cfg.ORPHANED_POINTS if agent.is_orphaned else 0,
        "blank_description": cfg.BLANK_DESCRIPTION_POINTS if not agent.description else 0,
    }


def capped_score(breakdown: dict[str, int]) -> int:
    """BR-16: total, capped."""
    return min(sum(breakdown.values()), cfg.MAX_RISK_SCORE)


def band_for_score(score: int) -> str:
    """BR-16: band cut-offs come from rules_config.RISK_BANDS."""
    for minimum, band in cfg.RISK_BANDS:
        if score >= minimum:
            return band
    return cfg.RISK_BANDS[-1][1]


def apply_scoring(agent: Agent) -> None:
    """BR-15 to BR-17. Needs is_orphaned and the cleaned fields."""
    agent.score_breakdown = score_breakdown(agent)
    agent.risk_score = capped_score(agent.score_breakdown)
    agent.risk_band = band_for_score(agent.risk_score)
