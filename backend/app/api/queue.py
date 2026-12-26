"""GET /api/review-queue: BR-19 members without a decision, in BR-20 order."""
from fastapi import APIRouter, Depends
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.db import models as m
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["queue"])


@router.get("/review-queue")
def review_queue(db: Session = Depends(get_db)):
    decided = exists().where(m.Decision.agent_id == m.Agent.agent_id)
    agents = db.scalars(
        select(m.Agent).where(m.Agent.in_review_queue, ~decided).order_by(m.Agent.queue_rank)
    ).all()
    return {
        "total": len(agents),
        "items": [
            {
                "queue_rank": a.queue_rank, "agent_id": a.agent_id, "agent_name": a.agent_name,
                "owner_email": a.owner_email, "owner_status": a.owner_status, "stage": a.stage,
                "risk_band": a.risk_band, "risk_score": a.risk_score, "days_inactive": a.days_inactive,
                "reasons": a.queue_reasons,
            }
            for a in agents
        ],
    }
