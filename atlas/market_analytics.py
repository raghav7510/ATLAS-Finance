"""Deterministic market breadth and sector aggregation helpers."""
from __future__ import annotations

import pandas as pd

INDEX_NAMES = {"NIFTY 50", "BANK NIFTY", "SENSEX"}


def constituent_quotes(quotes: pd.DataFrame) -> pd.DataFrame:
    """Return equity rows only; index benchmarks never enter breadth counts."""
    required = {"Instrument", "Change %"}
    if not isinstance(quotes, pd.DataFrame) or not required.issubset(quotes.columns):
        raise ValueError("Quote frame must contain Instrument and Change % columns.")
    return quotes.loc[~quotes["Instrument"].isin(INDEX_NAMES)].copy()


def market_breadth(quotes: pd.DataFrame) -> dict[str, int]:
    """Count advancing, declining and unchanged constituents with valid returns."""
    equity = constituent_quotes(quotes).dropna(subset=["Change %"])
    changes = pd.to_numeric(equity["Change %"], errors="coerce").dropna()
    return {
        "advancing": int((changes > 0).sum()),
        "declining": int((changes < 0).sum()),
        "unchanged": int((changes == 0).sum()),
        "observed": int(len(changes)),
    }


def sector_performance(quotes: pd.DataFrame) -> pd.DataFrame:
    """Aggregate source-labelled industries using median constituent return.

    This is intentionally not represented as a market-cap-weighted index.
    """
    required = {"Instrument", "Change %", "Sector"}
    if not isinstance(quotes, pd.DataFrame) or not required.issubset(quotes.columns):
        raise ValueError("Quote frame must contain Instrument, Change % and Sector.")
    equity = constituent_quotes(quotes)
    equity = equity.dropna(subset=["Change %"]).copy()
    equity["Change %"] = pd.to_numeric(equity["Change %"], errors="coerce")
    equity = equity.dropna(subset=["Change %"])
    equity = equity.loc[
        equity["Sector"].notna()
        & equity["Sector"].astype(str).str.strip().ne("")
        & equity["Sector"].astype(str).ne("Unclassified")
    ]
    if equity.empty:
        return pd.DataFrame(columns=[
            "Sector", "Constituents", "Median change (%)", "Advancing", "Declining"
        ])
    result = equity.groupby("Sector", as_index=False).agg(
        Constituents=("Instrument", "nunique"),
        **{
            "Median change (%)": ("Change %", "median"),
            "Advancing": ("Change %", lambda values: int((values > 0).sum())),
            "Declining": ("Change %", lambda values: int((values < 0).sum())),
        },
    )
    return result.sort_values("Median change (%)", ascending=False).reset_index(drop=True)
