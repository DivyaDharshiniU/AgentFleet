"""Print the row count of each CSV in the data folder.

Usage: python scripts/count_rows.py [data_dir]
"""
import csv
import sys
from pathlib import Path

data_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "data"
for name in ("agents", "employees", "connectors", "exemptions"):
    with open(data_dir / f"{name}.csv", newline="", encoding="utf-8") as f:
        print(f"{name}.csv: {sum(1 for _ in csv.DictReader(f))} rows")
