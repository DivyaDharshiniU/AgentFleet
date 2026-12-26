"""Run BR-01 to BR-20 on the real data and print the top 10 queue IDs."""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.cleaning import clean_agents  # noqa: E402
from app.engine.exemptions import apply_exemptions  # noqa: E402
from app.engine.ladder import apply_ladder  # noqa: E402
from app.engine.notices import apply_notices  # noqa: E402
from app.engine.ownership import apply_ownership, build_employee_index  # noqa: E402
from app.engine.queue import apply_queue  # noqa: E402
from app.engine.scoring import apply_scoring  # noqa: E402
from app.settings import get_settings  # noqa: E402

data = Path(__file__).resolve().parents[2] / "data"


def read(name):
    with open(data / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


s = get_settings()
agents, _ = clean_agents(read("agents"), read("connectors"), s.as_of_date)
employees = build_employee_index(read("employees"))
for a in agents:
    apply_ownership(a, employees)
    apply_ladder(a, s.as_of_date)
apply_exemptions(agents, read("exemptions"), s.as_of_date)
for a in agents:
    apply_scoring(a)
    apply_notices(a, employees, s.governance_mailbox)
apply_queue(agents)
queue = sorted((a for a in agents if a.in_review_queue), key=lambda a: a.queue_rank)
print("queue size:", len(queue))
print("average score:", sum(a.risk_score for a in agents) / len(agents))
for a in queue[:10]:
    print(a.queue_rank, a.agent_id, a.risk_band, a.risk_score, a.days_inactive, a.queue_reasons)
