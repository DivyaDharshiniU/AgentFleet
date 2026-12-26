from datetime import date
from decimal import Decimal

from app.settings import get_settings


def test_settings_defaults(monkeypatch):
    for k in ("AS_OF_DATE", "CREDIT_PRICE_USD", "GOVERNANCE_MAILBOX"):
        monkeypatch.delenv(k, raising=False)
    s = get_settings()
    assert s.as_of_date == date(2026, 12, 15)
    assert s.credit_price_usd == Decimal("0.01")
    assert s.governance_mailbox == "ai-governance@kestrelridge.example"


def test_settings_env_overrides(monkeypatch):
    monkeypatch.setenv("AS_OF_DATE", "2027-01-02")
    monkeypatch.setenv("CREDIT_PRICE_USD", "0.05")
    monkeypatch.setenv("GOVERNANCE_MAILBOX", "Gov@Example.com")
    s = get_settings()
    assert s.as_of_date == date(2027, 1, 2)
    assert s.credit_price_usd == Decimal("0.05")
    assert s.governance_mailbox == "gov@example.com"
