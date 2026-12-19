from __future__ import annotations
import numpy as np
import pandas as pd

def make_demo_prices(seed: int = 41) -> pd.DataFrame:
    rng=np.random.default_rng(seed)
    symbols=["INFY","TCS","HDFCBANK","ICICIBANK","RELIANCE","LT"]
    starts={"INFY":1450,"TCS":3200,"HDFCBANK":1450,"ICICIBANK":900,"RELIANCE":2450,"LT":2800}
    dates=pd.bdate_range(end=pd.Timestamp.today().normalize(),periods=520)
    rows=[]
    for s in symbols:
        drift={"INFY":.00042,"TCS":.00038,"HDFCBANK":.00032,"ICICIBANK":.00048,"RELIANCE":.00035,"LT":.00044}[s]
        vol={"INFY":.018,"TCS":.016,"HDFCBANK":.014,"ICICIBANK":.017,"RELIANCE":.019,"LT":.018}[s]
        values=starts[s]*np.exp(np.cumsum(rng.normal(drift,vol,len(dates))))
        rows.extend({"date":d,"symbol":s,"close":float(v)} for d,v in zip(dates,values))
    return pd.DataFrame(rows)

def make_demo_holdings():
    return pd.DataFrame([["INFY",12,1450.],["TCS",5,3200.],["HDFCBANK",18,1450.],["ICICIBANK",15,900.],["RELIANCE",7,2450.],["LT",3,2800.]],columns=["symbol","quantity","avg_cost"])

def _wide(prices):
    if prices.empty: raise ValueError("Price dataset is empty.")
    return prices.pivot_table(index="date",columns="symbol",values="close",aggfunc="last").sort_index().ffill()

def portfolio_metrics(holdings,prices):
    if holdings.empty: raise ValueError("Holdings dataset is empty.")
    wide=_wide(prices); latest=wide.iloc[-1]; h=holdings.copy()
    h["last_price"]=h.symbol.map(latest).fillna(h.avg_cost)
    h["market_value"]=h.quantity*h.last_price; h["cost_value"]=h.quantity*h.avg_cost
    value=float(h.market_value.sum()); cost=float(h.cost_value.sum())
    weights=h.market_value/value if value else h.market_value*0
    daily=wide.pct_change().dropna(); held=[s for s in h.symbol if s in daily.columns]
    if held:
        w=np.array([float(weights.iloc[list(h.symbol).index(s)]) for s in held]); w=w/w.sum() if w.sum() else np.ones(len(held))/len(held)
        ret=daily[held].fillna(0).values@w
        curve=pd.DataFrame({"date":daily.index,"value":cost*np.cumprod(1+ret)})
    else: curve=pd.DataFrame({"date":[],"value":[]})
    return {"market_value":value,"cost_basis":cost,"pnl":value-cost,"return_pct":(value/cost-1)*100 if cost else 0,"largest_weight":float(weights.max()*100) if len(weights) else 0,"equity_curve":curve}

def risk_metrics(holdings,prices):
    wide=_wide(prices); daily=wide.pct_change().dropna(); m=portfolio_metrics(holdings,prices); h=holdings.copy()
    mv=h.quantity*h.symbol.map(wide.iloc[-1]).fillna(h.avg_cost); held=[s for s in h.symbol if s in daily.columns]
    if held and mv.sum()>0:
        w=np.array([mv.iloc[list(h.symbol).index(s)]/mv.sum() for s in held],dtype=float); ret=daily[held].fillna(0).values@w
    else: ret=np.array([0.])
    vol=float(np.std(ret,ddof=1)*np.sqrt(252)*100) if len(ret)>1 else 0.
    wealth=np.cumprod(1+ret); dd=(wealth/np.maximum.accumulate(wealth)-1)*100
    q=float(np.quantile(ret,.05)); tail=ret[ret<=q]
    var=max(0.,-q*m["market_value"]); es=max(0.,-float(tail.mean())*m["market_value"]) if len(tail) else var
    return {"volatility":vol,"max_drawdown":float(dd.min()) if len(dd) else 0.,"var_95":var,"es_95":es}

