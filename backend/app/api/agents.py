"""GET /api/agents and GET /api/agents/{agent_id}."""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db import models as m
from app.db.session import get_db
from app.engine.cleaning import normalise_agent_id

router = APIRouter(prefix="/api", tags=["agents"])

issue_count_sq = (
    select(func.count(m.AgentIssue.id)).where(m.AgentIssue.agent_id == m.Agent.agent_id).scalar_subquery()
)
current_decision_sq = (
    select(m.Decision.decision).where(m.Decision.agent_id == m.Agent.agent_id)
    .order_by(m.Decision.id.desc()).limit(1).scalar_subquery()
)

SORT_COLUMNS = {
    "agent_id": m.Agent.agent_id,
    "agent_name": m.Agent.agent_name,
    "owner_email": m.Agent.owner_email,
    "environment": m.Agent.environment,
    "owner_status": m.Agent.owner_status,
    "stage": m.Agent.stage,
    "risk_score": m.Agent.risk_score,
    "risk_band": m.Agent.risk_score,  # band order is score order
    "days_inactive": m.Agent.days_inactive,
    "issue_count": issue_count_sq,
}


def utc_iso(value: datetime) -> str:
    """Timestamps leave the API in UTC whatever the database session time zone is."""
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def history_for(db: Session, agent_id: str) -> list[dict]:
    """Decision history, newest first."""
    rows = db.scalars(
        select(m.Decision).where(m.Decision.agent_id == agent_id).order_by(m.Decision.id.desc())
    ).all()
    return [
        {"id": d.id, "decision": d.decision, "note": d.note, "reviewer": d.reviewer,
         "decided_at": utc_iso(d.decided_at)}
        for d in rows
    ]


def _like_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/agents")
def list_agents(
    stage: Optional[str] = None,
    band: Optional[str] = None,
    owner_status: Optional[str] = None,
    environment: Optional[str] = None,
    q: Optional[str] = Query(None, description="search id, name, owner email or description"),
    sort: str = "agent_id",
    order: str = Query("asc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    db: Session = Depends(get_db),
):
    if sort not in SORT_COLUMNS:
        raise HTTPException(400, f"sort must be one of: {', '.join(SORT_COLUMNS)}")
    conditions = []
    for column, value in ((m.Agent.stage, stage), (m.Agent.risk_band, band),
                          (m.Agent.owner_status, owner_status), (m.Agent.environment, environment)):
        if value:
            conditions.append(column == value)
    if q and q.strip():
        pattern = f"%{_like_escape(q.strip())}%"
        conditions.append(or_(
            m.Agent.agent_id.ilike(pattern, escape="\\"), m.Agent.agent_name.ilike(pattern, escape="\\"),
            m.Agent.owner_email.ilike(pattern, escape="\\"), m.Agent.description.ilike(pattern, escape="\\"),
        ))
    total = db.scalar(select(func.count()).select_from(m.Agent).where(*conditions))
    key = SORT_COLUMNS[sort]
    key = key.desc().nulls_last() if order == "desc" else key.asc().nulls_last()
    rows = db.execute(
        select(m.Agent, issue_count_sq.label("issue_count"), current_decision_sq.label("current_decision"))
        .where(*conditions).order_by(key, m.Agent.agent_id)
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    items = [
        {
            "agent_id": a.agent_id, "agent_name": a.agent_name, "owner_email": a.owner_email,
            "environment": a.environment, "owner_status": a.owner_status, "is_orphaned": a.is_orphaned,
            "stage": a.stage, "risk_score": a.risk_score, "risk_band": a.risk_band,
            "days_inactive": a.days_inactive, "issue_count": issue_count,
            "in_review_queue": a.in_review_queue, "current_decision": decision,
        }
        for a, issue_count, decision in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/agents/{agent_id}")
def get_agent(agent_id: str, db: Session = Depends(get_db)):
    agent = db.get(m.Agent, normalise_agent_id(agent_id))
    if agent is None:
        raise HTTPException(404, "agent not found")
    issues = db.scalars(
        select(m.AgentIssue.code).where(m.AgentIssue.agent_id == agent.agent_id).order_by(m.AgentIssue.id)
    ).all()
    exemptions = db.scalars(
        select(m.Exemption).where(m.Exemption.agent_id == agent.agent_id).order_by(m.Exemption.id)
    ).all()
    owner = db.get(m.Employee, agent.owner_email) if agent.owner_email else None
    manager = db.get(m.Employee, owner.manager_email) if owner and owner.manager_email else None
    history = history_for(db, agent.agent_id)
    return {
        "agent_id": agent.agent_id, "agent_name": agent.agent_name, "description": agent.description,
        "owner_email": agent.owner_email, "environment": agent.environment,
        "created_date": agent.created_date, "last_modified_date": agent.last_modified_date,
        "last_used_date": agent.last_used_date, "sensitivity_label": agent.sensitivity_label,
        "external_sharing": agent.external_sharing, "authentication": agent.authentication,
        "write_actions": agent.write_actions, "data_sources": agent.data_sources,
        "highest_connector_tier": agent.highest_connector_tier, "allocated_credits": agent.allocated_credits,
        "exported_at": utc_iso(agent.exported_at), "owner_status": agent.owner_status, "is_orphaned": agent.is_orphaned,
        "last_activity_date": agent.last_activity_date, "days_inactive": agent.days_inactive,
        "stage": agent.stage, "exemption_expires_on": agent.exemption_expires_on,
        "risk_score": agent.risk_score, "risk_band": agent.risk_band,
        "score_breakdown": agent.score_breakdown,
        "notice_recipients": [r for r in agent.notice_recipients.split(";") if r],
        "queue_reasons": agent.queue_reasons, "in_review_queue": agent.in_review_queue,
        "queue_rank": agent.queue_rank,
        "issues": list(issues),
        "owner": None if owner is None else {
            "name": owner.full_name, "department": owner.department,
            "employment_status": owner.employment_status, "termination_date": owner.termination_date,
            "manager_email": owner.manager_email, "manager_name": manager.full_name if manager else None,
            "manager_status": manager.employment_status if manager else None,
        },
        "exemptions": [
            {"exemption_id": e.exemption_id, "reason": e.reason, "approved_by": e.approved_by,
             "expires_on": e.expires_on, "status": e.status}
            for e in exemptions
        ],
        "decisions": history,
        "current_decision": history[0] if history else None,
    }
