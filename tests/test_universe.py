from io import StringIO

import pandas as pd
import pytest

from atlas.universe import compare_membership_snapshots, normalise_constituent_snapshot


def source_frame():
    return pd.DataFrame({
        "Company Name": ["Alpha Limited", "Beta Limited"],
        "Industry": ["Technology", "Banks"],
        "Symbol": ["alpha", "BETA"],
        "Series": ["EQ", "EQ"],
        "ISIN Code": ["INE000A01011", "INE000B01012"],
    })


def normalise(frame=None):
    return normalise_constituent_snapshot(
        source_frame() if frame is None else frame,
        snapshot_date="2026-12-01",
        source_url="https://example.com/nifty500.csv",
        retrieved_at="2026-12-02T10:00:00+05:30",
        expected_count=2,
    )


def test_normalises_source_columns_and_preserves_provenance():
    result = normalise()
    assert result.symbol.tolist() == ["ALPHA", "BETA"]
    assert result.company_name.tolist() == ["Alpha Limited", "Beta Limited"]
    assert result["isin"].tolist() == ["INE000A01011", "INE000B01012"]
    assert result.index_code.eq("NIFTY500").all()
    assert result.source_url.eq("https://example.com/nifty500.csv").all()
    assert result.retrieved_at.dt.tz is not None
    assert result.snapshot_id.nunique() == 1


def test_snapshot_hash_is_deterministic():
    assert normalise().snapshot_id.iloc[0] == normalise().snapshot_id.iloc[0]


def test_rejects_wrong_constituent_count():
    with pytest.raises(ValueError, match="Expected 500"):
        normalise_constituent_snapshot(
            source_frame(), snapshot_date="2026-12-01",
            source_url="https://example.com/nifty500.csv",
            retrieved_at="2026-12-02T10:00:00+05:30",
            expected_count=500,
        )


def test_observed_count_is_accepted_by_default():
    result = normalise_constituent_snapshot(
        source_frame(), snapshot_date="2026-12-01",
        source_url="https://example.com/nifty500.csv",
        retrieved_at="2026-12-02T10:00:00+05:30",
    )
    assert len(result) == 2


def test_rejects_duplicate_symbols_case_insensitively():
    frame = source_frame()
    frame.loc[1, "Symbol"] = "ALPHA"
    with pytest.raises(ValueError, match="Duplicate constituent symbols"):
        normalise(frame)


def test_rejects_blank_symbol_or_company():
    frame = source_frame()
    frame.loc[0, "Company Name"] = " "
    with pytest.raises(ValueError, match="blank symbols or company"):
        normalise(frame)


def test_rejects_malformed_isin():
    frame = source_frame()
    frame.loc[0, "ISIN Code"] = "NOT-AN-ISIN"
    with pytest.raises(ValueError, match="malformed ISIN"):
        normalise(frame)


def test_rejects_missing_provenance():
    with pytest.raises(ValueError, match="source_url"):
        normalise_constituent_snapshot(
            source_frame(), snapshot_date="2026-12-01",
            source_url="", retrieved_at="2026-12-02T10:00:00+05:30",
            expected_count=2,
        )


def test_rejects_naive_retrieval_timestamp():
    with pytest.raises(ValueError, match="timezone"):
        normalise_constituent_snapshot(
            source_frame(), snapshot_date="2026-12-01",
            source_url="https://example.com/nifty500.csv",
            retrieved_at="2026-12-02T10:00:00", expected_count=2,
        )


def test_membership_diff_identifies_additions_and_removals():
    previous = normalise()
    current_frame = source_frame()
    current_frame.loc[1, "Symbol"] = "GAMMA"
    current_frame.loc[1, "Company Name"] = "Gamma Limited"
    current_frame.loc[1, "ISIN Code"] = "INE000C01013"
    current = normalise(current_frame)
    current["effective_from"] = pd.Timestamp("2027-06-01")
    diff = compare_membership_snapshots(previous, current)
    assert diff.to_dict("records") == [
        {"symbol": "GAMMA", "event": "ADDED", "effective_date": pd.Timestamp("2027-06-01")},
        {"symbol": "BETA", "event": "REMOVED", "effective_date": pd.Timestamp("2027-06-01")},
    ]


def test_membership_diff_requires_later_snapshot():
    previous = normalise()
    current = normalise()
    with pytest.raises(ValueError, match="later than previous"):
        compare_membership_snapshots(previous, current)


def test_csv_stream_is_supported():
    result = normalise(StringIO(source_frame().to_csv(index=False)))
    assert len(result) == 2
