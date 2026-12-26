"""Run the engine on the data folder (no database) and write results/summary.json.

Usage: python scripts/write_summary.py [output_path]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.parsing import REQUIRED_COLUMNS  # noqa: E402
from app.engine.pipeline import run_pipeline  # noqa: E402
from app.settings import get_settings  # noqa: E402

root = Path(__file__).resolve().parents[2]
out = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "results" / "summary.json"
s = get_settings()
files = {k: (root / "data" / f"{k}.csv").read_bytes() for k in REQUIRED_COLUMNS}
result = run_pipeline(files, as_of=s.as_of_date, credit_price_usd=s.credit_price_usd,
                      governance_mailbox=s.governance_mailbox)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(result.summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result.summary, indent=2))
