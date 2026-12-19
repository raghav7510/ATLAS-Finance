import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from atlas.engine import make_demo_prices, make_demo_holdings, portfolio_metrics, risk_metrics, monte_carlo_paths, run_backtest, load_prices_csv, load_holdings_csv, validate_prices

st.set_page_config(page_title="ATLAS Finance", page_icon="◈", layout="wide")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');
html,body,[class*="css"]{font-family:Manrope,sans-serif}.stApp{background:radial-gradient(circle at 85% 0%,#14233a 0%,#0a1220 35%,#080e18 75%);color:#e8eef7}
[data-testid="stSidebar"]{background:#0b1422;border-right:1px solid #1c2c40}.block-container{padding-top:1.5rem;max-width:1500px}
.atlas-hero{padding:25px 28px;border:1px solid #29415b;border-radius:18px;background:linear-gradient(120deg,#182e48,#0c1726);margin-bottom:18px}
.kicker{font-size:11px;letter-spacing:.17em;color:#70d6c4;text-transform:uppercase}.hero-title{font-size:36px;font-weight:800;color:#f4f8fc;margin:6px 0}
div[data-testid="stMetric"]{background:#101e30;border:1px solid #263a51;padding:12px 15px;border-radius:12px}
</style>""",unsafe_allow_html=True)
TEAL="#69d5c0"; BLUE="#7ea9ff"; RED="#ff7f87"; GRID="#223247"
@st.cache_data
def demo(): return make_demo_prices(),make_demo_holdings()
dp,dh=demo()
if "prices" not in st.session_state: st.session_state.prices=dp
if "holdings" not in st.session_state: st.session_state.holdings=dh
p=st.session_state.prices; h=st.session_state.holdings
def hero(k,t,s): st.markdown(f'<div class="atlas-hero"><div class="kicker">{k}</div><div class="hero-title">{t}</div><div>{s}</div></div>',unsafe_allow_html=True)
def chart(fig,height=350):
    fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color="#dce6f2"),margin=dict(l=8,r=8,t=30,b=8),height=height,xaxis_gridcolor=GRID,yaxis_gridcolor=GRID)
    st.plotly_chart(fig,use_container_width=True)
def money(x): return f"₹{x:,.0f}"
st.sidebar.markdown("## ◈ ATLAS FINANCE"); st.sidebar.caption("FINANCIAL INTELLIGENCE WORKSTATION")
page=st.sidebar.radio("WORKSPACE",["Command Centre","Portfolio Intelligence","Equity Research","Quant Lab","Risk Lab","Data Workbench","Research Assistant"])
st.sidebar.divider(); st.sidebar.caption(f"{len(p):,} price observations · {len(h)} positions"); st.sidebar.caption("Hosted research prototype · Demo data is synthetic")
m=portfolio_metrics(h,p); r=risk_metrics(h,p)
if page=="Command Centre":
    hero("ATLAS FINANCE / COMMAND CENTRE","Your financial intelligence, connected.","Portfolio analytics, equity research, quantitative experiments and risk modelling.")
    a,b,c,d=st.columns(4); a.metric("Portfolio value",money(m["market_value"])); b.metric("Total P&L",money(m["pnl"]),f'{m["return_pct"]:+.2f}% on cost'); c.metric("Annualised volatility",f'{r["volatility"]:.1f}%'); d.metric("Largest position",f'{m["largest_weight"]:.1f}%')
    left,right=st.columns([1.5,1])
    with left: st.subheader("Portfolio trajectory"); chart(px.line(m["equity_curve"],x="date",y="value",color_discrete_sequence=[TEAL]),320)
    with right: st.subheader("Allocation map"); chart(px.pie(h.assign(cost_weight=h.quantity*h.avg_cost),names="symbol",values="cost_weight",hole=.65),320)
    st.subheader("Intelligence modules"); cols=st.columns(4)
    for col,(n,t,d) in zip(cols,[("01","Portfolio","Holdings, P&L and concentration"),("02","Equity Research","Fundamental peer comparison"),("03","Quant Lab","Strategy experiments"),("04","Risk Lab","Historical risk and scenarios")]):
        col.markdown(f"**{n} · {t}**"); col.caption(d)
    st.info("Use synthetic demo data initially, then import your own CSV files in Data Workbench.")
elif page=="Portfolio Intelligence":
    hero("MODULE 01 / PORTFOLIO","Understand what you own.","Position sizing, cost basis, performance and concentration diagnostics.")
    a,b,c,d=st.columns(4); a.metric("Market value",money(m["market_value"])); b.metric("Cost basis",money(m["cost_basis"])); c.metric("Unrealised P&L",money(m["pnl"]),f'{m["return_pct"]:+.2f}%'); d.metric("Positions",len(h))
    latest=p.sort_values("date").groupby("symbol").tail(1).set_index("symbol")["close"]; v=h.copy(); v["last_price"]=v.symbol.map(latest).fillna(v.avg_cost); v["market_value"]=v.quantity*v.last_price; v["pnl"]=v.market_value-v.quantity*v.avg_cost; v["return_pct"]=v.pnl/(v.quantity*v.avg_cost)*100
    st.subheader("Holdings"); st.dataframe(v,use_container_width=True,hide_index=True)
    left,right=st.columns(2)
    with left: chart(px.bar(v,x="symbol",y="market_value",color="return_pct",color_continuous_scale=["#ff7f87","#f2c879",TEAL]))
    with right:
        st.subheader("Risk snapshot"); st.metric("Annualised volatility",f'{r["volatility"]:.2f}%'); st.metric("Maximum drawdown",f'{r["max_drawdown"]:.2f}%'); st.metric("95% historical VaR",money(r["var_95"])); st.metric("95% expected shortfall",money(r["es_95"]))
elif page=="Equity Research":
    hero("MODULE 02 / EQUITY RESEARCH","Compare businesses, not just tickers.","Illustrative peer-comparison workbench; values are not current market data.")
    f=pd.DataFrame([["INFY","Infosys",162000,28000,.12,.28,.31,24.5,.03],["TCS","Tata Consultancy Services",255000,48000,.09,.26,.42,29,.01],["HDFCBANK","HDFC Bank",185000,72000,.16,.04,.19,18.8,0],["ICICIBANK","ICICI Bank",125000,51000,.18,.04,.21,17.2,0],["RELIANCE","Reliance Industries",93000,79000,.08,.12,.11,23,.35],["LT","Larsen & Toubro",28000,12500,.15,.14,.17,32,.08]],columns=["symbol","company","revenue_cr","net_income_cr","revenue_growth","net_margin","roe","pe","debt_equity"])
    selected=st.multiselect("Companies",f.symbol.tolist(),default=f.symbol.tolist()[:4]); x=f[f.symbol.isin(selected)]; st.dataframe(x,use_container_width=True,hide_index=True)
    if len(x)>1: chart(px.scatter(x,x="pe",y="roe",size="revenue_cr",color="symbol",hover_name="company"),380)
    st.warning("All included fundamentals are illustrative demo values. Do not use them for investment decisions.")
    st.caption("Framework: growth, profitability, valuation relative to this sample, and leverage. Sector differences and accounting quality are not adjusted.")
elif page=="Quant Lab":
    hero("MODULE 03 / QUANTITATIVE RESEARCH","Turn a hypothesis into a test.","Moving-average crossover backtest compared with buy-and-hold.")
    symbol=st.selectbox("Instrument",sorted(p.symbol.unique())); short=st.slider("Short moving average",3,60,15); long=st.slider("Long moving average",10,180,50)
    if short>=long: st.warning("Short moving average must be smaller than long moving average.")
    else:
        out=run_backtest(p[p.symbol==symbol],short,long); a,b,c,d=st.columns(4); a.metric("Strategy return",f'{out["strategy_return"]:+.2f}%'); b.metric("Buy & hold",f'{out["buy_hold_return"]:+.2f}%'); c.metric("Max drawdown",f'{out["max_drawdown"]:.2f}%'); d.metric("Entries",out["trades"])
        fig=go.Figure(); fig.add_trace(go.Scatter(x=out["curve"].date,y=out["curve"].strategy,name="Strategy",line=dict(color=TEAL))); fig.add_trace(go.Scatter(x=out["curve"].date,y=out["curve"].buy_hold,name="Buy & hold",line=dict(color=BLUE))); chart(fig,380); st.dataframe(out["trades_table"],use_container_width=True,hide_index=True)
    st.caption("Long-only, next-observation execution; excludes brokerage, taxes, slippage and market impact.")
elif page=="Risk Lab":
    hero("MODULE 04 / RISK ENGINEERING","Explore what can go wrong.","Historical risk estimates and Monte Carlo portfolio scenarios; not forecasts or guarantees.")
    a,b,c,d=st.columns(4); a.metric("Annualised volatility",f'{r["volatility"]:.2f}%'); b.metric("Max drawdown",f'{r["max_drawdown"]:.2f}%'); c.metric("95% VaR",money(r["var_95"])); d.metric("95% expected shortfall",money(r["es_95"]))
    horizon=st.slider("Simulation horizon (trading days)",20,252,126); sims=st.select_slider("Simulation paths",options=[500,1000,2500,5000],value=1000); mc=monte_carlo_paths(h,p,days=horizon,n_sims=sims); fig=go.Figure()
    for i in range(min(80,sims)): fig.add_trace(go.Scatter(y=mc["paths"][:,i],mode="lines",line=dict(width=.6,color="rgba(105,213,192,.12)"),showlegend=False,hoverinfo="skip"))
    fig.add_trace(go.Scatter(y=mc["p50"],name="Median",line=dict(color=TEAL,width=3))); fig.add_trace(go.Scatter(y=mc["p05"],name="5th percentile",line=dict(color=RED,dash="dash"))); fig.add_trace(go.Scatter(y=mc["p95"],name="95th percentile",line=dict(color=BLUE,dash="dash"))); chart(fig,400)
    st.write(f'Median ending value: **{money(mc["p50"][-1])}**'); st.write(f'5th–95th percentile: **{money(mc["p05"][-1])} – {money(mc["p95"][-1])}**')
    st.info("Simplified normal-return model; it does not capture fat tails, liquidity shocks or changing correlations.")
elif page=="Data Workbench":
    hero("MODULE 05 / DATA WORKBENCH","Bring your own financial data.","Upload, validate and use holdings and daily price history in this session.")
    st.markdown("Price CSV columns: date, symbol, close"); pf=st.file_uploader("Upload price history CSV",type=["csv"],key="pricecsv")
    if pf:
        try:
            candidate=load_prices_csv(pf); issues=validate_prices(candidate); st.write(f'{len(candidate):,} rows · {candidate.symbol.nunique()} symbols')
            if issues: st.error("\n".join(issues))
            elif st.button("Use uploaded prices",type="primary"): st.session_state.prices=candidate; st.rerun()
        except Exception as e: st.error(f"Could not parse price file: {e}")
    st.divider(); st.markdown("Holdings CSV columns: symbol, quantity, avg_cost"); hf=st.file_uploader("Upload holdings CSV",type=["csv"],key="holdingscsv")
    if hf:
        try:
            candidate_h=load_holdings_csv(hf); st.dataframe(candidate_h,use_container_width=True,hide_index=True)
            if st.button("Use uploaded holdings",type="primary"): st.session_state.holdings=candidate_h; st.rerun()
        except Exception as e: st.error(f"Could not parse holdings: {e}")
    st.subheader("Current data preview"); st.dataframe(st.session_state.prices.tail(20),use_container_width=True,hide_index=True)
    a,b=st.columns(2); a.download_button("Download prices",st.session_state.prices.to_csv(index=False).encode(),"atlas_prices.csv","text/csv"); b.download_button("Download holdings",st.session_state.holdings.to_csv(index=False).encode(),"atlas_holdings.csv","text/csv")
else:
    hero("MODULE 06 / RESEARCH ASSISTANT","Ask better financial questions.","A workspace-grounded research brief. No paid AI API is called in this prototype.")
    m=portfolio_metrics(st.session_state.holdings,st.session_state.prices); r=risk_metrics(st.session_state.holdings,st.session_state.prices); context=f'Portfolio value INR {m["market_value"]:.2f}; cost basis INR {m["cost_basis"]:.2f}; P&L INR {m["pnl"]:.2f}; return {m["return_pct"]:.2f}%; annualised volatility {r["volatility"]:.2f}%; max drawdown {r["max_drawdown"]:.2f}%; positions: {", ".join(st.session_state.holdings.symbol.tolist())}.'
    st.subheader("Workspace evidence"); st.code(context); question=st.text_area("Research question",placeholder="What are the main concentration and volatility risks?")
    if st.button("Generate analysis brief",type="primary",disabled=not question.strip()):
        brief=f"ATLAS FINANCE — RESEARCH BRIEF\n\nQUESTION\n{question}\n\nAVAILABLE EVIDENCE\n{context}\n\nLIMITATIONS\nMetrics describe loaded holdings and historical prices; they do not establish future performance. Live data, transactions, cash flows, benchmark data and investor constraints are not verified.\n"
        st.markdown(brief); st.download_button("Download research brief",brief.encode(),"atlas_research_brief.txt","text/plain")
st.divider(); st.caption("ATLAS FINANCE · Hosted research prototype · Synthetic demo data unless explicitly uploaded · Not investment advice")
