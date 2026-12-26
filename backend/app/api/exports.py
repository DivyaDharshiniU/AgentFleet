"""GET /api/exports/register.csv: the cleaned register."""
import csv
import io

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.agents import utc_iso
from app.db import models as m
from app.db.session import get_db
from app.engine.scoring import score_breakdown
from app.engine.models import Agent as EngineAgent

router = APIRouter(prefix="/api", tags=["exports"])

COLUMNS = [
    "agent_id", "agent_name", "description", "owner_email", "environment", "created_date",
    "last_modified_date", "last_used_date", "sensitivity_label", "external_sharing", "authentication",
    "write_actions", "data_sources", "highest_connector_tier", "allocated_credits", "exported_at",
    "owner_status", "is_orphaned", "last_activity_date", "days_inactive", "stage", "exemption_expires_on",
    "risk_score", "risk_band",
]
BREAKDOWN_COLUMNS = list(score_breakdown(EngineAgent(agent_id="")))
EXTRA_COLUMNS = ["notice_recipients", "queue_reasons", "in_review_queue", "queue_rank", "issues"]


def safe_cell(value):
    """Convert to a CSV cell. Text starting with = + - @ gets a leading quote so spreadsheets do not
    run it as a formula."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        value = ";".join(str(v) for v in value)
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


@router.get("/exports/register.csv")
def export_register(db: Session = Depends(get_db)):
    rows = db.scalars(select(m.Agent).order_by(m.Agent.agent_id)).all()
    issues: dict[str, list[str]] = {}
    for agent_id, code in db.execute(select(m.AgentIssue.agent_id, m.AgentIssue.code).order_by(m.AgentIssue.id)):
        issues.setdefault(agent_id, []).append(code)

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(COLUMNS + [f"points_{c}" for c in BREAKDOWN_COLUMNS] + EXTRA_COLUMNS)
    for agent in rows:
        cells = [getattr(agent, c) for c in COLUMNS]
        cells[COLUMNS.index("exported_at")] = utc_iso(agent.exported_at)
        cells += [agent.score_breakdown.get(c, 0) for c in BREAKDOWN_COLUMNS]
        cells += [agent.notice_recipients, agent.queue_reasons, agent.in_review_queue, agent.queue_rank,
                  issues.get(agent.agent_id, [])]
        writer.writerow([safe_cell(c) for c in cells])
    return Response(
        content=out.getvalue(), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="register.csv"'},
    )

