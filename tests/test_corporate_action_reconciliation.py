import pandas as pd
import pytest

from atlas.corporate_action_reconciliation import (
    CorporateActionReconciliationError,
    reconcile_corporate_action_events,
)


ISIN = "INE009A01021"


def exchange_rows(rows):
    return pd.DataFrame(rows, columns=[
        "isin", "ex_date", "event_type", "value", "source_url",
        "source_record_id", "raw_description",
    ])


def provider_rows(rows):
    return pd.DataFrame(rows, columns=[
        "symbol", "date", "event_type", "value", "provider", "retrieved_at",
    ])


def test_exact_dividend_and_split_events_match_on_isin_date_and_type():
    exchange = exchange_rows([
        [ISIN, "2026-06-10", "dividend", 5.0, "https://nse.example/action/1", "1", "Dividend Rs 5"],
        [ISIN, "2026-07-10", "stock_split", 2.0, "https://nse.example/action/2", "2", "Split 2:1"],
    ])
    provider = provider_rows([
        ["ALPHA", "2026-06-10", "dividend", 5.0, "yfinance", "2026-12-22T10:00:00+05:30"],
        ["ALPHA", "2026-07-10", "stock_split", 2.0, "yfinance", "2026-12-22T10:00:00+05:30"],
    ])

    result = reconcile_corporate_action_events(exchange, provider, {"ALPHA": ISIN})

    assert result["status"].tolist() == ["matched", "matched"]
    assert result["isin"].tolist() == [ISIN, ISIN]


def test_historical_isin_change_bridges_only_on_exact_exchange_symbol_date_and_type():
    old_isin = "INE323A01026"
    current_isin = "INE323A01034"
    exchange = exchange_rows([
        [old_isin, "2026-12-23", "stock_split", 5.0, "nse-url", "event-1", "Face value 10 to 2"],
    ])
    exchange["symbol"] = ["BOSCHLTD"]
    provider = provider_rows([
        ["BOSCHLTD", "2026-12-23", "stock_split", 5.0, "yfinance", "retrieved"],
    ])

    result = reconcile_corporate_action_events(
        exchange, provider, {"BOSCHLTD": current_isin}
    )

    assert result.iloc[0]["isin"] == old_isin
    assert result.iloc[0]["status"] == "matched"
    assert result.iloc[0]["identity_match_method"] == "exact_exchange_symbol_date_event_type_bridge"


def test_dividend_tolerance_is_rupees_per_share():
    exchange = exchange_rows([
        [ISIN, "2026-06-10", "dividend", 5.0, "url", "1", "Dividend Rs 5"],
    ])
    provider = provider_rows([
        ["ALPHA", "2026-06-10", "dividend", 5.005, "yfinance", "retrieved"],
    ])

    result = reconcile_corporate_action_events(exchange, provider, {"ALPHA": ISIN})
    assert result.iloc[0]["status"] == "matched"


def test_same_date_wrong_amount_is_value_mismatch():
    exchange = exchange_rows([
        [ISIN, "2026-06-10", "dividend", 5.0, "url", "1", "Dividend Rs 5"],
    ])
    provider = provider_rows([
        ["ALPHA", "2026-06-10", "dividend", 6.0, "yfinance", "retrieved"],
    ])

    result = reconcile_corporate_action_events(exchange, provider, {"ALPHA": ISIN})
    assert result.iloc[0]["status"] == "value_mismatch"
    assert result.iloc[0]["difference"] == 1.0


def test_events_missing_on_one_side_are_not_called_matched():
    exchange = exchange_rows([
        [ISIN, "2026-06-10", "dividend", 5.0, "url", "1", "Dividend Rs 5"],
    ])
    provider = provider_rows([
        ["ALPHA", "2026-06-11", "dividend", 5.0, "yfinance", "retrieved"],
    ])

    result = reconcile_corporate_action_events(exchange, provider, {"ALPHA": ISIN})
    assert set(result["status"]) == {"exchange_only", "provider_only"}


