"""BR-01 to BR-09: pure cleaning functions.

Each value-level function returns (cleaned_value, issue_codes). No clock, DB or web imports.
"""
import re
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from . import rules_config as cfg
from .models import Agent

_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})", re.ASCII)
_DATETIME_RE = re.compile(
    r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?(Z|[+-]\d{2}:\d{2})?",
    re.ASCII,
)
_DIGITS_RE = re.compile(r"[0-9]+", re.ASCII)


def _s(value) -> str:
    return "" if value is None else str(value).strip()


# --- BR-01 ---------------------------------------------------------------
def normalise_agent_id(value) -> str:
    """BR-01: trim and upper-case."""
    return _s(value).upper()


def normalise_email(value) -> str:
    """BR-01: trim and lower-case."""
    return _s(value).lower()


# --- BR-02 ---------------------------------------------------------------
def parse_exported_at(value) -> datetime:
    """Parse the export timestamp to an aware UTC datetime. Unparseable sorts oldest."""
    text = _s(value)
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def deduplicate(rows: list[dict]) -> tuple[list[dict], int]:
    """BR-02: one row per normalised agent_id.

    Keep the latest exported_at; on a tie keep the row that appears later in the file.
    Returns (kept rows in first-seen id order, number of rows removed).
    """
    winners: dict[str, tuple[datetime, dict]] = {}
    for row in rows:
        key = normalise_agent_id(row.get("agent_id"))
        stamp = parse_exported_at(row.get("exported_at"))
        current = winners.get(key)
        if current is None or stamp >= current[0]:  # >= so a later row wins ties
            winners[key] = (stamp, row)
    kept = [row for _, row in winners.values()]
    return kept, len(rows) - len(kept)


# --- BR-03, BR-04 ----------------------------------------------------------
def parse_date(value, field_name: str, as_of: date) -> tuple[Optional[date], list[str]]:
    """BR-03 and BR-04.

    Invalid format or impossible date -> (None, INVALID_DATE:<field>).
    A valid date after as_of -> (None, FUTURE_DATE:<field>).
    The invalid check runs first. Blank is not an issue.
    """
    text = _s(value)
    if text == "":
        return None, []
    parsed = parse_valid_date(text)
    if parsed is None:
        return None, [f"INVALID_DATE:{field_name}"]
    if parsed > as_of:
        return None, [f"FUTURE_DATE:{field_name}"]
    return parsed, []


def parse_valid_date(text: str) -> Optional[date]:
    m = _DATE_RE.fullmatch(text)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    m = _DATETIME_RE.fullmatch(text)
    if not m:
        return None
    try:
        dt = datetime(
            int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]), int(m[6] or 0)
        )
    except ValueError:
        return None
    zone = m[7]
    if zone and zone != "Z":
        hours, minutes = int(zone[1:3]), int(zone[4:6])
        if hours > 23 or minutes > 59:
            return None
        offset = timedelta(hours=hours, minutes=minutes)
        dt = dt - offset if zone[0] == "+" else dt + offset  # convert local time to UTC
    return dt.date()


# --- BR-05 ---------------------------------------------------------------
def parse_bool(value, field_name: str) -> tuple[bool, list[str]]:
    """BR-05: yes/no. Anything else is INVALID_BOOLEAN and treated as yes."""
    text = _s(value).lower()
    if text in cfg.TRUE_VALUES:
        return True, []
    if text in cfg.FALSE_VALUES:
        return False, []
    return cfg.BOOLEAN_FALLBACK, [f"INVALID_BOOLEAN:{field_name}"]


# --- BR-06, BR-07 ----------------------------------------------------------
def normalise_label(value) -> str:
    """Trim, lower-case, turn '-' and '_' into spaces, collapse repeated spaces."""
    text = _s(value).lower().replace("-", " ").replace("_", " ")
    return re.sub(r"\s+", " ", text).strip()


def clean_sensitivity(value) -> tuple[str, list[str]]:
    """BR-06."""
    label = cfg.SENSITIVITY_LABELS.get(normalise_label(value))
    if label is None:
        return cfg.SENSITIVITY_FALLBACK, ["INVALID_SENSITIVITY"]
    return label, []


