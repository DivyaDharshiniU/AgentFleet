"""SQLAlchemy models for the 7 tables. Text columns with CHECK constraints, not enums."""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    ARRAY, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Text, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _in(column: str, values: list[str]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class ImportRun(Base):
    __tablename__ = "import_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    as_of_date: Mapped[date] = mapped_column(Date)
    rows_in_file: Mapped[int] = mapped_column(Integer)
    duplicate_rows_removed: Mapped[int] = mapped_column(Integer)
    agents_in_register: Mapped[int] = mapped_column(Integer)
    exemption_unknown_agent: Mapped[int] = mapped_column(Integer)
    exemption_expired: Mapped[int] = mapped_column(Integer)
    valid_exemptions: Mapped[int] = mapped_column(Integer)
    issue_counts: Mapped[dict] = mapped_column(JSONB)


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint(_in("employment_status", ["Active", "On Leave", "Terminated"]),
                        name="ck_employees_status"),
    )

    employee_email: Mapped[str] = mapped_column(Text, primary_key=True)
    full_name: Mapped[str] = mapped_column(Text)
    department: Mapped[str] = mapped_column(Text)
    manager_email: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    employment_status: Mapped[str] = mapped_column(Text)
    termination_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)


class Connector(Base):
    __tablename__ = "connectors"
    __table_args__ = (
        CheckConstraint(_in("risk_tier", ["Low", "Medium", "High"]), name="ck_connectors_tier"),
    )

    connector_key: Mapped[str] = mapped_column(Text, primary_key=True)
    connector_name: Mapped[str] = mapped_column(Text)
    risk_tier: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)


class Exemption(Base):
    __tablename__ = "exemptions"
    __table_args__ = (
        CheckConstraint(_in("status", ["Valid", "Expired", "UnknownAgent"]), name="ck_exemptions_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exemption_id: Mapped[str] = mapped_column(Text)
    agent_id: Mapped[str] = mapped_column(Text)  # no FK: may name an agent that is not in the register
    reason: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[str] = mapped_column(Text)
    expires_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(Text)


class Agent(Base):
    __tablename__ = "agents"
    __table_args__ = (
        CheckConstraint(_in("sensitivity_label", ["Public", "Internal", "Confidential", "Highly Confidential"]),
                        name="ck_agents_sensitivity"),
        CheckConstraint(_in("authentication", ["SSO", "Service Account", "None"]), name="ck_agents_auth"),
        CheckConstraint(_in("highest_connector_tier", ["None", "Low", "Medium", "High"]),
                        name="ck_agents_connector_tier"),
        CheckConstraint(_in("owner_status", ["Active", "Terminated", "Unknown"]), name="ck_agents_owner_status"),
        CheckConstraint(
            _in("stage", ["Active", "Notify", "Warn", "Disable", "Retire", "Exempt", "Data issue"]),
            name="ck_agents_stage"),
        CheckConstraint("risk_score BETWEEN 0 AND 100", name="ck_agents_score"),
        CheckConstraint(_in("risk_band", ["Low", "Medium", "High", "Critical"]), name="ck_agents_band"),
        Index("ix_agents_stage", "stage"),
        Index("ix_agents_risk_band", "risk_band"),
        Index("ix_agents_owner_status", "owner_status"),
        Index("ix_agents_environment", "environment"),
        Index("ix_agents_queue", "in_review_queue", "queue_rank"),
    )

    agent_id: Mapped[str] = mapped_column(Text, primary_key=True)
    agent_name: Mapped[str] = mapped_column(Text)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    owner_email: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    environment: Mapped[str] = mapped_column(Text)
    created_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    last_modified_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    last_used_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    sensitivity_label: Mapped[str] = mapped_column(Text)
    external_sharing: Mapped[bool] = mapped_column(Boolean)
    authentication: Mapped[str] = mapped_column(Text)
    write_actions: Mapped[bool] = mapped_column(Boolean)
    data_sources: Mapped[list[str]] = mapped_column(ARRAY(Text))
    highest_connector_tier: Mapped[str] = mapped_column(Text)
    allocated_credits: Mapped[int] = mapped_column(Integer)
    exported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    owner_status: Mapped[str] = mapped_column(Text)
    is_orphaned: Mapped[bool] = mapped_column(Boolean)
    last_activity_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    days_inactive: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stage: Mapped[str] = mapped_column(Text)
    exemption_expires_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    risk_score: Mapped[int] = mapped_column(Integer)
    risk_band: Mapped[str] = mapped_column(Text)
    score_breakdown: Mapped[dict] = mapped_column(JSONB)
    notice_recipients: Mapped[str] = mapped_column(Text)
    queue_reasons: Mapped[list[str]] = mapped_column(ARRAY(Text))
    in_review_queue: Mapped[bool] = mapped_column(Boolean)
    queue_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    issues: Mapped[list["AgentIssue"]] = relationship(
        back_populates="agent", cascade="all, delete-orphan", passive_deletes=True
    )


class AgentIssue(Base):
    __tablename__ = "agent_issues"
    __table_args__ = (Index("ix_agent_issues_agent_id", "agent_id"), Index("ix_agent_issues_code", "code"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    agent_id: Mapped[str] = mapped_column(Text, ForeignKey("agents.agent_id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(Text)

    agent: Mapped[Agent] = relationship(back_populates="issues")


class Decision(Base):
    """Append-only. No FK to agents, so decisions survive re-imports."""

    __tablename__ = "decisions"
    __table_args__ = (
        CheckConstraint(_in("decision", ["Keep", "Disable", "Retire"]), name="ck_decisions_decision"),
        CheckConstraint(
            "decision <> 'Keep' OR (note IS NOT NULL AND char_length(btrim(note)) >= 10)",
            name="ck_decisions_keep_note",
        ),
        Index("ix_decisions_agent_id", "agent_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    agent_id: Mapped[str] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(Text)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewer: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
