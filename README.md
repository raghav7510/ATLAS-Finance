# ATLAS Finance

**Autonomous Financial Intelligence & Decision Engineering Platform**

ATLAS is a Streamlit financial research workstation prototype. It currently includes a command centre, portfolio analytics, moving-average strategy research, historical risk diagnostics, CSV/XLSX data import and methodology disclosures.

## Live deployment

This repository is configured for Streamlit Community Cloud.

- Repository: https://github.com/raghav7510/ATLAS-Finance
- Main file: `app.py`
- Dependencies: `requirements.txt`

Open https://share.streamlit.io/, sign in with GitHub, select this repository and deploy `app.py`. Once connected, pushes to `main` trigger automatic redeployment.

## Local run

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

## Modules

- Command Centre — portfolio overview, trajectory and allocation.
- Portfolio Intelligence — positions, cost basis, unrealised P&L and price coverage.
- Quant Lab — long-only moving-average crossover versus buy-and-hold.
- Risk Lab — volatility, historical VaR, expected shortfall and drawdown.
- Data Workbench — CSV/XLSX imports with column mapping, validation and downloads.
- Methodology & Disclosures — assumptions, limitations, data status and security status.

## Important limitations

- Built-in market prices and holdings are synthetic demo data, not live market information.
- Portfolio return is cost-basis based; no transaction ledger, deposits, withdrawals, dividends or realised P&L.
- Backtests exclude fees, taxes, slippage, liquidity, market impact and corporate actions.
- Risk calculations are historical and sample-dependent; Monte Carlo and predictive analytics are not production calibrated.
- Uploaded data is session-scoped and is not stored persistently.
- No authentication, database, encryption-at-rest, broker integration or order execution.
- This is not investment advice or a regulated financial service.

## Roadmap

1. Transaction ledger and cash-flow-aware performance (TWR/MWR).
2. Persistent database and user workspaces.
3. Live market-data adapter with provider attribution and freshness.
4. Sector-aware fundamentals and verified company financials.
5. Cost-aware backtesting, benchmarks, walk-forward validation and corporate actions.
6. Authentication, security review, observability and release automation.

