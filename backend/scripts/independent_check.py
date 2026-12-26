"""Independent recomputation with pandas. Shares no code with app.engine.

Needs pandas, which is not a runtime dependency:  pip install pandas
Usage: python scripts/independent_check.py [summary.json]
Compares duplicates removed, stage counts, orphaned agents and average score.
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

root = Path(__file__).resolve().parents[2]
summary_path = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "results" / "summary.json"
ASOF = pd.Timestamp("2026-12-15")

ag = pd.read_csv(root / "data/agents.csv", dtype=str, keep_default_na=False)
emp = pd.read_csv(root / "data/employees.csv", dtype=str, keep_default_na=False)
con = pd.read_csv(root / "data/connectors.csv", dtype=str, keep_default_na=False)
exm = pd.read_csv(root / "data/exemptions.csv", dtype=str, keep_default_na=False)

ag = ag.apply(lambda col: col.str.strip())
ag["agent_id"] = ag["agent_id"].str.upper()
ag["pos"] = range(len(ag))
ag["ts"] = pd.to_datetime(ag["exported_at"], utc=True)
ag = ag.sort_values(["agent_id", "ts", "pos"]).drop_duplicates("agent_id", keep="last")
dups = len(pd.read_csv(root / "data/agents.csv")) - len(ag)


def to_date(s):
    s = s.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        d = pd.to_datetime(s, errors="coerce")
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:\d{2})?", s):
        t = pd.to_datetime(s, errors="coerce", utc=True)
        d = pd.NaT if pd.isna(t) else t.tz_localize(None).normalize()
    else:
        return pd.NaT
    return pd.NaT if pd.notna(d) and d > ASOF else d


for c in ("created_date", "last_modified_date", "last_used_date"):
    ag[c] = ag[c].map(to_date)
ag["last"] = ag[["last_used_date", "last_modified_date"]].max(axis=1)
ag["last"] = ag["last"].fillna(ag["created_date"])
ag["days"] = (ASOF - ag["last"]).dt.days


def stage(days):
    if pd.isna(days):
        return "Data issue"
    return ("Active" if days < 30 else "Notify" if days < 34 else "Warn" if days < 37
            else "Disable" if days < 90 else "Retire")


ag["stage"] = ag["days"].map(stage)

status = dict(zip(emp["employee_email"].str.strip().str.lower(), emp["employment_status"].str.strip()))
ag["owner"] = ag["owner_email"].str.lower().map(lambda e: status.get(e, "missing"))
ag["orphan"] = ag["owner"].isin(["Terminated", "missing"])

exm["agent_id"] = exm["agent_id"].str.strip().str.upper()
exm["exp"] = pd.to_datetime(exm["expires_on"], errors="coerce")
valid = exm[exm["agent_id"].isin(ag["agent_id"]) & (exm["exp"] >= ASOF)]
ag.loc[ag["agent_id"].isin(valid["agent_id"]) & ag["stage"].isin(["Notify", "Warn", "Disable", "Retire"]),
       "stage"] = "Exempt"

sens = {"public": 0, "internal": 10, "confidential": 25, "highly confidential": 40}
auth = {"sso": 0, "service account": 5, "none": 15}
tiers = {k.strip().lower(): v.strip() for k, v in zip(con["connector_name"], con["risk_tier"])}
yes, no = {"y", "yes", "true", "1"}, {"n", "no", "false", "0"}


def norm(s):
    return re.sub(r"\s+", " ", s.lower().replace("-", " ").replace("_", " ")).strip()


def points(r):
    p = sens.get(norm(r["sensitivity_label"]), 40)
    p += 0 if r["external_sharing"].lower() in no else 20
    p += auth.get(norm(r["authentication"]), 15)
    p += 0 if r["write_actions"].lower() in no else 10
    names = {x.strip().lower() for x in r["data_sources"].split(";") if x.strip()}
    got = [tiers.get(n, "High") for n in names]
    p += 10 if "High" in got else 5 if "Medium" in got else 0
    p += 15 if r["orphan"] else 0
    p += 5 if r["description"] == "" else 0
    return min(p, 100)


ag["score"] = ag.apply(points, axis=1)

mine = {
    "duplicate_rows_removed": dups,
    "agents_in_register": len(ag),
    "orphaned_agents": int(ag["orphan"].sum()),
    "average_risk_score": float((ag["score"].sum() / len(ag) + 1e-9).__round__(2)),
    **{f"stage:{k}": int(v) for k, v in ag["stage"].value_counts().items()},
}
theirs = json.loads(summary_path.read_text())
expected = {
    "duplicate_rows_removed": theirs["duplicate_rows_removed"],
    "agents_in_register": theirs["agents_in_register"],
    "orphaned_agents": theirs["orphaned_agents"],
    "average_risk_score": theirs["average_risk_score"],
    **{f"stage:{k}": v for k, v in theirs["stage_counts"].items() if v},
}
ok = True
for k in sorted(set(mine) | set(expected)):
    match = mine.get(k) == expected.get(k)
    ok &= match
    print(f"{'OK  ' if match else 'DIFF'} {k}: independent={mine.get(k)} engine={expected.get(k)}")
sys.exit(0 if ok else 1)
