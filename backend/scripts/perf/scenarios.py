"""The request scenarios that are measured. Shared by the benchmark and the EXPLAIN step."""
from dataclasses import dataclass, field

from sqlalchemy import text

# Sort keys the register accepts (mirrors app.api.agents.SORT_COLUMNS).
SORT_KEYS = ["agent_id", "agent_name", "owner_email", "environment", "owner_status", "stage",
             "risk_score", "risk_band", "days_inactive", "issue_count"]


@dataclass
class Scenario:
    name: str
    group: str
    method: str
    path: str
    json: dict | None = None
    read_only: bool = True
    note: str = ""
    params: dict = field(default_factory=dict)

    def send(self, client):
        return client.request(self.method, self.path, json=self.json)


def discover_ids(engine) -> dict:
    """Pick representative agents from the loaded data."""
    q = lambda sql: _one(engine, sql)  # noqa: E731
    return {
        "most_issues": q("SELECT agent_id FROM agent_issues GROUP BY agent_id "
                         "ORDER BY count(*) DESC, agent_id LIMIT 1"),
        "with_exemption": q("SELECT e.agent_id FROM exemptions e JOIN agents a USING (agent_id) "
                            "WHERE e.status = 'Valid' ORDER BY e.agent_id LIMIT 1"),
        "with_decisions": q("SELECT agent_id FROM decisions GROUP BY agent_id "
                            "ORDER BY count(*) DESC, agent_id LIMIT 1"),
        "plain": q("SELECT agent_id FROM agents a WHERE NOT EXISTS "
                   "(SELECT 1 FROM agent_issues i WHERE i.agent_id = a.agent_id) ORDER BY agent_id LIMIT 1"),
        "any": q("SELECT agent_id FROM agents WHERE NOT in_review_queue ORDER BY agent_id LIMIT 1"),
    }


def _one(engine, sql):
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar()


def build_scenarios(ids: dict) -> list[Scenario]:
    s: list[Scenario] = []
    add = lambda *a, **k: s.append(Scenario(*a, **k))  # noqa: E731

    add("control.health", "control", "GET", "/api/health",
        note="no database access: the fixed cost of the test client plus FastAPI")

    add("summary", "summary", "GET", "/api/summary", note="builds the summary from every agent row")

    add("register.default", "register", "GET", "/api/agents")
    add("register.filter.stage", "register", "GET", "/api/agents?stage=Retire")
    add("register.filter.band", "register", "GET", "/api/agents?band=High")
    add("register.filter.owner_status", "register", "GET", "/api/agents?owner_status=Terminated")
    add("register.filter.environment", "register", "GET", "/api/agents?environment=Production")
    add("register.filter.combined", "register", "GET",
        "/api/agents?stage=Retire&band=High&owner_status=Unknown&environment=Production")
    add("register.search.id", "register-search", "GET", "/api/agents?q=AGT-0071",
        note="matches a few rows")
    add("register.search.email", "register-search", "GET", "/api/agents?q=ishaan",
        note="matches some rows")
    add("register.search.common_word", "register-search", "GET", "/api/agents?q=staff",
        note="matches every description")
    add("register.search.no_match", "register-search", "GET", "/api/agents?q=zzzzzz",
        note="forces a scan with no hits")
    for key in SORT_KEYS:
        for order in ("asc", "desc"):
            add(f"register.sort.{key}.{order}", "register-sort", "GET",
                f"/api/agents?sort={key}&order={order}")
    add("register.page.deep", "register-paging", "GET", "/api/agents?page=100&page_size=25",
        note="page 100 of the register")
    add("register.page.deep_by_issues", "register-paging", "GET",
        "/api/agents?page=100&page_size=25&sort=issue_count&order=desc")
    add("register.page_size_200", "register-paging", "GET", "/api/agents?page_size=200")

    for label in ("most_issues", "with_exemption", "with_decisions", "plain"):
        add(f"agent.detail.{label}", "detail", "GET", f"/api/agents/{ids[label]}")
    add("agent.detail.missing", "detail", "GET", "/api/agents/AGT-99999", note="404 path")

    add("review_queue", "queue", "GET", "/api/review-queue")
    add("export.register_csv", "export", "GET", "/api/exports/register.csv")

    add("decision.post", "write", "POST", f"/api/agents/{ids['any']}/decision",
        json={"decision": "Retire", "reviewer": "perf-bench"}, read_only=False,
        note="inserts one decisions row; removed after the run")
    return s
