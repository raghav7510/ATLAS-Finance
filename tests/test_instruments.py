from io import StringIO

import pandas as pd
import pytest

from atlas.instruments import normalise_security_master, reconcile_constituents


def source_frame():
    return pd.DataFrame({
        "SYMBOL": ["ALPHA", "BETA", "GAMMA"],
        "NAME OF COMPANY": ["Alpha Ltd", "Beta Ltd", "Gamma Ltd"],
        " SERIES ": ["EQ", "BE", "EQ"],
        "ISIN NUMBER": ["INE000A01011", "INE000B01012", "INE000C01013"],
        "Security Code": ["1001", "1002", "1003"],
    })


def normalise(frame=None):
    return normalise_security_master(
        source_frame() if frame is None else frame,
        source_name="Test exchange master",
        source_url="https://example.com/security-master.csv",
        retrieved_at="2026-12-20T10:00:00+05:30",
    )


def test_normalises_exchange_master_and_builds_canonical_ids():
    result = normalise()
    assert result.symbol.tolist() == ["ALPHA", "BETA", "GAMMA"]
    assert result.exchange.eq("NSE").all()
    assert result.instrument_id.tolist() == [
        "NSE:INE000A01011", "NSE:INE000B01012", "NSE:INE000C01013"
    ]
    assert result.retrieved_at.dt.tz is not None
    assert result.source_hash.nunique() == 1


def test_accepts_csv_stream():
    result = normalise(StringIO(source_frame().to_csv(index=False)))
    assert len(result) == 3


def test_rejects_missing_identity_columns():
    with pytest.raises(ValueError, match="missing required fields"):
        normalise(pd.DataFrame({"Symbol": ["ALPHA"], "ISIN": ["INE000A01011"]}))


def test_rejects_blank_identity_values():
    frame = source_frame()
    frame.loc[0, "SERIES"] = " "
    with pytest.raises(ValueError, match="blank symbol, series or ISIN"):
        normalise(frame)


def test_rejects_malformed_isin():
    frame = source_frame()
    frame.loc[0, "ISIN NUMBER"] = "BAD"
    with pytest.raises(ValueError, match="malformed ISIN"):
        normalise(frame)


def test_rejects_duplicate_symbol_series():
    frame = source_frame()
    frame.loc[1, "SYMBOL"] = "ALPHA"
    frame.loc[1, " SERIES "] = "EQ"
    with pytest.raises(ValueError, match="duplicate exchange symbol/series"):
        normalise(frame)


def test_requires_timezone_aware_retrieval_timestamp():
    with pytest.raises(ValueError, match="timezone"):
        normalise_security_master(
            source_frame(), source_name="Test",
            source_url="https://example.com/master.csv",
            retrieved_at="2026-12-20T10:00:00",
        )


def test_reconciles_by_isin_then_symbol_and_series():
    master = normalise()
    members = pd.DataFrame({
        "symbol": ["ALPHA", "BETA", "MISSING"],
        "isin": ["INE000A01011", "UNKNOWN", pd.NA],
        "series": ["EQ", "BE", "EQ"],
    })
    result = reconcile_constituents(members, master)
    assert result.match_status.tolist() == ["matched", "matched", "unresolved"]
    assert result.match_method.tolist() == ["isin", "symbol_series", "unresolved"]
    assert result.instrument_id.iloc[0] == "NSE:INE000A01011"
    assert result.instrument_id.iloc[1] == "NSE:INE000B01012"


def test_ambiguous_isin_is_not_silently_resolved():
    master = normalise()
    duplicate = master.iloc[[0]].copy()
    duplicate["instrument_id"] = "NSE:OTHER"
    master = pd.concat([master, duplicate], ignore_index=True)
    members = pd.DataFrame({
        "symbol": ["ALPHA"], "isin": ["INE000A01011"], "series": ["EQ"]
    })
    result = reconcile_constituents(members, master)
    assert result.match_status.tolist() == ["ambiguous"]
    assert pd.isna(result.instrument_id.iloc[0])


def test_exchange_filter_prevents_cross_exchange_match():
    master = normalise()
    master.loc[:, "exchange"] = "BSE"
    members = pd.DataFrame({
        "symbol": ["ALPHA"], "isin": ["INE000A01011"], "series": ["EQ"]
    })
    result = reconcile_constituents(members, master, exchange="NSE")
    assert result.match_status.tolist() == ["unresolved"]


def test_does_not_fallback_when_supplied_isin_conflicts_with_symbol():
    master = normalise()
    members = pd.DataFrame({
        "symbol": ["ALPHA"], "isin": ["INE000B01012"], "series": ["EQ"]
    })
    result = reconcile_constituents(members, master)
    assert result.match_status.tolist() == ["unresolved"]
    assert pd.isna(result.instrument_id.iloc[0])


def test_symbol_series_fallback_only_when_isin_is_missing():
    master = normalise()
    members = pd.DataFrame({
        "symbol": ["BETA"], "isin": [pd.NA], "series": ["BE"]
    })
    result = reconcile_constituents(members, master)
    assert result.match_status.tolist() == ["matched"]
    assert result.match_method.tolist() == ["symbol_series"]
