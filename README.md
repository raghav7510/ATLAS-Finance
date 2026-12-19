# ATLAS Finance

**Autonomous Financial Intelligence & Decision Engineering Platform**

ATLAS is a Streamlit-based financial research workstation prototype combining portfolio analytics, equity peer comparisons, quantitative strategy experiments, risk modelling, CSV data import and workspace-grounded research briefs.

## Deploy on Streamlit Community Cloud

1. Sign in at https://share.streamlit.io/ using GitHub.
2. Select repository: raghav7510/ATLAS-Finance.
3. Branch: main.
4. Main file path: app.py.
5. Deploy.

Subsequent commits to main are automatically detected by Streamlit Community Cloud and trigger an app update.

## Current modules

- **Command Centre:** portfolio overview, equity trajectory and allocation.
- **Portfolio Intelligence:** holdings, cost basis, unrealised P&L, position values, volatility, drawdown, historical VaR and expected shortfall.
- **Equity Research:** illustrative peer comparison using growth, profitability, valuation and leverage metrics.
- **Quant Lab:** long-only moving-average crossover backtest against buy-and-hold.
- **Risk Lab:** historical risk and simplified Monte Carlo scenarios.
- **Data Workbench:** import and validate price history and holdings CSV files.
- **Research Assistant:** context-grounded research brief from the loaded workspace.

## Local development

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

## CSV schemas

Price history requires columns: date, symbol, close.

```csv
date,symbol,close
2025-01-01,INFY,1850.50
2025-01-02,INFY,1862.00
```

Holdings requires columns: symbol, quantity, avg_cost.

```csv
symbol,quantity,avg_cost
INFY,10,1450
TCS,5,3200
```

## Data and model limitations

- The built-in daily price series is synthetic and reproducible. It is not live market data.
- The company fundamentals in Equity Research are illustrative placeholders, not current reported financials.
- Historical VaR and expected shortfall depend on the available sample and are backward-looking.
- Monte Carlo uses a simplified normal-return assumption; it does not model fat tails, liquidity shocks or changing correlations.
- The moving-average backtest excludes brokerage, taxes, slippage and market impact. These omissions can materially overstate results.
- CSV uploads are session-scoped. They are not persisted in a database and can be lost when the app session restarts.
- No broker integration, order execution, paid market-data API or persistent cloud database is connected.
- The Research Assistant creates a deterministic evidence-based brief; it does not call an LLM or paid AI service.

## Roadmap

1. Real market-data adapters with provider attribution and freshness metadata.
2. Persistent PostgreSQL storage and user workspaces.
3. Corporate actions, dividends, cash flows and transaction-aware portfolio accounting.
4. Factor attribution, portfolio optimisation and walk-forward backtesting.
5. Verified financial statement ingestion and sector-aware peer analysis.
6. Optional local LLM integration with evidence citations and controlled tools.
7. Authentication, observability, automated tests and production hardening.

## Tests

Run locally with:

```powershell
pytest -q
```

## Disclaimer

ATLAS is an educational and financial research software prototype. It is not investment advice, a broker, exchange, portfolio manager or regulated financial service. Verify all source data, assumptions, costs and risks independently before making financial decisions.
