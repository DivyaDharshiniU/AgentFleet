"""All tunable numbers and label lists for the rules engine.

Changing a rule should be a one-line edit here. No DB or web imports.
"""

# --- BR-13 inactivity ladder: (minimum days inactive, stage), checked from highest down.
STAGE_THRESHOLDS = [
    (90, "Retire"),
    (37, "Disable"),
    (34, "Warn"),
    (30, "Notify"),
    (0, "Active"),
]
STAGES = ["Active", "Notify", "Warn", "Disable", "Retire", "Exempt", "Data issue"]
STAGES_WITH_NOTICES = ["Notify", "Warn", "Disable", "Retire"]  # BR-18
STAGES_EXEMPTABLE = ["Notify", "Warn", "Disable", "Retire"]  # BR-14
STAGES_RECLAIMABLE = ["Disable", "Retire"]  # BR-22
DATA_ISSUE_STAGE = "Data issue"
EXEMPT_STAGE = "Exempt"

# --- BR-15 risk points
SENSITIVITY_POINTS = {
    "Public": 0,
    "Internal": 10,
    "Confidential": 25,
    "Highly Confidential": 40,
}
EXTERNAL_SHARING_POINTS = 20
AUTHENTICATION_POINTS = {"SSO": 0, "Service Account": 5, "None": 15}
WRITE_ACTIONS_POINTS = 10
CONNECTOR_TIER_POINTS = {"None": 0, "Low": 0, "Medium": 5, "High": 10}
ORPHANED_POINTS = 15
BLANK_DESCRIPTION_POINTS = 5

# --- BR-16 score cap and bands: (minimum score, band), checked from highest down.
MAX_RISK_SCORE = 100
RISK_BANDS = [
    (75, "Critical"),
    (50, "High"),
    (25, "Medium"),
    (0, "Low"),
]
BAND_ORDER = ["Critical", "High", "Medium", "Low"]  # BR-20 sort order

# --- BR-19 review queue
QUEUE_BANDS = ["High", "Critical"]
QUEUE_STAGES = ["Disable", "Retire", "Data issue"]

# --- BR-18 who is notified, per stage
NOTIFY_OWNER_STAGES = ["Notify", "Warn", "Disable", "Retire"]
NOTIFY_MANAGER_STAGES = ["Warn", "Disable", "Retire"]
NOTIFY_MAILBOX_STAGES = ["Disable", "Retire"]

# --- Accepted label values (BR-06, BR-07), keyed by normalised form.
SENSITIVITY_LABELS = {
    "public": "Public",
    "internal": "Internal",
    "confidential": "Confidential",
    "highly confidential": "Highly Confidential",
}
SENSITIVITY_FALLBACK = "Highly Confidential"
AUTHENTICATION_LABELS = {
    "sso": "SSO",
    "service account": "Service Account",
    "none": "None",
}
AUTHENTICATION_FALLBACK = "None"

# --- BR-05 booleans
TRUE_VALUES = {"y", "yes", "true", "1"}
FALSE_VALUES = {"n", "no", "false", "0"}
BOOLEAN_FALLBACK = True  # riskier value

# --- BR-09 connectors
UNKNOWN_CONNECTOR_TIER = "High"
CONNECTOR_TIER_RANK = {"None": 0, "Low": 1, "Medium": 2, "High": 3}

# --- BR-10 owner statuses
REACHABLE_EMPLOYMENT_STATUSES = ["Active", "On Leave"]
TERMINATED_STATUS = "Terminated"

# --- BR-21 reviewer decisions
DECISIONS = ["Keep", "Disable", "Retire"]
MIN_KEEP_NOTE_LENGTH = 10

# --- BR-22 / BR-24 money and rounding
MONEY_DECIMAL_PLACES = 2
REVIEW_QUEUE_TOP_N = 10