def clean_authentication(value) -> tuple[str, list[str]]:
    """BR-07."""
    label = cfg.AUTHENTICATION_LABELS.get(normalise_label(value))
    if label is None:
        return cfg.AUTHENTICATION_FALLBACK, ["INVALID_AUTHENTICATION"]
    return label, []


# --- BR-08 ---------------------------------------------------------------
def clean_credits(value) -> tuple[int, list[str]]:
    """BR-08: digits only. Anything else is INVALID_CREDITS and 0."""
    text = _s(value)
    if _DIGITS_RE.fullmatch(text):
        return int(text), []
    return 0, ["INVALID_CREDITS"]


# --- BR-09 ---------------------------------------------------------------
def build_connector_catalog(connector_rows: list[dict]) -> dict[str, tuple[str, str]]:
    """Map lower-cased connector name -> (catalog name, risk tier)."""
    catalog = {}
    for row in connector_rows:
        name = _s(row.get("connector_name"))
        if name:
            catalog[name.lower()] = (name, _s(row.get("risk_tier")))
    return catalog


def clean_connectors(value, catalog: dict[str, tuple[str, str]]) -> tuple[list[str], str, list[str]]:
    """BR-09: split on ';', trim, drop blanks and repeats, match to the catalog.

    Returns (connector names, highest tier, issue codes). Unknown connectors count as High.
    """
    names, issues, seen = [], [], set()
    highest = "None"
    for part in _s(value).split(";"):
        part = part.strip()
        key = part.lower()
        if not part or key in seen:
            continue
        seen.add(key)
        if key in catalog:
            name, tier = catalog[key]
        else:
            name, tier = part, cfg.UNKNOWN_CONNECTOR_TIER
            issues.append("UNKNOWN_CONNECTOR")
        names.append(name)
        if cfg.CONNECTOR_TIER_RANK.get(tier, 0) > cfg.CONNECTOR_TIER_RANK[highest]:
            highest = tier
    return names, highest, issues


# --- whole row -------------------------------------------------------------
def clean_agent_row(raw: dict, catalog: dict, as_of: date) -> Agent:
    """Apply BR-01 and BR-03 to BR-09 to one (already de-duplicated) row."""
    issues: list[str] = []

    def collect(result):
        value, found = result[0], result[-1]
        issues.extend(found)
        return value

    created = collect(parse_date(raw.get("created_date"), "created_date", as_of))
    modified = collect(parse_date(raw.get("last_modified_date"), "last_modified_date", as_of))
    used = collect(parse_date(raw.get("last_used_date"), "last_used_date", as_of))
    sensitivity = collect(clean_sensitivity(raw.get("sensitivity_label")))
    external = collect(parse_bool(raw.get("external_sharing"), "external_sharing"))
    auth = collect(clean_authentication(raw.get("authentication")))
    write = collect(parse_bool(raw.get("write_actions"), "write_actions"))
    sources, tier, conn_issues = clean_connectors(raw.get("data_sources"), catalog)
    issues.extend(conn_issues)
    credits = collect(clean_credits(raw.get("allocated_credits")))

    return Agent(
        agent_id=normalise_agent_id(raw.get("agent_id")),
        agent_name=_s(raw.get("agent_name")),
        description=_s(raw.get("description")) or None,
        owner_email=normalise_email(raw.get("owner_email")) or None,
        environment=_s(raw.get("environment")),
        created_date=created,
        last_modified_date=modified,
        last_used_date=used,
        sensitivity_label=sensitivity,
        external_sharing=external,
        authentication=auth,
        write_actions=write,
        data_sources=sources,
        highest_connector_tier=tier,
        allocated_credits=credits,
        exported_at=parse_exported_at(raw.get("exported_at")),
        issues=issues,
    )


def clean_agents(raw_rows: list[dict], connector_rows: list[dict], as_of: date):
    """BR-01 to BR-09 for a whole file. Returns (agents, duplicate_rows_removed).

    Duplicates are removed first, so discarded rows produce no issues.
    """
    kept, removed = deduplicate(raw_rows)
    catalog = build_connector_catalog(connector_rows)
    return [clean_agent_row(r, catalog, as_of) for r in kept], removed

