from __future__ import annotations

from datetime import date
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="ATLAS Finance", page_icon="◈", layout="wide", initial_sidebar_state="expanded")

# ------------------------------ visual system ------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] {font-family:Manrope,sans-serif}
.stApp {background:radial-gradient(circle at 85% 0%,#14233a 0%,#0a1220 36%,#080e18 78%);color:#e8eef7}
[data-testid="stSidebar"] {background:#0b1422;border-right:1px solid #20344b}
.block-container {max-width:1500px;padding-top:1.6rem}
.hero {padding:27px 30px;border:1px solid #29415b;border-radius:18px;background:linear-gradient(120deg,#182e48,#0c1726);margin-bottom:20px}
.kicker {font:11px 'DM Mono';letter-spacing:.17em;color:#70d6c4;text-transform:uppercase}
.hero h1 {font-size:38px;letter-spacing:-.04em;color:#f4f8fc;margin:8px 0}
.hero p {color:#a7b8ca;margin:0;max-width:900px}
.card {background:linear-gradient(145deg,#14243a,#0e1a2b);border:1px solid #263a51;border-radius:14px;padding:16px 18px;min-height:110px}
.card-label {font-size:11px;color:#91a6bd;text-transform:uppercase;letter-spacing:.1em}
.card-value {font-size:27px;font-weight:800;color:#f5f8fc;margin-top:8px}
.card-sub {font-size:12px;color:#75d8c2;margin-top:2px}
div[data-testid="stMetric"] {background:#101e30;border:1px solid #263a51;padding:12px 15px;border-radius:12px}
.stButton button {border-radius:9px;font-weight:700}
</style>
""", unsafe_allow_html=True)

TEAL="#69d5c0"; BLUE="#7ea9ff"; GRID="#223247"

def demo_prices(seed: int = 41) -> pd.DataFrame:
    rng=np.random.default_rng(seed)
    symbols=["INFY","TCS","HDFCBANK","ICICIBANK","RELIANCE","LT"]
    start=[1450,3200,1450,900,2450,2800]
    drift=[.00042,.00038,.00032,.00048,.00035,.00044]
    vol=[.018,.016,.014,.017,.019,.018]
    dates=pd.bdate_range(end=pd.Timestamp.today().normalize(),periods=520)
    frames=[]
    for s,p,mu,sigma in zip(symbols,start,drift,vol):
        values=p*np.exp(np.cumsum(rng.normal(mu,sigma,len(dates))))
        frames.append(pd.DataFrame({"date":dates,"symbol":s,"close":values}))
    return pd.concat(frames,ignore_index=True)

def demo_holdings():
    return pd.DataFrame([["INFY",12,1450.],["TCS",5,3200.],["HDFCBANK",18,1450.],
        ["ICICIBANK",15,900.],["RELIANCE",7,2450.],["LT",3,2800.]],
        columns=["symbol","quantity","avg_cost"])

def wide_prices(p):
    required={"date","symbol","close"}
    if p is None or p.empty or not required.issubset(p.columns):
        raise ValueError("Price history must contain date, symbol and close observations.")
    x=p[list(required)].copy()
    x["date"]=pd.to_datetime(x.date,errors="coerce")
    x["symbol"]=x.symbol.astype(str).str.upper().str.strip()
    x["close"]=pd.to_numeric(x.close,errors="coerce")
    x=x.dropna()
    x=x[x.close>0]
    if x.empty: raise ValueError("No valid positive price observations were found.")
    return x.pivot_table(index="date",columns="symbol",values="close",aggfunc="last").sort_index().ffill()

def clean_holdings(h):
    required={"symbol","quantity","avg_cost"}
    if h is None or h.empty or not required.issubset(h.columns):
        raise ValueError("Holdings must contain symbol, quantity and avg_cost.")
    x=h[["symbol","quantity","avg_cost"]].copy()
    x["symbol"]=x.symbol.astype(str).str.upper().str.strip()
    x["quantity"]=pd.to_numeric(x.quantity,errors="coerce")
    x["avg_cost"]=pd.to_numeric(x.avg_cost,errors="coerce")
    if x.isna().any().any() or (x[["quantity","avg_cost"]]<=0).any().any():
        raise ValueError("Holdings contain invalid symbols, quantities or average costs.")
    x["cost"]=x.quantity*x.avg_cost
    x=x.groupby("symbol",as_index=False).agg(quantity=("quantity","sum"),cost=("cost","sum"))
    x["avg_cost"]=x.cost/x.quantity
    return x[["symbol","quantity","avg_cost"]]

def portfolio(h,p):
    h=clean_holdings(h); w=wide_prices(p)
    latest=w.iloc[-1]
    h["last_price"]=h.symbol.map(latest)
    h["price_covered"]=h.last_price.notna()
    h["last_price"]=h.last_price.fillna(h.avg_cost)
    h["market_value"]=h.quantity*h.last_price
    h["cost_value"]=h.quantity*h.avg_cost
    total=float(h.market_value.sum()); cost=float(h.cost_value.sum())
    coverage=float(h.loc[h.price_covered,"market_value"].sum()/total*100) if total else 0
    returns=w.pct_change().dropna()
    held=h.loc[h.price_covered,"symbol"].tolist()
    curve=pd.DataFrame()
    if held and len(held)==len(h):
        weights=(h.set_index("symbol").loc[held,"market_value"]/total).values
        r=returns[held].fillna(0).values@weights
        curve=pd.DataFrame({"date":returns.index,"portfolio":cost*np.cumprod(1+r)})
    h["pnl"]=h.market_value-h.cost_value
    h["return_pct"]=h.pnl/h.cost_value*100
    h["weight_pct"]=h.market_value/total*100
    return h,{"value":total,"cost":cost,"pnl":total-cost,"return_pct":(total/cost-1)*100,
              "coverage":coverage,"curve":curve}

def backtest(p,symbol,short,long):
    x=p[p.symbol==symbol].sort_values("date").copy()
    if len(x)<long+2: raise ValueError(f"{symbol}: need at least {long+2} observations.")
    x["return"]=x.close.pct_change().fillna(0)
    x["fast"]=x.close.rolling(short).mean()
    x["slow"]=x.close.rolling(long).mean()
    x["position"]=(x.fast>x.slow).astype(int).shift(1).fillna(0)
    x["strategy"]=np.cumprod(1+x.position*x["return"])
    x["buy_hold"]=np.cumprod(1+x["return"])
    peak=x.strategy.cummax()
    return x,{"strategy":(x.strategy.iloc[-1]-1)*100,"buy_hold":(x.buy_hold.iloc[-1]-1)*100,
              "drawdown":((x.strategy/peak)-1).min()*100,"trades":int(x.position.diff().fillna(0).eq(1).sum())}

def chart(fig,height=340):
    fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Manrope",color="#dce6f2",size=11),margin=dict(l=8,r=8,t=28,b=8),height=height,
        legend=dict(orientation="h",y=1.08,x=0),xaxis=dict(gridcolor=GRID),yaxis=dict(gridcolor=GRID))
    return fig

def hero(k,t,d):
    st.markdown(f'<div class="hero"><div class="kicker">{k}</div><h1>{t}</h1><p>{d}</p></div>',unsafe_allow_html=True)

def metric(label,value,sub=""):
    st.markdown(f'<div class="card"><div class="card-label">{label}</div><div class="card-value">{value}</div><div class="card-sub">{sub}</div></div>',unsafe_allow_html=True)

if "prices" not in st.session_state: st.session_state.prices=demo_prices()
if "holdings" not in st.session_state: st.session_state.holdings=demo_holdings()

st.sidebar.markdown("## ◈ ATLAS")
st.sidebar.caption("FINANCIAL INTELLIGENCE WORKSTATION")
page=st.sidebar.radio("WORKSPACE",["Command Centre","Portfolio Intelligence","Quant Lab","Risk Lab","Data Workbench","Methodology & Disclosures"])
st.sidebar.divider()
st.sidebar.caption(f"{len(st.session_state.prices):,} price observations")
st.sidebar.caption(f"{len(st.session_state.holdings):,} positions")
st.sidebar.caption("DEMO MODE · Synthetic data")
st.sidebar.caption("No broker connection or order execution.")

p=st.session_state.prices.copy(); h=st.session_state.holdings.copy()

if page=="Command Centre":
    hero("ATLAS FINANCE / COMMAND CENTRE","Your financial intelligence, connected.",
         "A research workstation for portfolio analytics, systematic strategy experiments and risk diagnostics.")
    holdings,m=portfolio(h,p)
    a,b,c,d=st.columns(4)
    with a: metric("Portfolio value",f"₹{m['value']:,.0f}","Current marked value")
    with b: metric("Unrealised P&L",f"₹{m['pnl']:,.0f}",f"{m['return_pct']:+.2f}% vs cost")
    with c: metric("Price coverage",f"{m['coverage']:.1f}%","Portfolio value matched to prices")
    with d: metric("Largest position",f"{holdings.weight_pct.max():.1f}%","Concentration indicator")
    left,right=st.columns([1.5,1])
    with left:
        st.subheader("Portfolio trajectory")
        if m["curve"].empty: st.warning("Full portfolio trajectory unavailable because one or more holdings lack complete price coverage.")
        else: st.plotly_chart(chart(px.line(m["curve"],x="date",y="portfolio",color_discrete_sequence=[TEAL]),320),use_container_width=True)
    with right:
        st.subheader("Capital allocation")
        st.plotly_chart(chart(px.pie(holdings,names="symbol",values="market_value",hole=.65),320),use_container_width=True)
    st.subheader("Research modules")
    cols=st.columns(4)
    for c,(n,t,desc) in zip(cols,[("01","Portfolio","Holdings and performance"),("02","Quant Lab","Moving-average strategy research"),("03","Risk Lab","Historical risk and scenarios"),("04","Workbench","Validated data imports")]):
        with c: metric(f"MODULE {n}",t,desc)
    st.info("The included price history is synthetic and reproducible. Import your own data in Data Workbench before interpreting results.")

elif page=="Portfolio Intelligence":
    hero("MODULE 01 / PORTFOLIO","Understand what you own.","Position sizing, cost basis, unrealised returns and data coverage.")
    holdings,m=portfolio(h,p)
    cols=st.columns(4)
    for col,(label,value) in zip(cols,[("Market value",f"₹{m['value']:,.0f}"),("Cost basis",f"₹{m['cost']:,.0f}"),("Unrealised P&L",f"₹{m['pnl']:,.0f}"),("Return",f"{m['return_pct']:+.2f}%")]):
        with col: metric(label,value)
    st.subheader("Holdings ledger")
    st.dataframe(holdings.style.format({"avg_cost":"₹{:,.2f}","last_price":"₹{:,.2f}","market_value":"₹{:,.0f}","cost_value":"₹{:,.0f}","pnl":"₹{:,.0f}","return_pct":"{:+.2f}%","weight_pct":"{:.2f}%"}),use_container_width=True,hide_index=True)
    if m["coverage"]<100: st.warning(f"Only {m['coverage']:.1f}% of portfolio value has matching price history. Unmatched positions are valued at cost for display and excluded from full-portfolio trajectory.")
    st.plotly_chart(chart(px.bar(holdings,x="symbol",y="weight_pct",color="return_pct",color_continuous_scale=["#ff7f87","#f2c879",TEAL]),320),use_container_width=True)

elif page=="Quant Lab":
    hero("MODULE 02 / QUANTITATIVE RESEARCH","Test the rule, not the story.","A transparent long-only moving-average crossover experiment. Results are historical and not predictive.")
    symbols=sorted(p.symbol.astype(str).unique())
    col1,col2,col3=st.columns(3)
    with col1: symbol=st.selectbox("Instrument",symbols,index=0)
    with col2: short=st.slider("Short moving average",5,50,15)
    with col3: long=st.slider("Long moving average",20,150,50)
    if short>=long: st.error("Short window must be smaller than long window.")
    else:
        try:
            x,res=backtest(p,symbol,short,long)
            a,b,c,d=st.columns(4)
            with a: metric("Strategy return",f"{res['strategy']:+.2f}%")
            with b: metric("Buy & hold",f"{res['buy_hold']:+.2f}%")
            with c: metric("Max drawdown",f"{res['drawdown']:.2f}%")
            with d: metric("Entries",str(res["trades"]))
            fig=go.Figure()
            fig.add_trace(go.Scatter(x=x.date,y=x.strategy*100,name="Strategy",line=dict(color=TEAL,width=2)))
            fig.add_trace(go.Scatter(x=x.date,y=x.buy_hold*100,name="Buy & hold",line=dict(color=BLUE,width=2)))
            st.plotly_chart(chart(fig,400),use_container_width=True)
            st.caption("Method: signal is shifted by one observation to reduce look-ahead bias. No brokerage, taxes, slippage, liquidity constraints or corporate-action adjustment.")
        except ValueError as e: st.error(str(e))

elif page=="Risk Lab":
    hero("MODULE 03 / RISK","Quantify downside exposure.","Historical volatility, drawdown and parametric scenario ranges from available price history.")
    try:
        holdings,m=portfolio(h,p); w=wide_prices(p); rets=w.pct_change().dropna()
        matched=holdings[holdings.price_covered]
        if matched.empty: raise ValueError("No holdings match the price history.")
        mv=matched.market_value.sum()
        weights=(matched.set_index("symbol").market_value/mv)
        port=rets[weights.index].fillna(0).values@weights.values
        vol=np.std(port,ddof=1)*np.sqrt(252)*100
        q=np.quantile(port,.05); tail=port[port<=q]
        var=-q*mv; es=-tail.mean()*mv
        wealth=np.cumprod(1+port); dd=(wealth/np.maximum.accumulate(wealth)-1)*100
        a,b,c,d=st.columns(4)
        with a: metric("Annualised volatility",f"{vol:.2f}%")
        with b: metric("Historical VaR 95%",f"₹{var:,.0f}","One-day loss threshold")
        with c: metric("Expected shortfall 95%",f"₹{es:,.0f}","Average loss in worst 5%")
        with d: metric("Max drawdown",f"{dd.min():.2f}%")
        if m["coverage"]<100: st.warning(f"Risk metrics cover {m['coverage']:.1f}% of portfolio value only.")
        st.plotly_chart(chart(px.line(pd.DataFrame({"date":rets.index,"drawdown":dd}),x="date",y="drawdown"),350),use_container_width=True)
        st.caption("Historical estimates are sample-dependent and backward-looking. They do not capture all tail, liquidity or correlation risks.")
    except (ValueError,KeyError) as e: st.warning(str(e))

elif page=="Data Workbench":
    hero("MODULE 04 / DATA","Bring your own research data.","Import price history and holdings with schema checks before applying them to the workspace.")
    kind=st.radio("Dataset",["Price history","Holdings"],horizontal=True)
    uploaded=st.file_uploader("Upload CSV or Excel workbook",type=["csv","xlsx"])
    if uploaded:
        try:
            raw=pd.read_csv(uploaded) if uploaded.name.lower().endswith(".csv") else pd.read_excel(uploaded)
            st.write("Source preview")
            st.dataframe(raw.head(20),use_container_width=True,hide_index=True)
            if kind=="Price history":
                st.caption("Required fields: date, symbol, close")
                mapping={"date":st.selectbox("Date column",raw.columns,index=0),"symbol":st.selectbox("Symbol column",raw.columns,index=min(1,len(raw.columns)-1)),"close":st.selectbox("Close column",raw.columns,index=min(2,len(raw.columns)-1))}
                if st.button("Validate and import prices",type="primary"):
                    out=raw.rename(columns={v:k for k,v in mapping.items()})[["date","symbol","close"]].copy()
                    out["date"]=pd.to_datetime(out.date,errors="coerce"); out["symbol"]=out.symbol.astype(str).str.upper().str.strip(); out["close"]=pd.to_numeric(out.close,errors="coerce")
                    bad=out.isna().any(axis=1)|(out.close<=0)|out.duplicated(["date","symbol"],keep=False)
                    st.write({"rows":len(out),"accepted":int((~bad).sum()),"rejected":int(bad.sum())})
                    if (~bad).sum():
                        st.session_state.prices=out.loc[~bad].reset_index(drop=True); st.success("Validated price data applied to this session.")
            else:
                st.caption("Required fields: symbol, quantity, avg_cost")
                mapping={"symbol":st.selectbox("Symbol column",raw.columns,index=0),"quantity":st.selectbox("Quantity column",raw.columns,index=min(1,len(raw.columns)-1)),"avg_cost":st.selectbox("Average cost column",raw.columns,index=min(2,len(raw.columns)-1))}
                if st.button("Validate and import holdings",type="primary"):
                    out=raw.rename(columns={v:k for k,v in mapping.items()})[["symbol","quantity","avg_cost"]].copy()
                    out["symbol"]=out.symbol.astype(str).str.upper().str.strip(); out["quantity"]=pd.to_numeric(out.quantity,errors="coerce"); out["avg_cost"]=pd.to_numeric(out.avg_cost,errors="coerce")
                    bad=out.isna().any(axis=1)|(out[["quantity","avg_cost"]]<=0).any(axis=1)
                    st.write({"rows":len(out),"accepted":int((~bad).sum()),"rejected":int(bad.sum())})
                    if (~bad).sum():
                        st.session_state.holdings=clean_holdings(out.loc[~bad]); st.success("Validated holdings applied to this session.")
        except Exception as e: st.error(f"Import failed: {e}")
    col1,col2=st.columns(2)
    with col1: st.download_button("Download current prices",p.to_csv(index=False).encode(), "atlas_prices.csv","text/csv")
    with col2: st.download_button("Download current holdings",h.to_csv(index=False).encode(), "atlas_holdings.csv","text/csv")
    st.caption("Uploads are held in the active Streamlit session only; no persistent account storage is configured.")

else:
    hero("TRUST / GOVERNANCE","Methodology and disclosures.","ATLAS is a research software prototype. Know what the calculations do — and what they do not.")
    st.subheader("Data status")
    st.markdown("- Built-in price observations are synthetic, generated locally with a fixed random seed. They are not live NSE/BSE prices.\n- Demo holdings are illustrative. Uploaded datasets are not independently verified.\n- No broker, exchange, market-data vendor or corporate-announcement feed is connected.")
    st.subheader("Calculation notes")
    st.markdown("- Portfolio return is marked value divided by average-cost basis, less one. It is not time-weighted or money-weighted return.\n- Moving-average strategy signals are lagged by one observation. Trading costs, taxes, slippage and market impact are excluded.\n- Historical VaR and expected shortfall are calculated from the empirical daily portfolio-return distribution.\n- Risk estimates are sample-dependent and do not guarantee future loss limits.")
    st.subheader("Security and product status")
    st.markdown("- No authentication, role-based access, database persistence, encryption-at-rest or account recovery.\n- No order placement, trade execution, custody or personalised investment recommendation.\n- No legal review of terms, privacy policy or regulatory positioning has been completed.")
    st.warning("Do not upload highly sensitive financial statements or credentials. Do not use this prototype as the sole basis for investment decisions.")
    st.caption("ATLAS Finance · Development build · Educational and analytical use only.")
