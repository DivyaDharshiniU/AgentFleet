"""Clean data/agents.csv and print duplicates removed and issue counts."""
import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.cleaning import clean_agents  # noqa: E402
from app.settings import get_settings  # noqa: E402

data = Path(__file__).resolve().parents[2] / "data"


def read(name):
    with open(data / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


raw = read("agents")
agents, removed = clean_agents(raw, read("connectors"), get_settings().as_of_date)
print(f"rows in: {len(raw)}  duplicates removed: {removed}  agents: {len(agents)}")
counts = Counter(i for a in agents for i in a.issues)
for code in sorted(counts):
    print(f"  {code}: {counts[code]}")
