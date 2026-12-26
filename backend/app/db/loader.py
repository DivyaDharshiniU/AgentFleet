"""Writes engine output to the database. Called inside one transaction by the import endpoint."""

from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from app.db import models as m
from app.engine.pipeline import PipelineResult

AGENT_FIELDS = [
    "agent_id", "agent_name", "description", "owner_email", "environment", "created_date",
    "last_modified_date", "last_used_date", "sensitivity_label", "external_sharing", "authentication",
    "write_actions", "data_sources", "highest_connector_tier", "allocated_credits", "exported_at",
    "owner_status", "is_orphaned", "last_activity_date", "days_inactive", "stage",
    "exemption_expires_on", "risk_score", "risk_band", "score_breakdown", "notice_recipients",
    "queue_reasons", "in_review_queue", "queue_rank",
]


def _clear_register(session: Session) -> None:
    """Empty every register table. Decisions are not touched. Agent issues go with their agents."""
    session.execute(delete(m.AgentIssue))
    session.execute(delete(m.Agent))
    session.execute(delete(m.Employee))
    session.execute(delete(m.Connector))
    session.execute(delete(m.Exemption))


def _insert_agents(session: Session, result: PipelineResult) -> None:
    rows = [{f: getattr(a, f) for f in AGENT_FIELDS} for a in result.agents]
    if rows:
        session.execute(insert(m.Agent), rows)


def _insert_issues(session: Session, result: PipelineResult) -> None:
    rows = [{"agent_id": a.agent_id, "code": code} for a in result.agents for code in a.issues]
    if rows:
        session.execute(insert(m.AgentIssue), rows)


def _insert_reference_data(session: Session, result: PipelineResult) -> None:
    for model, rows in ((m.Employee, result.employees), (m.Connector, result.connectors),
                        (m.Exemption, result.exemptions)):
        if rows:
            session.execute(insert(model), rows)


def replace_register(session: Session, result: PipelineResult, as_of) -> m.ImportRun:
    """Empty and reload the register tables and add an import_runs row.

    The caller owns the transaction: an exception here rolls everything back.
    """
    _clear_register(session)
    _insert_reference_data(session, result)
    _insert_agents(session, result)
    _insert_issues(session, result)
    s = result.stats
    run = m.ImportRun(
        as_of_date=as_of,
        rows_in_file=s["rows_in_file"],
        duplicate_rows_removed=s["duplicate_rows_removed"],
        agents_in_register=s["agents_in_register"],
        exemption_unknown_agent=s["exemption_unknown_agent"],
        exemption_expired=s["exemption_expired"],
        valid_exemptions=s["valid_exemptions"],
        issue_counts=s["issue_counts"],
    )
    session.add(run)
    session.flush()
    return run

