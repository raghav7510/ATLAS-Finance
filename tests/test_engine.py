from io import StringIO
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from atlas.engine import (
    load_holdings_csv,
    load_prices_csv,
    make_demo_holdings,
    make_demo_prices,
    monte_carlo_paths,
    portfolio_metrics,
    risk_metrics,
    run_backtest,
    validate_prices,
)


def test_demo_data_is_reproducible_and_valid():
    prices = make_demo_prices()
    assert len(prices) > 1000
    assert validate_prices(prices) == []
    assert prices["close"].gt(0).all()
    pd.testing.assert_frame_equal(prices, make_demo_prices())


def test_portfolio_metrics_are_finite_and_report_full_coverage():
    result = portfolio_metrics(make_demo_holdings(), make_demo_prices())
    assert result["market_value"] > 0
    assert result["cost_basis"] > 0
    assert result["price_coverage_pct"] == pytest.approx(100.0)
    assert result["pnl"] == pytest.approx(result["market_value"] - result["cost_basis"])
    assert result["largest_weight"] > 0
    assert len(result["equity_curve"]) > 100
    assert result["equity_curve"]["value"].iloc[-1] == pytest.approx(result["market_value"])


def test_missing_price_history_does_not_fabricate_full_portfolio_pnl():
    holdings = pd.DataFrame([["INFY", 10, 100.0], ["UNKNOWN", 10, 100.0]], columns=["symbol", "quantity", "avg_cost"])
    result = portfolio_metrics(holdings, make_demo_prices())
    assert result["price_coverage_pct"] == pytest.approx(50.0)
    assert result["unmatched_symbols"] == ["UNKNOWN"]
    assert np.isnan(result["market_value"])
    assert result["matched_market_value"] > 0
    assert np.isnan(result["pnl"])
    assert np.isnan(result["return_pct"])



def test_portfolio_returns_exclude_stale_filled_observations():
    holdings = pd.DataFrame(
        [["INFY", 1, 100.0], ["TCS", 1, 100.0]],
        columns=["symbol", "quantity", "avg_cost"],
    )
    prices = pd.DataFrame([
        ["2026-01-01", "INFY", 100.0],
        ["2026-01-01", "TCS", 100.0],
        ["2026-01-02", "TCS", 110.0],
        ["2026-01-03", "INFY", 110.0],
        ["2026-01-04", "INFY", 121.0],
        ["2026-01-04", "TCS", 121.0],
    ], columns=["date", "symbol", "close"])
    result = portfolio_metrics(holdings, prices)
    # Neither security has an adjacent-day return on the same date after the
    # other has a missing observation; do not bridge gaps as daily returns.
    assert result["equity_curve"].empty



def test_risk_metrics_use_matched_market_value_and_expose_coverage():
    holdings = pd.DataFrame([["INFY", 10, 100.0], ["UNKNOWN", 10, 100.0]], columns=["symbol", "quantity", "avg_cost"])
    result = risk_metrics(holdings, make_demo_prices())
    assert result["volatility"] >= 0
    assert result["var_95"] >= 0
    assert result["es_95"] >= 0
    assert result["price_coverage_pct"] == pytest.approx(50.0)
    assert result["matched_market_value"] > 0
    assert result["observations"] >= 30


def test_risk_metrics_reject_insufficient_history():
    prices = make_demo_prices()
    prices = prices.groupby("symbol", group_keys=False).tail(20)
    with pytest.raises(ValueError, match="30 complete daily"):
        risk_metrics(make_demo_holdings(), prices)


def test_monte_carlo_is_reproducible_and_uses_matched_value():
    holdings = pd.DataFrame([["INFY", 10, 100.0], ["UNKNOWN", 10, 100.0]], columns=["symbol", "quantity", "avg_cost"])
    result = monte_carlo_paths(holdings, make_demo_prices(), days=20, n_sims=200, seed=4)
    again = monte_carlo_paths(holdings, make_demo_prices(), days=20, n_sims=200, seed=4)
    assert result["paths"].shape == (21, 200)
    assert result["initial_matched_value"] > 0
    assert result["price_coverage_pct"] == pytest.approx(50.0)
    np.testing.assert_array_equal(result["paths"], again["paths"])


def test_backtest_returns_curve_and_rejects_short_history():
    prices = make_demo_prices()
    result = run_backtest(prices[prices.symbol == "INFY"], 15, 50)
    assert len(result["curve"]) > 100
    assert result["trades"] >= 0
    with pytest.raises(ValueError, match="At least"):
        run_backtest(prices[prices.symbol == "INFY"].head(10), 5, 10)


def test_backtest_rejects_multiple_symbols_and_invalid_windows():
    prices = make_demo_prices()
    with pytest.raises(ValueError, match="exactly one symbol"):
        run_backtest(prices, 15, 50)
    with pytest.raises(ValueError, match="smaller"):
        run_backtest(prices[prices.symbol == "INFY"], 50, 15)


def test_price_validation_reports_bad_rows_instead_of_silently_dropping():
    prices = make_demo_prices().head(60).copy()
    prices.loc[prices.index[0], "close"] = np.nan
    prices.loc[prices.index[1], "date"] = pd.NaT
    issues = validate_prices(prices)
    assert any("close prices" in issue.lower() for issue in issues)
    assert any("dates" in issue.lower() for issue in issues)


def test_load_prices_csv_rejects_invalid_rows():
    raw = StringIO("date,symbol,close\n2026-01-01,INFY,100\nnot-a-date,TCS,200\n")
    with pytest.raises(ValueError, match="invalid or missing dates"):
        load_prices_csv(raw)


def test_load_holdings_csv_rejects_invalid_rows():
    raw = StringIO("symbol,quantity,avg_cost\nINFY,10,100\nTCS,0,200\n")
    with pytest.raises(ValueError, match="positive"):
        load_holdings_csv(raw)


def test_duplicate_holdings_are_rejected_before_analytics():
    holdings = pd.concat([make_demo_holdings(), make_demo_holdings().head(1)], ignore_index=True)
    with pytest.raises(ValueError, match="Duplicate holding symbols"):
        portfolio_metrics(holdings, make_demo_prices())


def test_duplicate_price_observations_are_rejected():
    prices = make_demo_prices()
    prices = pd.concat([prices, prices.head(1)], ignore_index=True)
    with pytest.raises(ValueError, match="Duplicate date/symbol"):
        portfolio_metrics(make_demo_holdings(), prices)


def test_monte_carlo_validates_parameters():
    with pytest.raises(ValueError, match="positive integer"):
        monte_carlo_paths(make_demo_holdings(), make_demo_prices(), days=0)
    with pytest.raises(ValueError, match="at least 100"):
        monte_carlo_paths(make_demo_holdings(), make_demo_prices(), n_sims=10)


def test_holdings_loader_normalises_symbols_and_values():
    raw = StringIO("symbol,quantity,avg_cost\n infy ,10,100\ntcs,2,200\n")
    result = load_holdings_csv(raw)
    assert result.symbol.tolist() == ["INFY", "TCS"]
    assert result.quantity.tolist() == [10, 2]


def test_empty_and_missing_schema_are_rejected():
    with pytest.raises(ValueError, match="Price dataset is empty"):
        portfolio_metrics(make_demo_holdings(), pd.DataFrame())
    malformed = pd.DataFrame({"date": ["2026-01-01"], "close": [100.0]})
    with pytest.raises(ValueError, match="missing required columns"):
        portfolio_metrics(make_demo_holdings(), malformed)
