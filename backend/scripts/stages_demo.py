"""Run BR-01 to BR-14 on the real data and print stage and exemption counts."""
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine import rules_config as cfg  # noqa: E402
from app.engine.cleaning import clean_agents  # noqa: E402
from app.engine.exemptions import apply_exemptions  # noqa: E402
from app.engine.ladder import apply_ladder  # noqa: E402
from app.engine.ownership import apply_ownership, build_employee_index  # noqa: E402
from app.settings import get_settings  # noqa: E402

data = Path(__file__).resolve().parents[2] / "data"


def read(name):
    with open(data / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


as_of = get_settings().as_of_date
agents, removed = clean_agents(read("agents"), read("connectors"), as_of)
employees = build_employee_index(read("employees"))
for a in agents:
    apply_ownership(a, employees)
    apply_ladder(a, as_of)
counts = apply_exemptions(agents, read("exemptions"), as_of)
stages = Counter(a.stage for a in agents)
print("stages:", {s: stages.get(s, 0) for s in cfg.STAGES})
print("orphaned:", sum(a.is_orphaned for a in agents))
print("exemptions:", counts)
