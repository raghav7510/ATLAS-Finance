import pandas as pd
import pytest

from atlas.auth import authenticated_subject
from atlas.ledger import LedgerError
from atlas.portfolio_store import (
    PortfolioStoreError,
    _validate_identity,
    persist_ledger_import,
    transaction_fingerprint,
)


def test_transaction_fingerprint_is_stable_and_normalised():
    row = {
        "date": pd.Timestamp("2026-12-22"),
        "action": "BUY",
        "symbol": " infy ",
        "quantity": 10,
        "price": 1500,
        "fees": 5,
        "taxes": 0,
        "amount": None,
    }
    normalised = {**row, "symbol": "INFY", "action": "BUY"}
    assert transaction_fingerprint(row) == transaction_fingerprint(normalised)


def test_private_store_requires_authenticated_subject_and_database_url():
    with pytest.raises(PortfolioStoreError, match="authenticated OIDC subject"):
        _validate_identity("", "postgresql://unused")
    with pytest.raises(PortfolioStoreError, match="ATLAS_APP_DATABASE_URL"):
        _validate_identity("oidc-subject-123", None)


def test_private_store_rejects_malformed_file_hash_before_database_access():
    frame = pd.DataFrame([{
        "date": "2026-12-22", "action": "DEPOSIT", "symbol": "",
        "quantity": None, "price": None, "fees": 0, "taxes": 0, "amount": 1000,
    }])
    with pytest.raises(PortfolioStoreError, match="SHA-256"):
        persist_ledger_import(
            frame, user_id="oidc-subject-123", account_name="Broker account",
            broker_name="Broker", file_sha256="bad", database_url="postgresql://unused",
        )


def test_persist_rejects_invalid_ledger_before_database_access():
    frame = pd.DataFrame([{
        "date": "not-a-date", "action": "BUY", "symbol": "INFY",
        "quantity": 1, "price": 100, "fees": 0, "taxes": 0, "amount": None,
    }])
    with pytest.raises(LedgerError, match="invalid transaction dates"):
        persist_ledger_import(
            frame, user_id="oidc-subject-123", account_name="Broker account",
            broker_name="Broker", file_sha256="a" * 64, database_url="postgresql://unused",
        )


def test_auth_subject_requires_completed_login():
    assert authenticated_subject(None) is None
    assert authenticated_subject({"is_logged_in": False, "sub": "x"}) is None


class User:
    is_logged_in = True
    sub = "provider|stable-user-subject"


def test_auth_subject_uses_oidc_subject_not_display_name():
    assert authenticated_subject(User()) == "provider|stable-user-subject"


class MissingSubject:
    is_logged_in = True
    sub = ""


def test_auth_rejects_logged_in_user_without_stable_subject():
    with pytest.raises(RuntimeError, match="stable subject"):
        authenticated_subject(MissingSubject())

def test_auth_configuration_reads_environment_override(monkeypatch):
    from atlas.auth import authentication_required, get_setting

    monkeypatch.setenv("ATLAS_REQUIRE_AUTH", "true")
    assert get_setting("ATLAS_REQUIRE_AUTH") == "true"
    assert authentication_required() is True


def test_auth_configuration_defaults_to_development_mode(monkeypatch):
    from atlas.auth import authentication_required

    monkeypatch.delenv("ATLAS_REQUIRE_AUTH", raising=False)
    assert authentication_required() is False
