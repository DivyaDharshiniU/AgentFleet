"""Plain data containers passed between engine stages. No DB or web imports."""
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional


@dataclass
class Agent:
    agent_id: str
    agent_name: str = ""
    description: Optional[str] = None
    owner_email: Optional[str] = None
    environment: str = ""
    created_date: Optional[date] = None
    last_modified_date: Optional[date] = None
    last_used_date: Optional[date] = None
    sensitivity_label: str = "Highly Confidential"
    external_sharing: bool = True
    authentication: str = "None"
    write_actions: bool = True
    data_sources: list = field(default_factory=list)
    highest_connector_tier: str = "None"
    allocated_credits: int = 0
    exported_at: Optional[datetime] = None
    issues: list = field(default_factory=list)
    # filled by later stages
    owner_status: str = "Unknown"
    is_orphaned: bool = True
    last_activity_date: Optional[date] = None
    days_inactive: Optional[int] = None
    stage: str = "Data issue"
    exemption_expires_on: Optional[date] = None
    risk_score: int = 0
    risk_band: str = "Low"
    score_breakdown: dict = field(default_factory=dict)
    notice_recipients: str = ""
    queue_reasons: list = field(default_factory=list)
    in_review_queue: bool = False
    queue_rank: Optional[int] = None
