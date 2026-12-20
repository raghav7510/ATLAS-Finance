# ATLAS Finance

## Product roadmap

The current product direction and repository audit are documented in [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md). The approved baseline is NIFTY 500 coverage, hybrid data, delayed/end-of-day market data initially, and the existing Streamlit application architecture. The existing dark navy and blue ATLAS visual identity is retained.

ATLAS Finance is a Streamlit-hosted Indian equity research and portfolio intelligence workspace.

## Deployment
The live application is deployed through **Streamlit Community Cloud** from the repository root using `app.py`. GitHub Pages is not used. Pushes to the configured branch should trigger Streamlit Cloud to rebuild the app.

## Workspaces
1. **Overview** — Indian market ticker, NIFTY 50 chart, index/large-cap/global market overview and portfolio snapshot.
2. **Portfolio** — import CSV/XLSX holdings, validate rows, consolidate duplicate symbols, inspect allocation, market value, cost basis and unrealised P&L.
3. **Intelligence** — concentration checks, portfolio construction flags, transparent heuristic score and prioritised review checklist.

## Market data
Market widgets are embedded from TradingView and require internet access. Data timing and symbol availability depend on TradingView and exchange entitlements. ATLAS does not claim every quote is real-time.

## Portfolio import
Recognised column aliases include:
- Symbol: Symbol, Ticker, Stock, Instrument, TradingSymbol
- Quantity: Quantity, Qty, Shares, Units
- Average cost: AverageCost, AvgCost, AveragePrice, AvgPrice, BuyPrice
- Current price: CurrentPrice, LTP, LastPrice, MarketPrice, Price
- Market value: MarketValue, CurrentValue, HoldingValue
- Invested value: InvestedValue, CostValue, TotalCost

Uploads are processed within the Streamlit session. The current build does not persist holdings after the session ends, connect to a broker, or automatically refresh individual holding prices.

## Important limitations
The portfolio intelligence score is an explainable heuristic based on concentration, holding count and cost-basis completeness. It is not a formal risk model, forecast, or personalised investment recommendation. Fundamental valuation, company news matching, earnings analysis, sector classification, transaction-ledger accounting and broker integrations remain future development items. ATLAS is not a SEBI-registered investment adviser or research analyst.
