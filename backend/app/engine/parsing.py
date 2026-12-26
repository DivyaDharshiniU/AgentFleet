"""Stage 0: parse CSV bytes in memory and check required columns."""
import csv
import io

REQUIRED_COLUMNS = {
    "agents": [
        "agent_id", "agent_name", "description", "owner_email", "environment", "created_date",
        "last_modified_date", "last_used_date", "sensitivity_label", "external_sharing",
        "authentication", "write_actions", "data_sources", "allocated_credits", "exported_at",
    ],
    "employees": ["employee_email", "full_name", "department", "manager_email",
                  "employment_status", "termination_date"],
    "connectors": ["connector_name", "risk_tier", "category"],
    "exemptions": ["exemption_id", "agent_id", "reason", "approved_by", "expires_on"],
}


class ImportDataError(ValueError):
    """The uploaded data cannot be used (missing file, column or unusable value)."""


def parse_csv(kind: str, content: bytes) -> list[dict]:
    """Parse one file. Raises ImportDataError for undecodable input or missing columns."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportDataError(f"{kind}.csv is not valid UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""))
    header = [h.strip() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED_COLUMNS[kind] if c not in header]
    if missing:
        raise ImportDataError(f"{kind}.csv is missing column(s): {', '.join(missing)}")
    reader.fieldnames = header
    rows = []
    for row in reader:
        # short rows give None, extra cells give a None key; neither should crash
        rows.append({k: (v if isinstance(v, str) else "") for k, v in row.items() if k is not None})
    return rows