def test_unmapped_provider_symbol_is_unverified_identity_not_provider_only():
    exchange = exchange_rows([])
    provider = provider_rows([
        ["UNKNOWN", "2026-06-10", "dividend", 5.0, "yfinance", "retrieved"],
    ])

    result = reconcile_corporate_action_events(exchange, provider, {})
    assert result.iloc[0]["status"] == "unverified_identity"
    assert pd.isna(result.iloc[0]["isin"])


def test_duplicate_exchange_records_are_ambiguous():
    exchange = exchange_rows([
        [ISIN, "2026-06-10", "dividend", 5.0, "url", "1", "Dividend Rs 5"],
        [ISIN, "2026-06-10", "dividend", 5.0, "url", "2", "Revised dividend Rs 5"],
    ])
    provider = provider_rows([
        ["ALPHA", "2026-06-10", "dividend", 5.0, "yfinance", "retrieved"],
    ])

    result = reconcile_corporate_action_events(exchange, provider, {"ALPHA": ISIN})
    assert result.iloc[0]["status"] == "ambiguous_exchange"


def test_bonus_and_consolidation_ratios_are_reconciled_explicitly():
    exchange = exchange_rows([
        [ISIN, "2026-12-24", "bonus_issue", 2.0, "url", "1", "Bonus 2:1"],
        [ISIN, "2026-12-25", "share_consolidation", 0.2, "url", "2", "Consolidation 5:1"],
    ])
    provider = provider_rows([
        ["ALPHA", "2026-12-24", "bonus", 2.0, "dalalos", "retrieved"],
        ["ALPHA", "2026-12-25", "consolidation", 0.2, "dalalos", "retrieved"],
    ])
    result = reconcile_corporate_action_events(exchange, provider, {"ALPHA": ISIN})
    assert result["event_type"].tolist() == ["bonus_issue", "share_consolidation"]
    assert result["status"].tolist() == ["matched", "matched"]


def test_unknown_event_types_are_not_silently_mapped_to_supported_events():
    exchange = exchange_rows([
        [ISIN, "2026-06-10", "unclassified_event", 1.0, "url", "1", "Unclassified action"],
    ])
    provider = provider_rows([
        ["ALPHA", "2026-06-10", "stock_split", 2.0, "yfinance", "retrieved"],
    ])

    result = reconcile_corporate_action_events(exchange, provider, {"ALPHA": ISIN})
    assert result.iloc[0]["status"] == "provider_only"


def test_invalid_isin_and_invalid_numeric_values_fail_closed():
    exchange = exchange_rows([
        ["NOT-AN-ISIN", "2026-06-10", "dividend", 5.0, "url", "1", "Dividend Rs 5"],
    ])
    with pytest.raises(CorporateActionReconciliationError, match="Invalid or missing ISIN"):
        reconcile_corporate_action_events(exchange, provider_rows([]), {})

    exchange = exchange_rows([
        [ISIN, "2026-06-10", "dividend", float("nan"), "url", "1", "Dividend Rs 5"],
    ])
    with pytest.raises(CorporateActionReconciliationError, match="greater than zero"):
        reconcile_corporate_action_events(exchange, provider_rows([]), {})


def test_provider_only_bonus_is_reported_instead_of_silently_dropped():
    exchange = exchange_rows([
        [ISIN, "2026-12-23", "stock_split", 5.0, "url", "split", "Face value 10 to 2"],
    ])
    provider = provider_rows([
        ["ALPHA", "2026-12-23", "split", 5.0, "dalalos", "retrieved"],
        ["ALPHA", "2026-12-23", "bonus", 3.0, "dalalos", "retrieved"],
    ])
    result = reconcile_corporate_action_events(exchange, provider, {"ALPHA": ISIN})
    bonus = result.loc[result["event_type"].eq("bonus_issue")].iloc[0]
    assert bonus["status"] == "provider_only"
    assert bonus["provider_value"] == pytest.approx(3.0)
