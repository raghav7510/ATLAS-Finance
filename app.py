from __future__ import annotations

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from atlas.engine import (
    make_demo_prices, make_demo_holdings, portfolio_metrics, risk_metrics,
    monte_carlo_paths, run_backtest, load_prices_csv, load_holdings_csv,
    validate_prices,
)

st.set_page_config(
    page_title="ATLAS Finance | Intelligence Terminal",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Visual system
# ---------------------------------------------------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
:root {
  --bg:#080d16; --panel:#0e1724; --panel2:#111e2d; --line:#203247;
  --muted:#8295aa; --text:#e9f0f7; --accent:#79e0c2; --blue:#83aaff;
}
html, body, [class*="css"] {font-family:'Manrope',sans-serif;}
.stApp {background:radial-gradient(ellipse at 78% -12%,#1a3045 0%,#0b1420 38%,#080d16 76%); color:var(--text);}
.block-container {max-width:1480px; padding-top:1.25rem; padding-bottom:3rem;}
[data-testid="stSidebar"] {background:#09121e; border-right:1px solid #1c2c3e;}
[data-testid="stSidebar"] .block-container {padding-top:1.5rem;}
[data-testid="stMetric"] {background:linear-gradient(145deg,#111f2f,#0d1826);border:1px solid #20354a;padding:16px 18px;border-radius:13px;}
[data-testid="stMetricLabel"] {color:#93a6ba;}
[data-testid="stMetricValue"] {color:#f2f7fb;font-weight:700;}
.stButton>button {border-radius:9px;border:1px solid #31516a;background:#14283a;color:#eaf4fb;font-weight:650;min-height:43px;}
.stButton>button[kind="primary"] {background:#79e0c2;color:#07151a;border:0;}
.stButton>button:hover {border-color:#79e0c2;color:#79e0c2;}
.stTabs [data-baseweb="tab-list"] {gap:8px;background:transparent;}
.stTabs [data-baseweb="tab"] {background:#101c2a;border:1px solid #22354a;border-radius:8px;padding:8px 15px;}
hr {border-color:#203247;}
.atlas-brand {display:flex;align-items:center;gap:11px;margin:0 0 26px 2px;}
.atlas-mark {width:37px;height:37px;border:1px solid #4c8d83;border-radius:11px;display:flex;align-items:center;justify-content:center;color:#79e0c2;font-size:21px;background:linear-gradient(145deg,#173a3a,#102234);}
.atlas-name {font-weight:800;letter-spacing:.12em;color:#f2f6fa;font-size:15px;}
.atlas-sub {font:10px 'DM Mono';letter-spacing:.16em;color:#6e879e;margin-top:2px;}
.eyebrow {font:11px 'DM Mono';letter-spacing:.18em;text-transform:uppercase;color:#79e0c2;}
.hero {border:1px solid #29445b;border-radius:22px;padding:44px 46px;background:linear-gradient(115deg,rgba(20,48,65,.97),rgba(12,24,39,.96) 60%,rgba(10,20,32,.98));position:relative;overflow:hidden;margin:8px 0 24px;}
.hero:after {content:'◈';position:absolute;right:6%;top:2%;font-size:210px;color:rgba(121,224,194,.045);line-height:1;}
.hero h1 {font-size:clamp(38px,5vw,64px);line-height:1.05;letter-spacing:-.055em;margin:15px 0 14px;color:#f4f8fb;font-weight:800;max-width:800px;}
.hero p {font-size:16px;line-height:1.75;color:#a9bbcc;max-width:710px;margin:0;}
.hero-foot {margin-top:28px;font:11px 'DM Mono';letter-spacing:.12em;color:#7690a7;}
.section-head {margin:26px 0 14px;}
.section-head .eyebrow {margin-bottom:6px;}
.section-head h2 {font-size:25px;letter-spacing:-.035em;margin:0;color:#edf4f9;}
.section-head p {color:#8da1b5;margin:5px 0 0;font-size:13px;}
.module-card {background:linear-gradient(145deg,#122234,#0d1825);border:1px solid #20384e;border-radius:15px;padding:19px 19px 17px;min-height:145px;}
.module-num {font:11px 'DM Mono';color:#79e0c2;letter-spacing:.12em;}
.module-title {font-size:17px;font-weight:750;color:#edf4fa;margin:10px 0 5px;}
.module-copy {font-size:12px;color:#8fa4b9;line-height:1.6;}
.status-pill {display:inline-block;border:1px solid #33566a;border-radius:100px;padding:6px 10px;font:10px 'DM Mono';letter-spacing:.08em;color:#a8c6d4;background:#102334;}
.status-empty {border-color:#536174;color:#aab7c5;background:#121d2a;}
.status-sim {border-color:#8a6c3c;color:#f0c986;background:#2a2115;}
.status-user {border-color:#367b68;color:#8ce3c7;background:#10271f;}
.note {border-left:2px solid #79e0c2;background:#0e1c29;padding:12px 15px;color:#9fb2c5;font-size:12px;border-radius:0 8px 8px 0;}
.smallmono {font:11px 'DM Mono';color:#7f94a9;letter-spacing:.06em;}
div[data-testid="stDataFrame"] {border:1px solid #203247;border-radius:10px;overflow:hidden;}
</style>
""", unsafe_allow_html=True)

ACCENT = "#79e0c2"
BLUE = "#83aaff"
RED = "#ff8992"
GRID = "#203247"

# ---------------------------------------------------------------------------
# Session state: start empty. Never present fabricated holdings as user data.
# ---------------------------------------------------------------------------
for key, default in {
    "prices": None,
    "holdings": None,
    "data_mode": "No data loaded",
    "active_page": "Overview",
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

def has_prices():
    return isinstance(st.session_state.prices, pd.DataFrame) and not st.session_state.prices.empty

def has_holdings():
    return isinstance(st.session_state.holdings, pd.DataFrame) and not st.session_state.holdings.empty

def ready_portfolio():
    return has_prices() and has_holdings()

def money(x):
    return f"₹{x:,.0f}"

def section(kicker, title, subtitle=""):
    st.markdown(
        f'<div class="section-head"><div class="eyebrow">{kicker}</div><h2>{title}</h2><p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )

def make_chart(fig, height=340):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Manrope", color="#c6d3df", size=11),
        margin=dict(l=8, r=8, t=28, b=8),
        height=height,
        xaxis_gridcolor=GRID,
        yaxis_gridcolor=GRID,
        legend=dict(orientation="h", y=1.08, x=0),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displaylogo": False})

def data_status():
    mode = st.session_state.data_mode
    if mode == "Simulated research data":
        return '<span class="status-pill status-sim">SIMULATED DATA</span>'
    if mode == "User-imported data":
        return '<span class="status-pill status-user">USER-IMPORTED DATA</span>'
    return '<span class="status-pill status-empty">AWAITING DATA</span>'

def require_portfolio():
    if not ready_portfolio():
        st.markdown(
            '<div class="note"><b>Portfolio analytics are unavailable.</b> Import both a holdings file and matching price history, or explicitly load the simulated research dataset. No portfolio values have been assumed.</div>',
            unsafe_allow_html=True,
        )
        return False
    return True

# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        '<div class="atlas-brand"><div class="atlas-mark">◈</div><div><div class="atlas-name">ATLAS FINANCE</div><div class="atlas-sub">INTELLIGENCE TERMINAL</div></div></div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="smallmono">WORKSPACE</div>', unsafe_allow_html=True)
    page = st.radio(
        "Navigation",
        ["Overview", "Portfolio", "Equity Research", "Quant Lab", "Risk Lab", "Data Studio", "Research Notes"],
        label_visibility="collapsed",
        index=["Overview", "Portfolio", "Equity Research", "Quant Lab", "Risk Lab", "Data Studio", "Research Notes"].index(st.session_state.active_page),
        key="nav_radio",
    )
    st.session_state.active_page = page
    st.divider()
    st.markdown('<div class="smallmono">DATA ENVIRONMENT</div>', unsafe_allow_html=True)
    st.markdown(data_status(), unsafe_allow_html=True)
    st.caption(f"Prices: {'loaded' if has_prices() else 'not loaded'}")
    st.caption(f"Holdings: {'loaded' if has_holdings() else 'not loaded'}")
    st.divider()
    st.caption("ATLAS / BUILD 0.2")
    st.caption("Research software · Not an execution venue")

# ---------------------------------------------------------------------------
# Overview / introduction
# ---------------------------------------------------------------------------
if page == "Overview":
    st.markdown(
        f"""
        <div class="hero">
          <div class="eyebrow">FINANCIAL INTELLIGENCE · RESEARCH · DECISION ENGINEERING</div>
          <h1>See the signal.<br>Understand the risk.<br>Make better decisions.</h1>
          <p>ATLAS is a financial intelligence workspace built to bring portfolio diagnostics, company research, quantitative testing and risk analysis into one disciplined environment.</p>
          <div class="hero-foot">A RESEARCH TERMINAL FOR THE MODERN FINTECH INVESTOR &nbsp; / &nbsp; {data_status()}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    section("THE PLATFORM", "One workspace. Multiple lenses.", "A connected set of research tools designed around evidence, not noise.")
    modules = [
        ("01", "Portfolio intelligence", "Holdings, exposure, performance, concentration and downside-risk diagnostics."),
        ("02", "Equity research", "A structured workspace for company fundamentals, valuation and peer analysis."),
        ("03", "Quantitative lab", "Test systematic hypotheses, inspect trade behaviour and compare against benchmarks."),
        ("04", "Risk engineering", "Historical risk measures, stress scenarios and distribution-aware portfolio analysis."),
    ]
    cols = st.columns(4)
    for col, (num, title, copy) in zip(cols, modules):
        with col:
            st.markdown(f'<div class="module-card"><div class="module-num">{num} / ATLAS</div><div class="module-title">{title}</div><div class="module-copy">{copy}</div></div>', unsafe_allow_html=True)
    section("GET STARTED", "Bring your own data", "Your workspace starts empty. Nothing is presented as your portfolio until you import it.")
    left, right = st.columns([1.15, 1])
    with left:
        st.markdown("**Connect a real portfolio dataset**")
        st.markdown("Upload holdings and daily prices in Data Studio. ATLAS will validate the files before enabling portfolio analytics.")
        if st.button("Open Data Studio", type="primary", key="intro_data"):
            st.session_state.active_page = "Data Studio"
            st.session_state.nav_radio = "Data Studio"
            st.rerun()
    with right:
        st.markdown("**Explore the interface first**")
        st.markdown("Load a clearly labelled simulated dataset if you want to inspect the analytics before importing your own information.")
        if st.button("Load simulated research data", key="intro_demo"):
            st.session_state.prices = make_demo_prices()
            st.session_state.holdings = make_demo_holdings()
            st.session_state.data_mode = "Simulated research data"
            st.rerun()
    st.markdown('<div class="note">Data integrity rule: simulated figures are never loaded automatically and are never labelled as your actual holdings. User-imported data and simulated data remain visibly distinguished.</div>', unsafe_allow_html=True)
    st.markdown("")
    st.markdown('<div class="smallmono">ATLAS FINANCE / PRIVATE RESEARCH WORKSPACE / 2026</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Portfolio
# ---------------------------------------------------------------------------
elif page == "Portfolio":
    section("01 / PORTFOLIO INTELLIGENCE", "Portfolio diagnostics", "A transparent view of holdings, exposure and historical behaviour.")
    if require_portfolio():
        p = st.session_state.prices
        h = st.session_state.holdings
        m = portfolio_metrics(h, p)
        r = risk_metrics(h, p)
        st.markdown(data_status(), unsafe_allow_html=True)
        a, b, c, d = st.columns(4)
        a.metric("Portfolio market value", money(m["market_value"]))
        b.metric("Unrealised P&L", money(m["pnl"]), f'{m["return_pct"]:+.2f}%')
        c.metric("Annualised volatility", f'{r["volatility"]:.2f}%')
        d.metric("Largest position", f'{m["largest_weight"]:.1f}%')
        section("EXPOSURE", "Holdings and allocation")
        latest = p.sort_values("date").groupby("symbol").tail(1).set_index("symbol")["close"]
        view = h.copy()
        view["last_price"] = view.symbol.map(latest).fillna(view.avg_cost)
        view["market_value"] = view.quantity * view.last_price
        view["cost_value"] = view.quantity * view.avg_cost
        view["unrealised_pnl"] = view.market_value - view.cost_value
        view["return_pct"] = view.unrealised_pnl / view.cost_value * 100
        view["weight_pct"] = view.market_value / view.market_value.sum() * 100
        x, y = st.columns([1.25, 1])
        with x:
            st.dataframe(view, use_container_width=True, hide_index=True)
        with y:
            make_chart(px.pie(view, names="symbol", values="market_value", hole=.68, color_discrete_sequence=[ACCENT, BLUE, "#d9b36c", "#a78bfa", "#e28a9a", "#7da7c7"]), 330)
        section("DOWNSIDE PROFILE", "Historical risk estimates", "Estimates are based only on the imported or explicitly simulated price sample.")
        a, b, c = st.columns(3)
        a.metric("Maximum drawdown", f'{r["max_drawdown"]:.2f}%')
        b.metric("Historical VaR · 95%", money(r["var_95"]))
        c.metric("Expected shortfall · 95%", money(r["es_95"]))
        st.markdown('<div class="note">These are historical estimates, not forecasts. They are sensitive to the selected time window, missing observations and portfolio-weight assumptions.</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Equity Research
# ---------------------------------------------------------------------------
elif page == "Equity Research":
    section("02 / EQUITY RESEARCH", "Company research workspace", "A structured research surface. No fabricated fundamentals or stale market prices are displayed.")
    st.markdown('<div class="note"><b>Data connection not configured.</b> ATLAS currently has no verified fundamental-data provider. This module will not invent revenue, earnings, valuation or analyst-consensus figures.</div>', unsafe_allow_html=True)
    st.markdown("")
    ticker = st.text_input("Company ticker / NSE symbol", placeholder="e.g. INFY, TCS, ICICIBANK").strip().upper()
    if ticker:
        st.markdown(f"### Research dossier · {ticker}")
        st.info("Company identity and current financial statements require a verified market-data source. Provider integration is the next engineering step.")
        st.markdown("**Research checklist**")
        st.markdown("- Business model and segment economics\n- Revenue growth and earnings quality\n- Operating cash flow versus reported profit\n- Return on invested capital and capital intensity\n- Balance sheet, debt maturity and contingent liabilities\n- Promoter / institutional ownership and pledge\n- Valuation versus history and comparable businesses\n- Key catalysts, disconfirming evidence and downside cases")
    else:
        st.markdown("**Research protocol**")
        st.markdown("Select a company symbol to open a structured diligence checklist. Verified financial metrics will appear only after a data provider is connected.")

# ---------------------------------------------------------------------------
# Quant Lab
# ---------------------------------------------------------------------------
elif page == "Quant Lab":
    section("03 / QUANTITATIVE LAB", "Strategy research", "Inspect a systematic rule against the same underlying price series.")
    if not has_prices():
        st.info("Load price history in Data Studio to enable strategy testing.")
    else:
        p = st.session_state.prices
        symbols = sorted(p.symbol.unique())
        symbol = st.selectbox("Instrument", symbols)
        short = st.slider("Short moving average", 3, 60, 15)
        long = st.slider("Long moving average", 10, 180, 50)
        if short >= long:
            st.warning("The short window must be smaller than the long window.")
        else:
            out = run_backtest(p[p.symbol == symbol], short, long)
            a, b, c, d = st.columns(4)
            a.metric("Strategy return", f'{out["strategy_return"]:+.2f}%')
            b.metric("Buy & hold return", f'{out["buy_hold_return"]:+.2f}%')
            c.metric("Maximum drawdown", f'{out["max_drawdown"]:.2f}%')
            d.metric("Entries", out["trades"])
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=out["curve"].date, y=out["curve"].strategy, name="Strategy", line=dict(color=ACCENT, width=2)))
            fig.add_trace(go.Scatter(x=out["curve"].date, y=out["curve"].buy_hold, name="Buy & hold", line=dict(color=BLUE, width=2)))
            make_chart(fig, 390)
            st.subheader("Trade log")
            st.dataframe(out["trades_table"], use_container_width=True, hide_index=True)
            st.markdown('<div class="note">Prototype limitation: this backtest excludes brokerage, taxes, slippage, market impact, corporate actions and survivorship bias. It is not execution-ready evidence.</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Risk Lab
# ---------------------------------------------------------------------------
elif page == "Risk Lab":
    section("04 / RISK ENGINEERING", "Risk and scenario analysis", "Historical estimates and simplified distribution scenarios.")
    if require_portfolio():
        p = st.session_state.prices
        h = st.session_state.holdings
        r = risk_metrics(h, p)
        a, b, c, d = st.columns(4)
        a.metric("Annualised volatility", f'{r["volatility"]:.2f}%')
        b.metric("Maximum drawdown", f'{r["max_drawdown"]:.2f}%')
        c.metric("95% historical VaR", money(r["var_95"]))
        d.metric("95% expected shortfall", money(r["es_95"]))
        horizon = st.slider("Scenario horizon · trading days", 20, 252, 126)
        sims = st.select_slider("Number of paths", options=[500, 1000, 2500, 5000], value=1000)
        mc = monte_carlo_paths(h, p, days=horizon, n_sims=sims)
        fig = go.Figure()
        for i in range(min(70, sims)):
            fig.add_trace(go.Scatter(y=mc["paths"][:, i], mode="lines", line=dict(width=.55, color="rgba(121,224,194,.13)"), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(y=mc["p50"], name="Median", line=dict(color=ACCENT, width=3)))
        fig.add_trace(go.Scatter(y=mc["p05"], name="5th percentile", line=dict(color=RED, dash="dash")))
        fig.add_trace(go.Scatter(y=mc["p95"], name="95th percentile", line=dict(color=BLUE, dash="dash")))
        make_chart(fig, 410)
        st.markdown('<div class="note">Monte Carlo is a simplified normal-return model. It does not model fat tails, volatility clustering, liquidity shocks or time-varying correlations.</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Data Studio
# ---------------------------------------------------------------------------
elif page == "Data Studio":
    section("05 / DATA STUDIO", "Connect your financial data", "Import, validate and inspect the data before using it in analytical modules.")
    st.markdown(data_status(), unsafe_allow_html=True)
    left, right = st.columns(2)
    with left:
        st.markdown("### Holdings file")
        st.caption("Required columns: symbol, quantity, avg_cost")
        hf = st.file_uploader("Upload holdings CSV", type=["csv"], key="holdings_upload")
        if hf:
            try:
                candidate = load_holdings_csv(hf)
                st.dataframe(candidate, use_container_width=True, hide_index=True)
                if st.button("Validate and load holdings", type="primary"):
                    st.session_state.holdings = candidate
                    st.session_state.data_mode = "User-imported data"
                    st.success("Holdings loaded.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Holdings validation failed: {exc}")
    with right:
        st.markdown("### Price history file")
        st.caption("Required columns: date, symbol, close")
        pf = st.file_uploader("Upload daily price history CSV", type=["csv"], key="prices_upload")
        if pf:
            try:
                candidate = load_prices_csv(pf)
                issues = validate_prices(candidate)
                st.write(f'{len(candidate):,} rows · {candidate.symbol.nunique()} symbols')
                if issues:
                    st.error("\n".join(issues))
                else:
                    st.success("Price history passed basic validation.")
                    if st.button("Validate and load prices", type="primary"):
                        st.session_state.prices = candidate
                        st.session_state.data_mode = "User-imported data"
                        st.success("Price history loaded.")
                        st.rerun()
            except Exception as exc:
                st.error(f"Price validation failed: {exc}")
    st.divider()
    st.markdown("### Dataset controls")
    st.caption("Simulated data is optional and clearly marked. It is never loaded automatically.")
    if st.button("Load simulated research dataset"):
        st.session_state.prices = make_demo_prices()
        st.session_state.holdings = make_demo_holdings()
        st.session_state.data_mode = "Simulated research data"
        st.success("Simulated dataset loaded and labelled.")
        st.rerun()
    if st.button("Clear workspace data"):
        st.session_state.prices = None
        st.session_state.holdings = None
        st.session_state.data_mode = "No data loaded"
        st.rerun()
    if has_prices():
        st.markdown("**Loaded price sample**")
        st.dataframe(st.session_state.prices.head(12), use_container_width=True, hide_index=True)
    if has_holdings():
        st.markdown("**Loaded holdings**")
        st.dataframe(st.session_state.holdings, use_container_width=True, hide_index=True)
    st.markdown('<div class="note">Uploads are currently session-scoped and are not stored in a persistent database. A Streamlit session restart may clear imported data.</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Research Notes
# ---------------------------------------------------------------------------
elif page == "Research Notes":
    section("06 / RESEARCH NOTES", "Build an investment case", "A structured note template for recording evidence, thesis and disconfirming signals.")
    with st.form("research_note"):
        ticker = st.text_input("Company / instrument", placeholder="NSE symbol")
        thesis = st.text_area("Investment thesis", height=120, placeholder="What is the market misunderstanding?")
        evidence = st.text_area("Supporting evidence", height=120, placeholder="Financials, cash flow, industry structure, management execution...")
        risks = st.text_area("Key risks and disconfirming evidence", height=100)
        horizon = st.selectbox("Research horizon", ["Short term", "1–2 years", "3–5 years", "5+ years"])
        submitted = st.form_submit_button("Generate research note", type="primary")
    if submitted:
        note = f"""ATLAS FINANCE — RESEARCH NOTE

Instrument: {ticker or 'Not specified'}
Research horizon: {horizon}

THESIS
{thesis or 'Not yet documented.'}

SUPPORTING EVIDENCE
{evidence or 'Not yet documented.'}

RISKS / DISCONFIRMING EVIDENCE
{risks or 'Not yet documented.'}

STATUS
Research draft. Claims and source documents require independent verification.
"""
        st.text_area("Research note output", note, height=360)
        st.download_button("Download research note", note.encode("utf-8"), "atlas_research_note.txt", "text/plain")

st.divider()
st.markdown('<div class="smallmono">ATLAS FINANCE / DECISION ENGINEERING / RESEARCH SOFTWARE — NOT A BROKER OR INVESTMENT ADVISER</div>', unsafe_allow_html=True)
