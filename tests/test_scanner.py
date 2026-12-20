import numpy as np
import pandas as pd
import pytest

from atlas.scanner import scan_technical_universe


def history(rows=260, trend="up"):
    index = pd.bdate_range("2025-01-01", periods=rows)
    if trend == "up":
        close = np.linspace(80, 160, rows) + np.sin(np.arange(rows) / 5)
    else:
        close = np.linspace(160, 80, rows) + np.sin(np.arange(rows) / 5)
    close = pd.Series(close, index=index)
    return pd.DataFrame({
        "Open": close - 0.4,
        "High": close + 1.5,
        "Low": close - 1.5,
        "Close": close,
        "Volume": np.full(rows, 100_000),
    }, index=index)


def test_scanner_classifies_long_term_uptrend_and_returns_audit_fields():
    results, diagnostics = scan_technical_universe({"ALPHA": history()})
    assert len(results) == 1
    assert results.iloc[0]["trend"] == "Bullish"
    assert results.iloc[0]["close"] > results.iloc[0]["sma_200"]
    assert results.iloc[0]["as_of"].startswith("2025-")
    assert diagnostics.iloc[0]["status"] == "scanned"


def test_scanner_reports_insufficient_history_instead_of_partial_sma200():
    results, diagnostics = scan_technical_universe({"SHORT": history(120)})
    assert results.empty
    assert diagnostics.iloc[0]["status"] == "insufficient_history"


def test_scanner_handles_invalid_symbol_history_without_aborting_universe():
    bad = pd.DataFrame({"Close": [1, 2]})
    results, diagnostics = scan_technical_universe({
        "GOOD": history(),
        "BAD": bad,
    })
    assert results["symbol"].tolist() == ["GOOD"]
    assert diagnostics.set_index("symbol").loc["BAD", "status"] == "invalid_history"


def test_scanner_rejects_invalid_volume_threshold():
    with pytest.raises(ValueError, match="volume_surge_multiple"):
        scan_technical_universe({"ALPHA": history()}, volume_surge_multiple=0)


def test_scanner_accepts_normalised_lowercase_provider_frame():
    frame = history().rename(columns=str.lower)
    results, _ = scan_technical_universe({"ALPHA": frame})
    assert len(results) == 1
