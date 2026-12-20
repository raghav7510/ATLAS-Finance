from __future__ import annotations

from io import StringIO
from typing import BinaryIO, TextIO

import numpy as np
import pandas as pd


PRICE_COLUMNS = {"date", "symbol", "close"}
HOLDING_COLUMNS = {"symbol", "quantity", "avg_cost"}


def make_demo_prices(seed: int = 41) -> pd.DataFrame:
    """Create deterministic synthetic prices for tests and explicitly labelled demos."""
    rng = np.random.default_rng(seed)
    symbols = ["INFY", "TCS", "HDFCBANK", "ICICIBANK", "RELIANCE", "LT"]
    starts = {"INFY": 1450, "TCS": 3200, "HDFCBANK": 1450, "ICICIBANK": 900, "RELIANCE": 2450, "LT": 2800}
    drift = {"INFY": .00042, "TCS": .00038, "HDFCBANK": .00032, "ICICIBANK": .00048, "RELIANCE": .00035, "LT": .00044}
    vol = {"INFY": .018, "TCS": .016, "HDFCBANK": .014, "ICICIBANK": .017, "RELIANCE": .019, "LT": .018}
    dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=520)
    rows = []
    for symbol in symbols:
        values = starts[symbol] * np.exp(np.cumsum(rng.normal(drift[symbol], vol[symbol], len(dates))))
        rows.extend({"date": date, "symbol": symbol, "close": float(value)} for date, value in zip(dates, values))
    return pd.DataFrame(rows)


def make_demo_holdings() -> pd.DataFrame:
    """Create synthetic holdings for tests and explicitly labelled demos."""
    return pd.DataFrame(
        [["INFY", 12, 1450.], ["TCS", 5, 3200.], ["HDFCBANK", 18, 1450.],
         ["ICICIBANK", 15, 900.], ["RELIANCE", 7, 2450.], ["LT", 3, 2800.]],
        columns=["symbol", "quantity", "avg_cost"],
    )


