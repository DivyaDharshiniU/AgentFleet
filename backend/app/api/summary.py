"""GET /api/summary: the section 8 JSON, from the agents table and the latest import run.

Decisions are never read here, so they cannot change the numbers (BR-21)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m
from app.db.session import get_db
from app.engine.summary import build_summary
from app.settings import get_settings

router = APIRouter(prefix="/api", tags=["summary"])


@router.get("/summary")
def get_summary(db: Session = Depends(get_db)):
    run = db.scalars(select(m.ImportRun).order_by(m.ImportRun.id.desc()).limit(1)).first()
    if run is None:
        raise HTTPException(404, "no data imported yet")
    agents = db.scalars(select(m.Agent)).all()
    settings = get_settings()
    return build_summary(
        agents,
        as_of_date=run.as_of_date,
        rows_in_file=run.rows_in_file,
        duplicate_rows_removed=run.duplicate_rows_removed,
        issue_counts=run.issue_counts,
        exemption_issue_counts={
            "EXEMPTION_UNKNOWN_AGENT": run.exemption_unknown_agent,
            "EXEMPTION_EXPIRED": run.exemption_expired,
        },
        valid_exemptions=run.valid_exemptions,
        credit_price_usd=settings.credit_price_usd,
        governance_mailbox=settings.governance_mailbox,
    )
