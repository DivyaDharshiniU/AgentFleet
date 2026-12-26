"""Environment-driven settings. The system clock is never used for business dates."""
import os
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

DEFAULT_AS_OF_DATE = "2026-12-15"
DEFAULT_CREDIT_PRICE_USD = "0.01"
DEFAULT_GOVERNANCE_MAILBOX = "ai-governance@kestrelridge.example"
DEFAULT_DATABASE_URL = "postgresql+psycopg://fleetwatch:fleetwatch@localhost:5432/fleetwatch"


@dataclass(frozen=True)
class Settings:
    as_of_date: date
    credit_price_usd: Decimal
    governance_mailbox: str
    database_url: str


def get_settings() -> Settings:
    """Read settings from the environment on each call, so tests can override them."""
    return Settings(
        as_of_date=date.fromisoformat(os.environ.get("AS_OF_DATE", DEFAULT_AS_OF_DATE)),
        credit_price_usd=Decimal(os.environ.get("CREDIT_PRICE_USD", DEFAULT_CREDIT_PRICE_USD)),
        governance_mailbox=os.environ.get("GOVERNANCE_MAILBOX", DEFAULT_GOVERNANCE_MAILBOX)
        .strip()
        .lower(),
        database_url=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
    )