def _normalise_prices(prices: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(prices, pd.DataFrame) or prices.empty:
        raise ValueError("Price dataset is empty.")
    missing = PRICE_COLUMNS.difference(prices.columns)
    if missing:
        raise ValueError(f"Price dataset is missing required columns: {', '.join(sorted(missing))}.")
    frame = prices[["date", "symbol", "close"]].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    if frame["date"].isna().any():
        raise ValueError("Price dataset contains invalid or missing dates.")
    if frame["symbol"].isna().any() or frame["symbol"].eq("").any():
        raise ValueError("Price dataset contains blank symbols.")
    if frame["close"].isna().any() or not np.isfinite(frame["close"]).all():
        raise ValueError("Price dataset contains missing or non-finite close prices.")
    if frame["close"].le(0).any():
        raise ValueError("Close prices must be positive.")
    if frame.duplicated(["date", "symbol"]).any():
        raise ValueError("Duplicate date/symbol observations found.")
    return frame.sort_values(["date", "symbol"]).reset_index(drop=True)


def _normalise_holdings(holdings: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(holdings, pd.DataFrame) or holdings.empty:
        raise ValueError("Holdings dataset is empty.")
    missing = HOLDING_COLUMNS.difference(holdings.columns)
    if missing:
        raise ValueError(f"Holdings dataset is missing required columns: {', '.join(sorted(missing))}.")
    frame = holdings[["symbol", "quantity", "avg_cost"]].copy()
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    frame["quantity"] = pd.to_numeric(frame["quantity"], errors="coerce")
    frame["avg_cost"] = pd.to_numeric(frame["avg_cost"], errors="coerce")
    if frame["symbol"].isna().any() or frame["symbol"].eq("").any():
        raise ValueError("Holdings contain blank symbols.")
    if frame["symbol"].duplicated().any():
        raise ValueError("Duplicate holding symbols found. Consolidate positions before analysis.")
    if frame[["quantity", "avg_cost"]].isna().any().any():
        raise ValueError("Holdings contain missing or non-numeric quantity/cost values.")
    if not np.isfinite(frame[["quantity", "avg_cost"]].to_numpy(dtype=float)).all():
        raise ValueError("Holdings contain non-finite quantity/cost values.")
    if frame["quantity"].le(0).any() or frame["avg_cost"].le(0).any():
        raise ValueError("Holding quantity and average cost must be positive.")
    return frame.reset_index(drop=True)


def _wide(prices: pd.DataFrame) -> pd.DataFrame:
    frame = _normalise_prices(prices)
    return frame.pivot(index="date", columns="symbol", values="close").sort_index()


def _matched_portfolio(holdings: pd.DataFrame, wide: pd.DataFrame):
    h = _normalise_holdings(holdings)
    latest = wide.ffill().iloc[-1]
    h["cost_value"] = h["quantity"] * h["avg_cost"]
    h["last_price"] = h["symbol"].map(latest)
    h["price_available"] = h["last_price"].notna()
    h["market_value"] = h["quantity"] * h["last_price"]
    total_cost = float(h["cost_value"].sum())
    known = h.loc[h["price_available"]]
    matched_value = float(known["market_value"].sum())
    # Do not substitute average cost for a missing current market price.
    # A full portfolio market value is only available at 100% price coverage.
    total_value = matched_value if len(known) == len(h) else np.nan
    coverage = float(h.loc[h["price_available"], "cost_value"].sum() / total_cost * 100) if total_cost else 0.0
    return h, known, total_value, total_cost, coverage


def _portfolio_returns(known: pd.DataFrame, wide: pd.DataFrame) -> tuple[pd.Series, float]:
    if known.empty:
        return pd.Series(dtype=float), 0.0
    symbols = known["symbol"].tolist()
    # Do not forward-fill prices for return estimation: a stale quote would
    # become a synthetic zero return and bias volatility, VaR and drawdown.
    prices = wide[symbols]
    returns = prices.pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan)
    # Use dates on which every matched holding has an observed return.
    returns = returns.dropna(how="any")
    if returns.empty:
        return pd.Series(dtype=float), float(known["market_value"].sum())
    weights = known.set_index("symbol")["market_value"].astype(float)
    weights = weights / weights.sum()
    portfolio = returns.mul(weights, axis=1).sum(axis=1)
    return portfolio, float(known["market_value"].sum())


def portfolio_metrics(holdings: pd.DataFrame, prices: pd.DataFrame) -> dict:
    wide = _wide(prices)
    h, known, value, cost, coverage = _matched_portfolio(holdings, wide)
    matched_symbols = known["symbol"].tolist()
    pnl = float(known["market_value"].sum() - known["cost_value"].sum())
    weights = known["market_value"] / known["market_value"].sum() if not known.empty and known["market_value"].sum() else pd.Series(dtype=float)
    returns, matched_value = _portfolio_returns(known, wide)
    growth = (1 + returns).cumprod()
    # Anchor the reconstructed current-weight proxy to the observed latest
    # matched market value; otherwise the chart would multiply today's value
    # by the historical growth factor and overstate its endpoint.
    curve_values = matched_value * growth / growth.iloc[-1] if not growth.empty else growth
    curve = pd.DataFrame({"date": returns.index, "value": curve_values.to_numpy()})
    return {
        "market_value": value,
        "matched_market_value": float(known["market_value"].sum()),
        "cost_basis": cost,
        "pnl": pnl if len(known) == len(h) else np.nan,
        "return_pct": (pnl / float(known["cost_value"].sum()) * 100) if len(known) == len(h) and known["cost_value"].sum() > 0 else np.nan,
        "largest_weight": float(weights.max() * 100) if not weights.empty else 0.0,
        "price_coverage_pct": coverage,
        "matched_symbols": matched_symbols,
        "unmatched_symbols": h.loc[~h["price_available"], "symbol"].tolist(),
        "equity_curve": curve,
    }


def risk_metrics(holdings: pd.DataFrame, prices: pd.DataFrame) -> dict:
    wide = _wide(prices)
    _, known, _, _, coverage = _matched_portfolio(holdings, wide)
    returns, matched_value = _portfolio_returns(known, wide)
    if len(returns) < 30:
        raise ValueError("At least 30 complete daily portfolio returns are required for risk estimates.")
    values = returns.to_numpy(dtype=float)
    volatility = float(np.std(values, ddof=1) * np.sqrt(252) * 100)
    wealth = np.cumprod(1 + values)
    drawdown = (wealth / np.maximum.accumulate(wealth) - 1) * 100
    q05 = float(np.quantile(values, 0.05))
    tail = values[values <= q05]
    var = max(0.0, -q05 * matched_value)
    es = max(0.0, -float(tail.mean()) * matched_value) if len(tail) else var
    return {
        "volatility": volatility,
        "max_drawdown": float(drawdown.min()),
        "var_95": var,
        "es_95": es,
        "price_coverage_pct": coverage,
        "matched_market_value": matched_value,
        "observations": int(len(values)),
    }


def monte_carlo_paths(holdings: pd.DataFrame, prices: pd.DataFrame, days: int = 126, n_sims: int = 1000, seed: int = 9) -> dict:
    if not isinstance(days, int) or days < 1:
        raise ValueError("days must be a positive integer.")
    if not isinstance(n_sims, int) or n_sims < 100:
        raise ValueError("n_sims must be an integer of at least 100.")
    wide = _wide(prices)
    _, known, _, _, coverage = _matched_portfolio(holdings, wide)
    returns, initial_value = _portfolio_returns(known, wide)
    if len(returns) < 30 or initial_value <= 0:
        raise ValueError("At least 30 complete daily returns and a positive matched market value are required.")
    values = returns.to_numpy(dtype=float)
    mu = float(np.mean(values))
    sigma = float(np.std(values, ddof=1))
    rng = np.random.default_rng(seed)
    draws = rng.normal(mu, sigma, size=(days, n_sims))
    paths = np.vstack([np.full(n_sims, initial_value), initial_value * np.cumprod(1 + draws, axis=0)])
    return {
        "paths": paths,
        "p05": np.quantile(paths, 0.05, axis=1),
        "p50": np.quantile(paths, 0.50, axis=1),
        "p95": np.quantile(paths, 0.95, axis=1),
        "price_coverage_pct": coverage,
        "initial_matched_value": initial_value,
    }


def run_backtest(frame: pd.DataFrame, short: int = 15, long: int = 50) -> dict:
    if not isinstance(short, int) or not isinstance(long, int) or short < 2 or long < 3:
        raise ValueError("Moving-average windows must be integers; short >= 2 and long >= 3.")
    if short >= long:
        raise ValueError("Short window must be smaller than long window.")
    x = _normalise_prices(frame)
    if x["symbol"].nunique() != 1:
        raise ValueError("Backtest input must contain exactly one symbol.")
    x = x.sort_values("date").copy()
    if len(x) < long + 2:
        raise ValueError(f"At least {long + 2} price observations are required.")
    x["ret"] = x["close"].pct_change(fill_method=None).fillna(0.0)
    x["sma_s"] = x["close"].rolling(short, min_periods=short).mean()
    x["sma_l"] = x["close"].rolling(long, min_periods=long).mean()
    x["signal"] = (x["sma_s"] > x["sma_l"]).astype(int).shift(1).fillna(0).astype(int)
    x["strategy_ret"] = x["signal"] * x["ret"]
    x["strategy"] = (1 + x["strategy_ret"]).cumprod()
    x["buy_hold"] = (1 + x["ret"]).cumprod()
    drawdown = (x["strategy"] / x["strategy"].cummax() - 1) * 100
    changes = x["signal"].diff().fillna(0)
    entries = x.loc[changes.eq(1), ["date", "close"]]
    exits = x.loc[changes.eq(-1), ["date", "close"]]
    trade_rows = []
    for i, (_, entry) in enumerate(entries.iterrows()):
        exit_row = exits.iloc[i] if i < len(exits) else x.iloc[-1]
        trade_rows.append({
            "entry_date": entry["date"].date(),
            "entry_price": float(entry["close"]),
            "exit_date": exit_row["date"].date(),
            "exit_price": float(exit_row["close"]),
            "return_%": (float(exit_row["close"]) / float(entry["close"]) - 1) * 100,
        })
    return {
        "strategy_return": float((x["strategy"].iloc[-1] - 1) * 100),
        "buy_hold_return": float((x["buy_hold"].iloc[-1] - 1) * 100),
        "max_drawdown": float(drawdown.min()),
        "trades": int(len(entries)),
        "curve": x[["date", "strategy", "buy_hold"]],
        "trades_table": pd.DataFrame(trade_rows),
    }


def load_prices_csv(file: str | BinaryIO | TextIO) -> pd.DataFrame:
    df = pd.read_csv(file)
    missing = PRICE_COLUMNS.difference(df.columns)
    if missing:
        raise ValueError(f"Required columns: {', '.join(sorted(PRICE_COLUMNS))}.")
    frame = df[["date", "symbol", "close"]].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    # Do not drop invalid rows: fail with a diagnostic instead of silently
    # changing the dataset and potentially biasing a backtest.
    _normalise_prices(frame)
    return frame.sort_values(["symbol", "date"]).reset_index(drop=True)


def validate_prices(df: pd.DataFrame) -> list[str]:
    issues = []
    if not isinstance(df, pd.DataFrame) or df.empty:
        return ["Dataset is empty."]
    missing = PRICE_COLUMNS.difference(df.columns)
    if missing:
        return [f"Missing required columns: {', '.join(sorted(missing))}."]
    frame = df[["date", "symbol", "close"]].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    if frame["date"].isna().any():
        issues.append("Invalid or missing dates found.")
    if frame["symbol"].isna().any() or frame["symbol"].eq("").any():
        issues.append("Blank symbols found.")
    if frame["close"].isna().any() or not np.isfinite(frame["close"].dropna()).all():
        issues.append("Missing, non-numeric or non-finite close prices found.")
    if frame["close"].dropna().le(0).any():
        issues.append("Close prices must be positive.")
    if frame.duplicated(["date", "symbol"]).any():
        issues.append("Duplicate date/symbol observations found.")
    counts = frame.dropna(subset=["date", "symbol"]).groupby("symbol").size()
    if not counts.empty and counts.min() < 30:
        issues.append("At least one symbol has fewer than 30 observations.")
    return issues


def load_holdings_csv(file: str | BinaryIO | TextIO) -> pd.DataFrame:
    df = pd.read_csv(file)
    missing = HOLDING_COLUMNS.difference(df.columns)
    if missing:
        raise ValueError(f"Required columns: {', '.join(sorted(HOLDING_COLUMNS))}.")
    frame = df[["symbol", "quantity", "avg_cost"]].copy()
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    frame["quantity"] = pd.to_numeric(frame["quantity"], errors="coerce")
    frame["avg_cost"] = pd.to_numeric(frame["avg_cost"], errors="coerce")
    return _normalise_holdings(frame)