def monte_carlo_paths(holdings,prices,days=126,n_sims=1000,seed=9):
    wide=_wide(prices); ret=wide.pct_change().dropna(); h=holdings.copy()
    mv=h.quantity*h.symbol.map(wide.iloc[-1]).fillna(h.avg_cost); held=[s for s in h.symbol if s in ret.columns]
    if not held or mv.sum()<=0: raise ValueError("No overlapping holdings and price history.")
    w=np.array([mv.iloc[list(h.symbol).index(s)]/mv.sum() for s in held],dtype=float)
    port=ret[held].fillna(0).values@w; mu=float(np.mean(port)); sigma=float(np.std(port,ddof=1))
    rng=np.random.default_rng(seed); draws=rng.normal(mu,sigma,size=(days,n_sims))
    paths=np.vstack([np.full(n_sims,float(mv.sum())),float(mv.sum())*np.cumprod(1+draws,axis=0)])
    return {"paths":paths,"p05":np.quantile(paths,.05,axis=1),"p50":np.quantile(paths,.5,axis=1),"p95":np.quantile(paths,.95,axis=1)}

def run_backtest(frame,short=15,long=50):
    x=frame.sort_values("date").copy()
    if short>=long: raise ValueError("Short window must be smaller than long window.")
    x["ret"]=x.close.pct_change().fillna(0); x["sma_s"]=x.close.rolling(short).mean(); x["sma_l"]=x.close.rolling(long).mean()
    x["signal"]=(x.sma_s>x.sma_l).astype(int).shift(1).fillna(0); x["strategy_ret"]=x.signal*x.ret
    x["strategy"]=np.cumprod(1+x.strategy_ret); x["buy_hold"]=np.cumprod(1+x.ret)
    dd=(x.strategy/x.strategy.cummax()-1)*100; changes=x.signal.diff().fillna(0)
    entries=x.loc[changes==1,["date","close"]]; exits=x.loc[changes==-1,["date","close"]]; rows=[]
    for i,(_,entry) in enumerate(entries.iterrows()):
        out=exits.iloc[i] if i<len(exits) else x.iloc[-1]
        rows.append({"entry_date":entry.date.date(),"entry_price":entry.close,"exit_date":out.date.date(),"exit_price":out.close,"return_%":(out.close/entry.close-1)*100})
    return {"strategy_return":(x.strategy.iloc[-1]-1)*100,"buy_hold_return":(x.buy_hold.iloc[-1]-1)*100,"max_drawdown":float(dd.min()),"trades":len(entries),"curve":x[["date","strategy","buy_hold"]],"trades_table":pd.DataFrame(rows)}

def load_prices_csv(file):
    df=pd.read_csv(file); required={"date","symbol","close"}
    if not required.issubset(df.columns): raise ValueError("Required columns: date, symbol, close")
    df=df[["date","symbol","close"]].copy(); df["date"]=pd.to_datetime(df.date,errors="coerce")
    df["symbol"]=df.symbol.astype(str).str.upper().str.strip(); df["close"]=pd.to_numeric(df.close,errors="coerce")
    return df.dropna().sort_values(["symbol","date"]).reset_index(drop=True)

def validate_prices(df):
    issues=[]
    if df.empty: issues.append("Dataset is empty.")
    if df.duplicated(["date","symbol"]).any(): issues.append("Duplicate date/symbol observations found.")
    if (df.close<=0).any(): issues.append("Close prices must be positive.")
    if df.date.isna().any(): issues.append("Invalid dates found.")
    if df.symbol.str.len().eq(0).any(): issues.append("Blank symbols found.")
    if len(df) and df.groupby("symbol").size().min()<30: issues.append("At least one symbol has fewer than 30 observations.")
    return issues

def load_holdings_csv(file):
    df=pd.read_csv(file); required={"symbol","quantity","avg_cost"}
    if not required.issubset(df.columns): raise ValueError("Required columns: symbol, quantity, avg_cost")
    df=df[["symbol","quantity","avg_cost"]].copy(); df["symbol"]=df.symbol.astype(str).str.upper().str.strip()
    df["quantity"]=pd.to_numeric(df.quantity,errors="coerce"); df["avg_cost"]=pd.to_numeric(df.avg_cost,errors="coerce")
    df=df.dropna()
    if (df.quantity<=0).any() or (df.avg_cost<=0).any(): raise ValueError("Quantity and average cost must be positive.")
    return df.reset_index(drop=True)
