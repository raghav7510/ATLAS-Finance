# ATLAS Finance — Web development build

Three workspaces: Overview (TradingView market widgets), Portfolio (CSV/XLSX import and portfolio analytics), Intelligence (explainable portfolio-construction checks).

Run locally: open index.html, or run `python -m http.server 8000` and visit http://localhost:8000.

Import: CSV or XLSX first worksheet. Recognised columns: Symbol/Ticker/Stock/Instrument, Quantity/Qty/Shares/Units, AverageCost/AvgPrice/BuyPrice, CurrentPrice/LTP/Price or MarketValue/CurrentValue. P&L requires cost basis. Sample CSV: data/atlas-portfolio-template.csv.

Market data is embedded from TradingView; delays and availability depend on provider and exchange entitlements. Holdings are processed locally in the browser and are not saved to a server. No broker sync, order execution, automatic price refresh, fundamental research feed or personalised advice. The portfolio score is a simple heuristic, not a risk model or probability of profit. Not a SEBI-registered investment adviser or research analyst.