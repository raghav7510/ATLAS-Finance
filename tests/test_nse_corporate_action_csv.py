import pandas as pd
import pytest

from atlas.nse_corporate_action_csv import (
    NSECorporateActionImportError,
    normalise_nse_corporate_actions,
)


ISIN = "INE002A01018"


def universe():
    return pd.DataFrame([
        {"symbol": "ALPHA", "series": "EQ", "isin": ISIN, "match_status": "matched"},
        {"symbol": "BETA", "series": "EQ", "isin": "INE040A01034", "match_status": "matched"},
    ])


def test_parses_explicit_dividend_and_face_value_split_and_preserves_source():
    source = pd.DataFrame([
        {
            "SYMBOL": "ALPHA", "COMPANY NAME": "Alpha Ltd", "SERIES": "EQ",
            "PURPOSE": "Dividend - Rs 10 Per Share", "FACE VALUE": "10",
            "EX-DATE": "10-Jul-2026", "RECORD DATE": "10-Jul-2026",
        },
        {
            "SYMBOL": "ALPHA", "COMPANY NAME": "Alpha Ltd", "SERIES": "EQ",
            "PURPOSE": "Face Value Split (Sub-Division) - From Rs10/- Per Share To Rs 5/- Per Share",
            "FACE VALUE": "5", "EX-DATE": "20-Jul-2026", "RECORD DATE": "20-Jul-2026",
        },
    ])

    events, review = normalise_nse_corporate_actions(
        source, universe(), source_url="https://www.nseindia.com/export.csv",
        retrieved_at="2026-07-21T10:00:00+05:30",
    )

    assert review.empty
    assert events[["event_type", "value"]].to_dict("records") == [
        {"event_type": "dividend", "value": 10.0},
        {"event_type": "stock_split", "value": 2.0},
    ]
    assert events.iloc[0]["isin"] == ISIN
    assert events.iloc[0]["source_url"] == "https://www.nseindia.com/export.csv"
    assert events.iloc[0]["raw_description"] == "Dividend - Rs 10 Per Share"
    assert events.iloc[0]["source_record_id"].startswith("NSE-CA-")


def test_bonus_ratio_is_not_misclassified_as_stock_split():
    source = pd.DataFrame([{
        "SYMBOL": "ALPHA", "SERIES": "EQ", "PURPOSE": "Bonus 2:1",
        "EX-DATE": "10-Jul-2026",
    }])

    events, review = normalise_nse_corporate_actions(source, universe())
    assert events.empty
    assert review.iloc[0]["review_reason"] == "unsupported_or_ambiguous_purpose"


def test_unresolved_and_ambiguous_identities_go_to_review():
    source = pd.DataFrame([
        {"SYMBOL": "UNKNOWN", "SERIES": "EQ", "PURPOSE": "Dividend - Rs 2 Per Share", "EX-DATE": "10-Jul-2026"},
        {"SYMBOL": "ALPHA", "SERIES": "EQ", "PURPOSE": "Dividend - Rs 2 Per Share", "EX-DATE": "10-Jul-2026"},
    ])
    snapshot = pd.concat([
        universe(),
        pd.DataFrame([{"symbol": "ALPHA", "series": "EQ", "isin": "INE111A01011", "match_status": "matched"}]),
    ], ignore_index=True)

    events, review = normalise_nse_corporate_actions(source, snapshot)
    assert events.empty
    assert set(review["review_reason"]) == {"unresolved_identity", "ambiguous_identity"}


def test_invalid_date_and_missing_required_fields_fail_to_review_or_error():
    source = pd.DataFrame([{
        "SYMBOL": "ALPHA", "SERIES": "EQ",
        "PURPOSE": "Dividend - Rs 2 Per Share", "EX-DATE": "-",
    }])
    events, review = normalise_nse_corporate_actions(source, universe())
    assert events.empty
    assert review.iloc[0]["review_reason"] == "invalid_or_missing_ex_date"

    with pytest.raises(NSECorporateActionImportError, match="missing required columns"):
        normalise_nse_corporate_actions(pd.DataFrame([{"SYMBOL": "ALPHA"}]), universe())


def test_symbol_mapping_does_not_use_company_name():
    source = pd.DataFrame([{
        "SYMBOL": "UNKNOWN", "COMPANY NAME": "Alpha Ltd", "SERIES": "EQ",
        "PURPOSE": "Dividend - Rs 2 Per Share", "EX-DATE": "10-Jul-2026",
    }])
    events, review = normalise_nse_corporate_actions(source, universe())
    assert events.empty
    assert review.iloc[0]["review_reason"] == "unresolved_identity"


def test_reads_csv_file_like():
    from io import StringIO

    csv = StringIO(
        "SYMBOL,SERIES,PURPOSE,EX-DATE\n"
        "ALPHA,EQ,Dividend - Rs 2 Per Share,10-Jul-2026\n"
    )
    events, review = normalise_nse_corporate_actions(csv, universe())
    assert len(events) == 1
    assert review.empty
