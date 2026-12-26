import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.models import Base

TABLES = {"import_runs", "employees", "connectors", "exemptions", "agents", "agent_issues", "decisions"}

AGENT_SQL = """INSERT INTO agents VALUES ('{id}','n',NULL,NULL,'Test',NULL,NULL,NULL,'{sens}',false,'SSO',false,
 ARRAY[]::text[],'None',0,now(),'Active',false,NULL,NULL,'{stage}',NULL,{score},'Low','{{}}','',
 ARRAY[]::text[],false,NULL)"""


def add_agent(conn, id="A1", sens="Public", stage="Active", score=0):
    conn.execute(text(AGENT_SQL.format(id=id, sens=sens, stage=stage, score=score)))


@pytest.fixture()
def clean(db_engine):
    with db_engine.begin() as c:
        c.execute(text("TRUNCATE agent_issues, agents, decisions RESTART IDENTITY CASCADE"))
    yield db_engine


def test_migration_creates_all_seven_tables(db_engine):
    names = set(inspect(db_engine).get_table_names())
    assert TABLES <= names and names - TABLES == {"alembic_version"}


def test_migration_matches_models(db_engine):
    with db_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_expected_indexes_exist(db_engine):
    insp = inspect(db_engine)
    agent_idx = {i["name"]: i["column_names"] for i in insp.get_indexes("agents")}
    assert agent_idx["ix_agents_stage"] == ["stage"]
    assert agent_idx["ix_agents_risk_band"] == ["risk_band"]
    assert agent_idx["ix_agents_owner_status"] == ["owner_status"]
    assert agent_idx["ix_agents_environment"] == ["environment"]
    assert agent_idx["ix_agents_queue"] == ["in_review_queue", "queue_rank"]
    assert {i["name"] for i in insp.get_indexes("agent_issues")} == {"ix_agent_issues_agent_id", "ix_agent_issues_code"}
    assert {i["name"] for i in insp.get_indexes("decisions")} == {"ix_decisions_agent_id"}


def test_decisions_has_no_foreign_key_and_issues_cascade(db_engine):
    insp = inspect(db_engine)
    assert insp.get_foreign_keys("decisions") == []
    fk = insp.get_foreign_keys("agent_issues")[0]
    assert fk["referred_table"] == "agents" and fk["options"].get("ondelete") == "CASCADE"


def test_check_constraint_rejects_bad_stage(clean):
    with pytest.raises(IntegrityError), clean.begin() as c:
        add_agent(c, stage="Bogus")


def test_check_constraint_rejects_bad_sensitivity_and_score(clean):
    with pytest.raises(IntegrityError), clean.begin() as c:
        add_agent(c, sens="Secret")
    with pytest.raises(IntegrityError), clean.begin() as c:
        add_agent(c, score=101)


def test_decision_keep_needs_ten_character_note(clean):
    ins = "INSERT INTO decisions (agent_id, decision, note, reviewer) VALUES ('A1','{}',{},'rev')"
    with pytest.raises(IntegrityError), clean.begin() as c:
        c.execute(text(ins.format("Keep", "'short'")))
    with pytest.raises(IntegrityError), clean.begin() as c:
        c.execute(text(ins.format("Keep", "NULL")))
    with pytest.raises(IntegrityError), clean.begin() as c:
        c.execute(text(ins.format("Keep", "'   a       '")))  # 10 characters but only 1 after trim
    with clean.begin() as c:
        c.execute(text(ins.format("Keep", "'long enough note'")))
        c.execute(text(ins.format("Disable", "NULL")))


def test_decision_reviewer_required_and_default_timestamp(clean):
    with pytest.raises(IntegrityError), clean.begin() as c:
        c.execute(text("INSERT INTO decisions (agent_id, decision) VALUES ('A1','Retire')"))
    with clean.begin() as c:
        c.execute(text("INSERT INTO decisions (agent_id, decision, reviewer) VALUES ('A1','Retire','r')"))
        assert c.execute(text("SELECT decided_at FROM decisions")).scalar() is not None


def test_deleting_agent_cascades_issues_but_keeps_decisions(clean):
    with clean.begin() as c:
        add_agent(c, "A1")
        c.execute(text("INSERT INTO agent_issues (agent_id, code) VALUES ('A1','OWNER_MISSING')"))
        c.execute(text("INSERT INTO decisions (agent_id, decision, reviewer) VALUES ('A1','Retire','r')"))
    with clean.begin() as c:
        c.execute(text("DELETE FROM agents"))
    with clean.connect() as c:
        assert c.execute(text("SELECT count(*) FROM agent_issues")).scalar() == 0
        assert c.execute(text("SELECT count(*) FROM decisions")).scalar() == 1
