"""initial schema: the 7 Fleetwatch tables

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("imported_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("rows_in_file", sa.Integer(), nullable=False),
        sa.Column("duplicate_rows_removed", sa.Integer(), nullable=False),
        sa.Column("agents_in_register", sa.Integer(), nullable=False),
        sa.Column("exemption_unknown_agent", sa.Integer(), nullable=False),
        sa.Column("exemption_expired", sa.Integer(), nullable=False),
        sa.Column("valid_exemptions", sa.Integer(), nullable=False),
        sa.Column("issue_counts", postgresql.JSONB(), nullable=False),
    )
    op.create_table(
        "employees",
        sa.Column("employee_email", sa.Text(), primary_key=True),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("department", sa.Text(), nullable=False),
        sa.Column("manager_email", sa.Text(), nullable=True),
        sa.Column("employment_status", sa.Text(), nullable=False),
        sa.Column("termination_date", sa.Date(), nullable=True),
        sa.CheckConstraint("employment_status IN ('Active', 'On Leave', 'Terminated')", name="ck_employees_status"),
    )
    op.create_table(
        "connectors",
        sa.Column("connector_key", sa.Text(), primary_key=True),
        sa.Column("connector_name", sa.Text(), nullable=False),
        sa.Column("risk_tier", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.CheckConstraint("risk_tier IN ('Low', 'Medium', 'High')", name="ck_connectors_tier"),
    )
    op.create_table(
        "exemptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exemption_id", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("approved_by", sa.Text(), nullable=False),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.CheckConstraint("status IN ('Valid', 'Expired', 'UnknownAgent')", name="ck_exemptions_status"),
    )
    op.create_table(
        "agents",
        sa.Column("agent_id", sa.Text(), primary_key=True),
        sa.Column("agent_name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("owner_email", sa.Text(), nullable=True),
        sa.Column("environment", sa.Text(), nullable=False),
        sa.Column("created_date", sa.Date(), nullable=True),
        sa.Column("last_modified_date", sa.Date(), nullable=True),
        sa.Column("last_used_date", sa.Date(), nullable=True),
        sa.Column("sensitivity_label", sa.Text(), nullable=False),
        sa.Column("external_sharing", sa.Boolean(), nullable=False),
        sa.Column("authentication", sa.Text(), nullable=False),
        sa.Column("write_actions", sa.Boolean(), nullable=False),
        sa.Column("data_sources", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("highest_connector_tier", sa.Text(), nullable=False),
        sa.Column("allocated_credits", sa.Integer(), nullable=False),
        sa.Column("exported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("owner_status", sa.Text(), nullable=False),
        sa.Column("is_orphaned", sa.Boolean(), nullable=False),
        sa.Column("last_activity_date", sa.Date(), nullable=True),
        sa.Column("days_inactive", sa.Integer(), nullable=True),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("exemption_expires_on", sa.Date(), nullable=True),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("risk_band", sa.Text(), nullable=False),
        sa.Column("score_breakdown", postgresql.JSONB(), nullable=False),
        sa.Column("notice_recipients", sa.Text(), nullable=False),
        sa.Column("queue_reasons", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("in_review_queue", sa.Boolean(), nullable=False),
        sa.Column("queue_rank", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "sensitivity_label IN ('Public', 'Internal', 'Confidential', 'Highly Confidential')",
            name="ck_agents_sensitivity"),
        sa.CheckConstraint("authentication IN ('SSO', 'Service Account', 'None')", name="ck_agents_auth"),
        sa.CheckConstraint("highest_connector_tier IN ('None', 'Low', 'Medium', 'High')",
                           name="ck_agents_connector_tier"),
        sa.CheckConstraint("owner_status IN ('Active', 'Terminated', 'Unknown')", name="ck_agents_owner_status"),
        sa.CheckConstraint(
            "stage IN ('Active', 'Notify', 'Warn', 'Disable', 'Retire', 'Exempt', 'Data issue')",
            name="ck_agents_stage"),
        sa.CheckConstraint("risk_score BETWEEN 0 AND 100", name="ck_agents_score"),
        sa.CheckConstraint("risk_band IN ('Low', 'Medium', 'High', 'Critical')", name="ck_agents_band"),
    )
    op.create_index("ix_agents_stage", "agents", ["stage"])
    op.create_index("ix_agents_risk_band", "agents", ["risk_band"])
    op.create_index("ix_agents_owner_status", "agents", ["owner_status"])
    op.create_index("ix_agents_environment", "agents", ["environment"])
    op.create_index("ix_agents_queue", "agents", ["in_review_queue", "queue_rank"])

    op.create_table(
        "agent_issues",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("agent_id", sa.Text(), sa.ForeignKey("agents.agent_id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
    )
    op.create_index("ix_agent_issues_agent_id", "agent_issues", ["agent_id"])
    op.create_index("ix_agent_issues_code", "agent_issues", ["code"])

    # No foreign key to agents: decisions must survive a re-import that replaces the register.
    op.create_table(
        "decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("agent_id", sa.Text(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("reviewer", sa.Text(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("decision IN ('Keep', 'Disable', 'Retire')", name="ck_decisions_decision"),
        sa.CheckConstraint(
            "decision <> 'Keep' OR (note IS NOT NULL AND char_length(btrim(note)) >= 10)",
            name="ck_decisions_keep_note"),
    )
    op.create_index("ix_decisions_agent_id", "decisions", ["agent_id"])


def downgrade() -> None:
    for table in ("decisions", "agent_issues", "agents", "exemptions", "connectors", "employees", "import_runs"):
        op.drop_table(table)
