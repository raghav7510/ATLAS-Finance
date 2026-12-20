"""Conservative, bounded fundamental screening over reported statements.

The scanner deliberately emits raw metrics and coverage diagnostics rather than
an opaque composite quality score. Provider failures are isolated per company.
"""
from __future__ import annotations

from collections.abc import Mapping
import math

import numpy as np
import pandas as pd

from atlas.fundamentals import FundamentalsError, YahooFundamentalsProvider, calculate_fundamental_metrics
from atlas.sector_screening import apply_company_metadata, applicable_metrics

MAX_COMPANIES_PER_RUN = 25

OUTPUT_COLUMNS = [
    "Symbol", "Reporting period", "Revenue", "Revenue growth %", "Net income",
    "Net income growth %", "EBITDA margin %", "Net margin %", "ROE %",
    "Debt / equity", "Operating cash flow", "Free cash flow",
    "Cash conversion", "FCF / net income", "Provider", "Retrieved at",
    "Data status", "Sector", "Industry", "Screening group", "Applicable filters",
]


def run_fundamental_scan(
    companies: Mapping[str, str],
    frequency: str = "annual",
    provider=None,
    max_companies: int = MAX_COMPANIES_PER_RUN,
    company_metadata: dict[str, dict] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Evaluate a bounded symbol->provider-ticker mapping.

    Returns (results, diagnostics). A row is included only when an income
    statement can be evaluated. Missing individual metrics remain NaN.
    """
    if frequency not in {"annual", "quarterly"}:
        raise ValueError("frequency must be 'annual' or 'quarterly'.")
    if not isinstance(max_companies, int) or isinstance(max_companies, bool) or not 1 <= max_companies <= MAX_COMPANIES_PER_RUN:
        raise ValueError(f"max_companies must be between 1 and {MAX_COMPANIES_PER_RUN}.")
    if not isinstance(companies, Mapping):
        raise TypeError("companies must map display symbols to provider tickers.")
    clean = {}
    for symbol, ticker in companies.items():
        name, code = str(symbol).strip().upper(), str(ticker).strip().upper()
        if not name or not code:
            raise ValueError("Company symbols and provider tickers must be non-empty.")
        if name in clean:
            raise ValueError(f"Duplicate company symbol: {name}.")
        clean[name] = code
    if len(clean) > max_companies:
        raise ValueError(f"Scan contains {len(clean)} companies; the per-run limit is {max_companies}.")
    source = provider if provider is not None else YahooFundamentalsProvider()
    rows, diagnostics = [], []
    for symbol, ticker in clean.items():
        try:
            statements = source.get_statements(ticker, frequency=frequency)
            metrics = calculate_fundamental_metrics(statements)
            if metrics.empty:
                raise FundamentalsError("No usable reporting periods were returned.")
            latest = metrics.sort_index().iloc[-1]
            period = metrics.sort_index().index[-1]
            def number(field):
                value = latest.get(field, np.nan)
                try:
                    result = float(value)
                except (TypeError, ValueError):
                    return np.nan
                return result if math.isfinite(result) else np.nan
            row = {
                "Symbol": symbol,
                "Reporting period": period,
                "Revenue": number("revenue"),
                "Revenue growth %": number("revenue_growth_pct"),
                "Net income": number("net_income"),
                "Net income growth %": number("net_income_growth_pct"),
                "EBITDA margin %": number("ebitda_margin_pct"),
                "Net margin %": number("net_margin_pct"),
                "ROE %": number("roe_pct"),
                "Debt / equity": number("debt_to_equity"),
                "Operating cash flow": number("operating_cashflow"),
                "Free cash flow": number("free_cashflow"),
                "Cash conversion": number("cash_conversion"),
                "FCF / net income": number("fcf_to_net_income"),
                "Provider": statements.provider,
                "Retrieved at": statements.retrieved_at,
                "Data status": statements.data_status,
            }
            rows.append(row)
            available = sum(pd.notna(row[field]) for field in OUTPUT_COLUMNS[2:14])
            diagnostics.append({
                "Symbol": symbol, "Status": "Evaluated",
                "Reporting period": period, "Available metrics": int(available),
                "Total metrics": 12, "Message": "",
            })
        except Exception as exc:
            diagnostics.append({
                "Symbol": symbol, "Status": "Unavailable",
                "Reporting period": pd.NaT, "Available metrics": 0,
                "Total metrics": 12, "Message": f"{type(exc).__name__}: {exc}",
            })
    results = pd.DataFrame(rows, columns=OUTPUT_COLUMNS)
    if not results.empty:
        results = results.sort_values("Symbol").reset_index(drop=True)
    results = apply_company_metadata(results, company_metadata)
    diagnostic_frame = pd.DataFrame(diagnostics, columns=[
        "Symbol", "Status", "Reporting period", "Available metrics", "Total metrics", "Message"
    ])
    return results, diagnostic_frame


def filter_fundamental_results(
    results: pd.DataFrame,
    min_revenue_growth: float | None = None,
    min_net_income_growth: float | None = None,
    min_ebitda_margin: float | None = None,
    min_roe: float | None = None,
    max_debt_to_equity: float | None = None,
    require_positive_fcf: bool = False,
) -> pd.DataFrame:
    """Apply explicit user-selected thresholds; missing metrics fail active filters."""
    if not isinstance(results, pd.DataFrame):
        raise TypeError("results must be a DataFrame.")
    checks = [
        ("Revenue growth %", min_revenue_growth, "min"),
        ("Net income growth %", min_net_income_growth, "min"),
        ("EBITDA margin %", min_ebitda_margin, "min"),
        ("ROE %", min_roe, "min"),
        ("Debt / equity", max_debt_to_equity, "max"),
    ]
    filtered = results.copy()
    for field, threshold, direction in checks:
        if threshold is None:
            continue
        if not math.isfinite(float(threshold)):
            raise ValueError(f"{field} threshold must be finite.")
        values = pd.to_numeric(filtered[field], errors="coerce")
        value_mask = values.ge(float(threshold)) if direction == "min" else values.le(float(threshold))
        if "Screening group" in filtered.columns:
            applicable = filtered["Screening group"].map(
                lambda group: field in applicable_metrics(str(group))
            )
        else:
            # Legacy/manual frames have no verified sector metadata. Only the
            # sector-neutral growth filters may be used without classification.
            applicable = pd.Series(field in {"Revenue growth %", "Net income growth %"}, index=filtered.index)
        filtered = filtered.loc[(value_mask.fillna(False) & applicable)]
    if require_positive_fcf:
        fcf = pd.to_numeric(filtered["Free cash flow"], errors="coerce")
        if "Screening group" in filtered.columns:
            applicable = filtered["Screening group"].map(
                lambda group: "Positive free cash flow" in applicable_metrics(str(group))
            )
        else:
            applicable = pd.Series(False, index=filtered.index)
        filtered = filtered.loc[(fcf.gt(0).fillna(False) & applicable)]
    return filtered.reset_index(drop=True)
