from __future__ import annotations
from datetime import datetime, timezone
from html import escape as html_escape
import hashlib
import json
import os
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from atlas.market_data import MarketDataError, YahooFinanceProvider, latest_raw_close_prices, adjusted_close_series, corporate_action_events
from atlas.instrument_mapping import fetch_mapped_batch_history, fetch_mapped_history, yahoo_route_label
from atlas.universe_registry import load_universe_snapshot, pricing_universe
from atlas.quote_coverage import quote_coverage_summary
from atlas.market_analytics import market_breadth, sector_performance
from atlas.technical import calculate_indicators
from atlas.fundamentals import FundamentalsError, YahooFundamentalsProvider, calculate_fundamental_metrics
from atlas.fundamental_scanner import run_fundamental_scan, filter_fundamental_results, MAX_COMPANIES_PER_RUN
from atlas.sector_screening import applicable_metrics
from atlas.financial_sector import calculate_bank_metrics, calculate_nbfc_metrics, filter_banks, filter_nbfcs, FinancialSectorError
from atlas.operating_metrics import normalise_operating_metrics, latest_observations, comparable_observations, OperatingMetricError
from atlas.ledger import LedgerError, normalise_ledger, portfolio_valuation, process_ledger, xirr
from atlas.auth import authentication_required, authenticated_subject, get_setting
from atlas.portfolio_store import (
    PortfolioStoreError, persist_ledger_import, persist_holdings_snapshot, list_holdings_snapshots, load_verified_nse_corporate_actions, save_watchlist, save_scan,
    save_alert, save_research_note, list_watchlists, list_saved_scans,
    list_alerts, list_research_notes, list_statement_rows, record_alert_evaluation, delete_user_workspace,
)
from atlas.alerts import AlertEvaluationError, evaluate_price_alert
from atlas.corporate_action_accounting import CorporateActionAccountingError
from atlas.scanner import scan_technical_universe

st.set_page_config(page_title="ATLAS Finance | Indian Equity Intelligence",page_icon="◈",layout="wide",initial_sidebar_state="collapsed")

# Streamlit Community Cloud secrets are not automatically exposed as environment variables.
# Bridge only named runtime secrets into the process environment for the data-access modules.
for _secret_name in ("ATLAS_APP_DATABASE_URL", "ATLAS_CORPORATE_ACTIONS_DATABASE_URL"):
    _secret_value = get_setting(_secret_name)
    if _secret_value:
        os.environ[_secret_name] = str(_secret_value)

AUTH_REQUIRED = authentication_required()
AUTHENTICATED_USER_ID = None
if AUTH_REQUIRED:
    try:
        _atlas_user = st.user
        AUTHENTICATED_USER_ID = authenticated_subject(_atlas_user)
    except Exception as exc:
        st.error(f"Authentication is required but the OIDC configuration is invalid: {exc}")
        st.stop()
    if AUTHENTICATED_USER_ID is None:
        st.title("ATLAS Finance — private workspace")
        st.write("Sign in to access private portfolios, saved research and personal alerts.")
        if st.button("Sign in securely", type="primary"):
            st.login()
        st.stop()

if AUTH_REQUIRED and AUTHENTICATED_USER_ID:
    st.sidebar.caption("Authenticated private workspace")
    st.sidebar.button("Sign out", on_click=st.logout, key="atlas_sign_out")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&family=Sora:wght@500;600;700;800&display=swap');
:root{--bg:#080e19;--panel:#101c2d;--panel2:#14243a;--line:#273953;--muted:#92a2bb;--blue:#91a9ff;--green:#40d6ad;--red:#ff7888}
html,body,[class*="css"]{font-family:Manrope,sans-serif}
.stApp{background:radial-gradient(ellipse at 78% 0%,#233c702b,transparent 34%),var(--bg);color:#eef3fb}
.block-container{max-width:1500px;padding:1rem clamp(1rem,4vw,4rem) 2.5rem}
header[data-testid="stHeader"]{background:transparent;height:2.4rem}
#MainMenu,footer{visibility:hidden}
.brandbar{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line);padding:7px 0 17px;margin-bottom:17px}
.brand{font:800 21px Sora;letter-spacing:-.06em;color:#f6f8ff}.brand-mark{display:inline-grid;place-items:center;width:35px;height:35px;border:1px solid #829bff;border-radius:10px;color:#a8b9ff;margin-right:10px}
.brand small{font:10px 'DM Mono';letter-spacing:.15em;color:#91a0bb;margin-left:7px}
.meta{font:10px 'DM Mono';letter-spacing:.14em;color:#9aadd1}.status-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--blue);margin-right:8px}
div[data-testid="stHorizontalBlock"]{gap:10px}
.navbtn .stButton button{height:43px;width:100%;border-radius:8px;border:1px solid transparent;background:transparent;color:#9eacc4;font:600 12px Manrope;white-space:nowrap}
.navbtn.active .stButton button{background:#172945;border-color:#354e78;color:#f4f7ff}
.navbtn .stButton button:hover{border-color:#6e87c4;color:white}
.cta .stButton button{background:#5979e8;border:1px solid #5979e8;color:white;font-weight:800}
.hero{padding:clamp(25px,4vw,48px);border:1px solid #2b4162;border-radius:17px;background:linear-gradient(112deg,#172b48,#0d192a 78%);margin:10px 0 25px}
.eyebrow{font:10px 'DM Mono';letter-spacing:.16em;color:#93aaff;text-transform:uppercase}
.hero h1{font:800 clamp(34px,5vw,61px)/1.08 Sora;letter-spacing:-.065em;margin:16px 0;color:#f4f7ff}
.hero h1 em,.section-title em{font-style:normal;color:#9aafff}
.hero p{color:#aab8cf;max-width:760px;line-height:1.85;font-size:14px;margin-bottom:20px}
.section-title{font:700 clamp(24px,3vw,35px) Sora;letter-spacing:-.045em;margin:6px 0 10px;color:#f2f5fc}
.section-copy{color:#9aaac2;line-height:1.8;font-size:13px;max-width:850px}
.panel{background:linear-gradient(145deg,#142239,#0d1828);border:1px solid var(--line);border-radius:13px;padding:19px 20px;margin-bottom:14px}
.panel h3{font:700 16px Sora;margin:7px 0 12px;color:#f1f5fc}
.metric{background:linear-gradient(145deg,#14243a,#0e1a2a);border:1px solid var(--line);border-radius:11px;padding:15px;min-height:104px}
.metric .label{font:10px 'DM Mono';letter-spacing:.1em;color:#95a5bf}
.metric .value{font:700 clamp(18px,2vw,25px) Sora;margin:9px 0 4px;color:#f5f7fc}
.metric .sub{font-size:10px;color:#899bb8}
div[data-testid="stMetric"]{background:#101e30;border:1px solid var(--line);padding:13px 15px;border-radius:10px}
div[data-testid="stFileUploader"]{background:#101d30;border:1px dashed #526a94;border-radius:12px;padding:12px}
div[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:9px}
.stButton button,.stDownloadButton button{border-radius:8px;border:1px solid #34496b;background:#172842;color:#eff4ff;font-weight:700}
.stButton button[kind="primary"]{background:#5979e8;border-color:#5979e8}
div[data-testid="stAlert"]{border-radius:9px}
hr{border-color:#263650}
.footer{border-top:1px solid var(--line);margin-top:38px;padding:24px 0 4px;color:#8191aa;font:10px 'DM Mono'}
.footerline{display:flex;justify-content:space-between;gap:15px;flex-wrap:wrap}
.smallnote{font-size:10px;color:#8191aa;line-height:1.7}
.tag{display:inline-block;border:1px solid #34486b;border-radius:20px;padding:5px 9px;color:#b0c0df;font:9px 'DM Mono';margin:3px 5px 3px 0}
.atlas-market-tape{position:fixed!important;top:0!important;left:0!important;right:0!important;z-index:100000!important;height:42px;overflow:hidden;display:flex;align-items:center;background:rgba(7,12,21,.985);border-bottom:1px solid #263247;box-shadow:0 5px 20px rgba(0,0,0,.28)}
.market-tape-track{display:flex;width:max-content;min-width:max-content;animation:atlas-tape-scroll 300s linear infinite;will-change:transform}
.market-tape-group{display:flex;align-items:center;flex:0 0 auto}
.market-tape-item{height:42px;min-width:max-content;display:inline-flex;align-items:center;gap:10px;padding:0 19px;border-right:1px solid #1d293a;color:#9eabc0;font:11px 'DM Mono',monospace;white-space:nowrap}
.market-tape-item b{color:#e6ebf5;font-size:10px;letter-spacing:.035em;font-weight:700}
.market-tape-item strong{color:#aeb9cb;font-size:10px;font-weight:500}
.market-tape-item em{font-style:normal;font-size:10px;font-weight:700}
.market-tape-item .positive{color:#37c99b}.market-tape-item .negative{color:#ee7581}
.atlas-market-tape:hover .market-tape-track{animation-play-state:paused}
@keyframes atlas-tape-scroll{from{transform:translateX(0)}to{transform:translateX(-50%)}}
@media(prefers-reduced-motion:reduce){.market-tape-track{animation:none!important}.atlas-market-tape{overflow-x:auto}}
.floating-pulse{position:fixed;right:22px;top:92px;bottom:auto;z-index:9999;background:rgba(13,25,42,.96);border:1px solid #526b9b;box-shadow:0 14px 45px #0008;border-radius:13px;padding:12px 15px;min-width:245px;backdrop-filter:blur(16px)}.floating-pulse .fp-head{font:9px 'DM Mono';letter-spacing:.13em;color:#a7baff;margin-bottom:9px}.floating-pulse .fp-row{display:flex;justify-content:space-between;gap:18px;padding:5px 0;border-top:1px solid #263650;font:10px 'DM Mono';color:#dce5f7}.floating-pulse .fp-up{color:#40d6ad}.floating-pulse .fp-down{color:#ff7888}.floating-pulse .fp-foot{font:8px 'DM Mono';color:#8292ad;margin-top:7px}
</style>
<link rel="stylesheet" href="app/static/atlas.css">
""",unsafe_allow_html=True)

def money(v):
    return "₹"+format(float(v),",.2f")
def metric(label,value,sub=""):
    safe = tuple(html_escape(str(item), quote=True) for item in (label, value, sub))
    st.markdown(f'<div class="metric"><div class="label">{safe[0]}</div><div class="value">{safe[1]}</div><div class="sub">{safe[2]}</div></div>',unsafe_allow_html=True)
def hero(k,title,desc):
    safe_title = html_escape(str(title), quote=True).replace("&lt;em&gt;", "<em>").replace("&lt;/em&gt;", "</em>")
    st.markdown(f'<div class="hero"><div class="eyebrow">{html_escape(str(k), quote=True)}</div><h1>{safe_title}</h1><p>{html_escape(str(desc), quote=True)}</p></div>',unsafe_allow_html=True)
def heading(title,desc=None):
    st.markdown(f'<div class="section-title">{html_escape(str(title), quote=True)}</div>',unsafe_allow_html=True)
    if desc: st.markdown(f'<div class="section-copy">{html_escape(str(desc), quote=True)}</div>',unsafe_allow_html=True)
def panel_open(k,t):
    st.markdown(f'<div class="panel"><div class="eyebrow">{html_escape(str(k), quote=True)}</div><h3>{html_escape(str(t), quote=True)}</h3>',unsafe_allow_html=True)
def panel_close(): st.markdown('</div>',unsafe_allow_html=True)

# The application universe is loaded only from a validated, persisted NIFTY 500 snapshot.
# No static NIFTY 50 fallback is used when the source snapshot is missing or invalid.
try:
    _atlas_universe_snapshot = load_universe_snapshot()
    _atlas_pricing_members = pricing_universe(_atlas_universe_snapshot)
    NIFTY_UNIVERSE = [
        (str(row.symbol), str(row.symbol) + ".NS")
        for row in _atlas_pricing_members.itertuples(index=False)
    ]
    SYMBOL_TO_ISIN = {
        str(row.symbol): str(row.isin)
        for row in _atlas_pricing_members.itertuples(index=False)
        if pd.notna(row.isin) and str(row.isin).strip()
    }
    NIFTY_UNIVERSE_ERROR = None
except (FileNotFoundError, ValueError, KeyError, OSError) as _universe_error:
    NIFTY_UNIVERSE = []
    SYMBOL_TO_ISIN = {}
    NIFTY_UNIVERSE_ERROR = str(_universe_error)

INDEX_SYMBOLS=[("NIFTY 50","^NSEI"),("BANK NIFTY","^NSEBANK"),("SENSEX","^BSESN")]
@st.cache_data(ttl=300,show_spinner=False)
def fetch_index_history(period="1mo"):
    provider=YahooFinanceProvider()
    try:
        history=provider.get_history("^NSEI",period=period,interval="1d")
        return adjusted_close_series(history.frame)
    except MarketDataError:
        # Benchmark total-return analysis must not silently substitute raw close.
        return pd.Series(dtype=float)

@st.cache_data(ttl=900,show_spinner=False)
def fetch_portfolio_history(symbols):
    """Fetch adjusted closes only; raw-close substitution is prohibited here."""
    requested={"NIFTY 50":"^NSEI"}
    requested.update({
        str(sym).strip().upper():str(sym).strip().upper()
        for sym in symbols if str(sym).strip()
    })
    if not requested:
        return pd.DataFrame()
    histories=fetch_mapped_batch_history(
        YahooFinanceProvider(), requested, period="1y", interval="1d"
    )
    columns={}
    excluded={}
    for instrument,history in histories.items():
        try:
            columns[instrument]=adjusted_close_series(history.frame)
        except MarketDataError as exc:
            excluded[instrument]=str(exc)
    for instrument in requested:
        if instrument not in histories:
            excluded[instrument]="Price history unavailable from the configured provider."
    if not columns:
        result=pd.DataFrame()
        result.attrs["excluded_symbols"]=excluded
        result.attrs["requested_symbols"]=list(requested)
        return result
    result=pd.DataFrame(columns).sort_index().dropna(axis=1,how="all").dropna(how="all")
    result.attrs["excluded_symbols"]=excluded
    result.attrs["requested_symbols"]=list(requested)
    return result


@st.cache_data(ttl=300,show_spinner=False)
def fetch_alert_observations(symbols):
    requested={str(symbol).strip().upper():str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()}
    histories=fetch_mapped_batch_history(
        YahooFinanceProvider(), requested, period="5d", interval="1d", batch_size=50
    )
    observations={}
    for symbol, history in histories.items():
        close=pd.to_numeric(history.frame["close"],errors="coerce").dropna()
        if close.empty:
            continue
        prior=float(close.iloc[-2]) if len(close)>=2 else np.nan
        last=float(close.iloc[-1])
        observations[symbol]={
            "price":last,
            "daily_change_pct":(last/prior-1)*100 if pd.notna(prior) and prior>0 else np.nan,
            "as_of":pd.Timestamp(close.index[-1]).isoformat(),
            "provider":history.provenance.provider,
            "data_status":history.provenance.data_status,
            "exchange_authorised":history.provenance.is_exchange_authorised,
        }
    return observations


@st.cache_data(ttl=900,show_spinner=False)
def fetch_portfolio_mark_prices(symbols):
    """Return raw (unadjusted) close prices for current ledger valuation."""
    requested={
        str(sym).strip().upper():str(sym).strip().upper()
        for sym in symbols if str(sym).strip()
    }
    if not requested:
        return {}, None
    histories=fetch_mapped_batch_history(
        YahooFinanceProvider(), requested, period="5d", interval="1d"
    )
    prices=latest_raw_close_prices(histories)
    as_of=max(
        (pd.Timestamp(history.provenance.as_of) for history in histories.values()),
        default=None,
    )
    return prices, as_of


@st.cache_data(ttl=21600,show_spinner=False)
def fetch_fundamental_statements(symbol,frequency="annual"):
    return YahooFundamentalsProvider().get_statements(symbol,frequency=frequency)

@st.cache_data(ttl=21600,show_spinner=False)
def fetch_fundamental_scan(symbol_pairs,frequency="annual",metadata_rows=()):
    """Cached, bounded fundamental scan; each company failure is isolated."""
    metadata={
        symbol: {"Sector": sector, "Industry": industry}
        for symbol, sector, industry in metadata_rows
    }
    return run_fundamental_scan(
        dict(symbol_pairs), frequency=frequency, company_metadata=metadata
    )

@st.cache_data(ttl=21600,show_spinner=False)
def fetch_scanner_histories(symbols):
    """Fetch one year of daily bars for an explicitly requested scanner run."""
    requested={
        str(symbol).strip().upper():str(symbol).strip().upper()
        for symbol in symbols if str(symbol).strip()
    }
    if not requested:
        return {}
    histories=fetch_mapped_batch_history(
        YahooFinanceProvider(), requested, period="1y", interval="1d", batch_size=50
    )
    return {instrument:history.frame for instrument,history in histories.items()}


@st.cache_data(ttl=1800,show_spinner=False)
def fetch_stock_history(symbol,period="2y"):
    return fetch_mapped_history(
        YahooFinanceProvider(), symbol, period=period, interval="1d"
    )

@st.cache_data(ttl=900,show_spinner=False)
def fetch_market_quotes():
    # Use the persisted, reconciled NIFTY 500 snapshot when present. Until a
    # verified snapshot is deployed, retain the clearly bounded NIFTY 50 fallback.
    mapping=INDEX_SYMBOLS+[(s,t) for s,t in NIFTY_UNIVERSE]
    sector_by_symbol={}
    universe_name="NIFTY 500 unavailable"
    snapshot_date=None
    universe_status=(
        f"NIFTY 500 snapshot unavailable · {NIFTY_UNIVERSE_ERROR or 'no reconciled instruments'}"
    )
    try:
        snapshot=load_universe_snapshot()
        eligible=pricing_universe(snapshot)
        mapping=INDEX_SYMBOLS+[
            (str(row.symbol), str(row.symbol)+".NS")
            for row in eligible.itertuples(index=False)
        ]
        sector_by_symbol={
            str(row.symbol): str(row.industry).strip()
            for row in eligible.itertuples(index=False)
            if pd.notna(row.industry) and str(row.industry).strip()
        }
        universe_name="NIFTY 500"
        snapshot_date=snapshot.manifest["snapshot_date"]
        universe_status=(
            f"NIFTY 500 snapshot {snapshot_date} · "
            f"{len(eligible)} reconciled instruments · {snapshot.freshness}"
        )
    except (FileNotFoundError, ValueError, KeyError, OSError) as exc:
        universe_status=f"NIFTY 500 snapshot invalid · {exc}"

    provider=YahooFinanceProvider()
    # Intraday requests remain limited to a bounded 50-symbol subset of the
    # validated membership file. The full reconciled universe uses daily bars.
    intraday_instruments=dict(INDEX_SYMBOLS+[(s,t) for s,t in NIFTY_UNIVERSE[:50]])
    daily_instruments=dict(mapping)
    intraday=fetch_mapped_batch_history(
        provider, intraday_instruments, period="5d", interval="5m", batch_size=50
    )
    daily=fetch_mapped_batch_history(
        provider, daily_instruments, period="5d", interval="1d", batch_size=50
    )
    records=[]
    for name,ticker in mapping:
        fast=intraday.get(name)
        slow=daily.get(name)
        fast_close=fast.frame["close"].dropna() if fast is not None else pd.Series(dtype=float)
        slow_close=slow.frame["close"].dropna() if slow is not None else pd.Series(dtype=float)
        if len(fast_close)>=2:
            selected=fast
            last=float(fast_close.iloc[-1]); stamp=fast_close.index[-1]
            feed="Yahoo Finance · 5-minute interval · third-party"
            base=float(slow_close.iloc[-2]) if len(slow_close)>=2 else float(fast_close.iloc[-2])
        elif len(slow_close)>=1:
            selected=slow
            last=float(slow_close.iloc[-1]); stamp=slow_close.index[-1]
            feed="Yahoo Finance · daily · third-party"
            base=float(slow_close.iloc[-2]) if len(slow_close)>=2 else last
        else:
            records.append({
                "Instrument":name,"Price":np.nan,"Change":np.nan,"Change %":np.nan,
                "As of":pd.NaT,"Feed":"Unavailable","Provider":"Yahoo Finance",
                "Yahoo ticker":None,"Ticker route":"Unavailable",
                "Data status":"Unavailable","Exchange authorised":False,
                "Universe":universe_status,"Sector":sector_by_symbol.get(name,"Unclassified"),
            })
            continue
        source_ticker=selected.symbol
        route_status=yahoo_route_label(ticker, source_ticker)
        records.append({
            "Instrument":name,"Price":last,"Change":last-base,
            "Change %":(last/base-1)*100 if base else np.nan,
            "As of":stamp,"Feed":feed,"Provider":"Yahoo Finance",
            "Yahoo ticker":source_ticker,"Ticker route":route_status,
            "Data status":"Third-party; delayed/EOD or intraday interval, not guaranteed real-time",
            "Exchange authorised":False,"Universe":universe_status,
            "Sector":sector_by_symbol.get(name,"Unclassified"),
        })
    return pd.DataFrame(records)

def demo_holdings():
    return pd.DataFrame([["RELIANCE",12,1280,1420],["HDFCBANK",20,1680,1740],["INFY",25,1550,1610],["ICICIBANK",15,1220,1300],["TCS",8,3900,3820],["ITC",50,430,410],["SBIN",30,790,845]],columns=["Symbol","Quantity","AverageCost","CurrentPrice"])

def _column_key(value):
    import re
    return re.sub(r"[^a-z0-9]+","",str(value).strip().lower())

def import_holdings(raw, mapping=None):
    if raw is None or raw.empty: raise ValueError("The selected worksheet is empty.")
    x=raw.copy()
    # Broker exports often contain title, account and summary rows above the real table.
    # Detect a header row from cell contents instead of assuming Excel row 1 is the header.
    if all(str(c).startswith("Unnamed:") for c in x.columns):
        x=x.dropna(axis=1,how="all")
        x.columns=[str(c) for c in x.columns]
    original=list(x.columns)
    norm={c:_column_key(c) for c in original}
    aliases={
      "symbol":["symbol","ticker","stock","instrument","tradingsymbol","security","company","companyname","stockname","scrip","scripname","securityname","instrumentname","asset","assetname","nsecode","bsecode"],
      "quantity":["quantity","qty","shares","units","netquantity","netqty","holdingqty","holdingquantity","totalqty","freequantity","sellablequantity","balanceqty","noofshares","numberofshares","quantityavailable","availablequantity"],
      "avg":["averagecost","avgcost","averageprice","avgprice","buyprice","costprice","purchaseprice","averagebuyprice","buyavgprice","avgpurchaseprice"],
      "price":["currentprice","ltp","lastprice","marketprice","price","close","closingprice","lasttradedprice","previousclosingprice","prevclosingprice"],
      "value":["marketvalue","currentvalue","holdingvalue","value","currentmarketvalue","marketworth"],
      "invested":["investedvalue","costvalue","totalcost","buyvalue","investmentvalue","purchasevalue","investedamount","totalinvestment"]}
    chosen={}
    if mapping:
        chosen={k:v for k,v in mapping.items() if v in original}
    for key,choices in aliases.items():
        if key not in chosen:
            chosen[key]=next((c for c in original if norm[c] in {_column_key(z) for z in choices}),None)
    if not chosen.get("symbol") or not chosen.get("quantity"):
        raise ValueError("Could not identify stock and quantity columns. Detected columns: "+", ".join(map(str,original))+".")
    def numeric(value):
        if pd.isna(value): return np.nan
        text=str(value).strip().replace(",","").replace("₹","").replace("$","").replace("INR","")
        if text in {"","-","—","NA","N/A","None","nan"}: return np.nan
        if text.startswith("(") and text.endswith(")"): text="-"+text[1:-1]
        return pd.to_numeric(text,errors="coerce")
    rows=[]; issues=[]
    for i,(_,r) in enumerate(x.iterrows()):
        raw_sym=r[chosen["symbol"]]
        sym="" if pd.isna(raw_sym) else str(raw_sym).strip().upper()
        q=numeric(r[chosen["quantity"]])
        def val(k): return numeric(r[chosen[k]]) if chosen.get(k) else np.nan
        avg,price,value,invested=val("avg"),val("price"),val("value"),val("invested")
        if not sym or sym in {"NAN","NONE","TOTAL","GRAND TOTAL","CASH"} or pd.isna(q) or q<=0:
            if sym and sym not in {"NAN","NONE"}:
                issues.append(f"Row {i+2}: invalid/non-position row excluded.")
            continue
        if pd.notna(price) and price>0: mv=q*price
        elif pd.notna(value) and value>0: mv=value
        else:
            issues.append(f"Row {i+2} ({sym}): no current price or market value; excluded rather than estimating market value from average cost."); continue
        cost=q*avg if pd.notna(avg) and avg>0 else invested
        rows.append({"Symbol":sym,"Quantity":float(q),"Market value":float(mv),"Cost value":float(cost) if pd.notna(cost) else np.nan})
    if not rows: raise ValueError("No valued holding rows found. Include a stock identifier, positive quantity and current price or market value.")
    df=pd.DataFrame(rows); out=[]
    for sym,g in df.groupby("Symbol",sort=False):
        qty=g.Quantity.sum(); mv=g["Market value"].sum()
        # A partially missing cost basis must not be presented as a complete
        # average cost or aggregate P&L for the consolidated symbol.
        cv=g["Cost value"].sum() if g["Cost value"].notna().all() else np.nan
        out.append({"Symbol":sym,"Quantity":qty,"Average cost":cv/qty if pd.notna(cv) else np.nan,"Current price":mv/qty,"Market value":mv,"Cost value":cv})
    return pd.DataFrame(out),issues

def read_broker_workbook(upload):
    book=pd.ExcelFile(upload)
    candidates={}
    for sheet in book.sheet_names:
        raw=pd.read_excel(book,sheet_name=sheet,header=None)
        if raw.empty: continue
        header_idx=None
        for idx in range(min(len(raw),60)):
            cells=[_column_key(v) for v in raw.iloc[idx].tolist() if pd.notna(v)]
            has_symbol=any(v in {"symbol","ticker","tradingsymbol","stock","security"} for v in cells)
            has_quantity=any(v in {"quantity","qty","quantityavailable","availablequantity","netqty","netquantity"} for v in cells)
            if has_symbol and has_quantity:
                header_idx=idx; break
        if header_idx is None: continue
        headers=[]
        for j,v in enumerate(raw.iloc[header_idx].tolist()):
            name=str(v).strip() if pd.notna(v) else f"Unused_{j}"
            headers.append(name)
        data=raw.iloc[header_idx+1:].copy()
        data.columns=headers
        data=data.dropna(how="all")
        data=data.loc[:,[not str(c).startswith("Unused_") for c in data.columns]]
        candidates[sheet]=data
    if not candidates:
        raise ValueError("No holdings table found. Expected a header row containing Symbol and Quantity/Qty.")
    preferred=next((name for name in candidates if _column_key(name) in {"equity","combined","holdings","stockholdings"}),next(iter(candidates)))
    return candidates,preferred

def analyse(h):
    x=h.copy(); x["P&L"]=x["Market value"]-x["Cost value"]; x["Return %"]=x["P&L"]/x["Cost value"]*100
    total=x["Market value"].sum(); x["Weight %"]=x["Market value"]/total*100
    return x.sort_values("Market value",ascending=False),total

if "atlas_holdings" not in st.session_state:
    st.session_state.atlas_holdings=pd.DataFrame(columns=["Symbol","Quantity","Average cost","Current price","Market value","Cost value"])
    st.session_state.atlas_issues=[]
    st.session_state.atlas_source=""
    st.session_state.atlas_analysed=False
if "atlas_page" not in st.session_state: st.session_state.atlas_page="Home"

# Header and real navigation
st.markdown('<div class="brandbar"><div class="brand"><span class="brand-mark"><svg viewBox="0 0 40 40" aria-hidden="true"><path d="M20 4 35 20 20 36 5 20Z" fill="none" stroke="currentColor" stroke-width="2.4"/><path d="M20 11 28 20 20 29 12 20Z" fill="currentColor" opacity=".95"/><circle cx="20" cy="20" r="2.3" fill="#0b0f16"/></svg></span>ATLAS <small>FINANCE</small></div><div class="meta"><span class="status-dot"></span>THIRD-PARTY DATA &nbsp; / &nbsp; INDIA EQUITIES</div></div>',unsafe_allow_html=True)
pages=["Home","Stock Intelligence","Fundamental Intelligence","Fundamental Screener","Market Scanners","Portfolio Review","Research Workspace","Services","About"]
navcols=st.columns([0.8,1.0,1.25,1.2,1.0,1.0,1.2,0.7,0.7])
for col,p in zip(navcols,pages):
    with col:
        if st.button(p,key="nav_"+p,use_container_width=True,type="primary" if st.session_state.atlas_page==p else "secondary"):
            st.session_state.atlas_page=p
            st.rerun()
page=st.session_state.atlas_page
if NIFTY_UNIVERSE_ERROR:
    st.error(
        "NIFTY 500 data universe is unavailable. ATLAS has disabled stock-level scanning "
        "rather than silently falling back to a stale hard-coded watchlist. "
        f"Refresh the published membership snapshot. Details: {NIFTY_UNIVERSE_ERROR}"
    )
elif _atlas_universe_snapshot.freshness == "stale":
    st.warning(
        f"NIFTY 500 membership snapshot is {_atlas_universe_snapshot.age_days} days old. "
        "Stock-level results are available but membership freshness requires review."
    )
if page=="Market Monitor":
    page="Home"
    st.session_state.atlas_page="Home"
if page in {"Terms","Legal"}:
    page="About"
    st.session_state.atlas_page="About"

# Common portfolio metrics
holdings,total=analyse(st.session_state.atlas_holdings.copy())
cost=holdings["Cost value"].sum(min_count=len(holdings)); pnl=holdings["P&L"].sum(min_count=len(holdings))
ret=(total/cost-1)*100 if pd.notna(cost) and cost>0 else np.nan
# Empty portfolios are a valid first-run state; never index a nonexistent holding.
if holdings.empty:
    top=0.0
    topname="—"
else:
    top=float(holdings["Weight %"].max())
    topname=str(holdings.iloc[0]["Symbol"])

if page=="Home":
    hero("INDEPENDENT EQUITY RESEARCH WORKSPACE","See the whole market. <em>Think in context.</em>","A focused Indian-equity research terminal for market breadth, constituent moves and portfolio decisions. Follow the data, understand the exposures and investigate what changed.")
    # Market overview is deliberately part of Home; no separate market page.
    heading("Market, in context","Benchmark performance and constituent-level movement in one view.")
    with st.spinner("Retrieving available market quotes…"):
        try:
            quotes=fetch_market_quotes()
            st.session_state.atlas_quotes=quotes
        except Exception as e:
            quotes=pd.DataFrame()
            st.warning(f"Market feed unavailable: {e}. Retry when the provider is available.")
    if not quotes.empty:
        idx=quotes[quotes["Instrument"].isin(["NIFTY 50","BANK NIFTY","SENSEX"])]
        cols=st.columns(3)
        for col,label in zip(cols,["NIFTY 50","BANK NIFTY","SENSEX"]):
            with col:
                match=idx[idx["Instrument"]==label]
                if len(match):
                    row=match.iloc[0]
                    val=money(row.Price) if pd.notna(row.Price) else "Unavailable"
                    change=f'{row["Change"]:+,.2f} · {row["Change %"]:+.2f}%' if pd.notna(row["Change"]) else "Change unavailable"
                    metric(label,val,change)
        st.caption("Indicative third-party quotes. Availability and delays vary; these are not exchange-authorised real-time prices.")
        universe_status=str(quotes["Universe"].iloc[0]) if "Universe" in quotes.columns and not quotes.empty else "Universe status unavailable"
        universe_name="NIFTY 500" if universe_status.startswith("NIFTY 500") else "NIFTY 50"
        usable=quotes[~quotes["Instrument"].isin(["NIFTY 50","BANK NIFTY","SENSEX"])].copy()
        coverage=quote_coverage_summary(quotes)
        missing_symbols=set(coverage["missing_symbols"])
        session_fresh_symbols=set(coverage["session_fresh_symbols"])
        session_stale_symbols=set(coverage["session_stale_symbols"])
        session_invalid_symbols=set(coverage["session_invalid_symbols"])
        usable["Status"]=usable["Instrument"].map(
            lambda symbol: (
                "Quote unavailable"
                if str(symbol).strip().upper() in missing_symbols
                else "Quote available · fresh"
                if str(symbol).strip().upper() in session_fresh_symbols
                else "Quote available · stale"
                if str(symbol).strip().upper() in session_stale_symbols
                else "Quote available · invalid timestamp"
                if str(symbol).strip().upper() in session_invalid_symbols
                else "Quote available · freshness unknown"
            )
        )
        usable=usable.sort_values("Change %",ascending=False,na_position="last")
        q1,q2,q3,q4=st.columns(4)
        universe_count=len(usable)
        available_count=int(usable.Price.notna().sum())
        with q1: metric("UNIVERSE",universe_name,f"{universe_count} reconciled constituents" if universe_name=="NIFTY 500" else "Fallback watchlist")
        with q2: metric("QUOTES AVAILABLE",str(available_count),f"{available_count/max(universe_count,1)*100:.1f}% coverage")
        with q3: metric("UNAVAILABLE",str(universe_count-available_count),"No usable quote")
        with q4:
            latest=usable["As of"].dropna()
            metric("LATEST OBSERVATION",latest.max().strftime("%d %b · %H:%M") if not latest.empty else "Unavailable","Provider timestamp")
        st.caption(f"Universe provenance: {universe_status}. Quote coverage measures returned prices, not exchange completeness.")
        st.markdown("")
        tab1,tab2,tab3,tab4=st.tabs(["Market breadth","Constituent table","Leaders & laggards","Sector overview"])
        with tab1:
            valid=usable.dropna(subset=["Change %"])
            breadth_counts=market_breadth(quotes)
            if breadth_counts["observed"]:
                b1,b2,b3=st.columns(3)
                with b1: metric("ADVANCING",str(breadth_counts["advancing"]),"Positive daily change")
                with b2: metric("DECLINING",str(breadth_counts["declining"]),"Negative daily change")
                with b3: metric("UNCHANGED",str(breadth_counts["unchanged"]),"No daily change")
                breadth=valid.sort_values("Change %")
                fig=px.bar(breadth,x="Change %",y="Instrument",orientation="h",color="Change %",color_continuous_scale=["#d97780","#52627b","#36b995"])
                fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",height=900,margin=dict(l=8,r=8,t=15,b=10),coloraxis_showscale=False,xaxis_title="Daily change (%)",yaxis_title=None)
                st.plotly_chart(fig,use_container_width=True)
            else: st.info("Constituent changes are not available from the provider right now.")
        with tab2:
            st.dataframe(usable[["Instrument","Price","Change","Change %","As of","Status","Feed","Yahoo ticker","Ticker route"]].style.format({"Price":"₹{:,.2f}","Change":"{:+,.2f}","Change %":"{:+.2f}%"}),use_container_width=True,hide_index=True)
        with tab3:
            valid=usable.dropna(subset=["Change %"])
            if not valid.empty:
                leaders=valid.nlargest(8,"Change %"); laggards=valid.nsmallest(8,"Change %")
                left,right=st.columns(2)
                with left:
                    panel_open("RELATIVE STRENGTH","Top performers")
                    st.dataframe(leaders[["Instrument","Price","Change %"]].style.format({"Price":"₹{:,.2f}","Change %":"{:+.2f}%"}),use_container_width=True,hide_index=True)
                    panel_close()
                with right:
                    panel_open("RELATIVE WEAKNESS","Bottom performers")
                    st.dataframe(laggards[["Instrument","Price","Change %"]].style.format({"Price":"₹{:,.2f}","Change %":"{:+.2f}%"}),use_container_width=True,hide_index=True)
                    panel_close()
            else: st.info("No constituent change data available.")
        with tab4:
            sector_summary=sector_performance(quotes)
            if not sector_summary.empty:
                st.caption("Sector movement is the median constituent percentage change within each source-provided industry label. It is not a market-cap-weighted sector index return.")
                st.dataframe(
                    sector_summary.style.format({"Median change (%)":"{:+.2f}%"}),
                    use_container_width=True,hide_index=True,
                )
            else:
                st.info("Sector performance is unavailable because source industry labels or constituent changes are missing.")
        if st.button("Refresh market data",type="primary",key="home_refresh"):
            fetch_market_quotes.clear()
            st.rerun()
    else:
        st.info("Market quotes are unavailable at the moment. No sample prices are substituted.")
    heading("Your research workspace","Start with market context, then review your own holdings and risk.")
    a,b,c=st.columns(3)
    with a:
        panel_open("01 / PORTFOLIO","Review your holdings")
        st.markdown("Import a broker statement, validate positions and inspect allocation, P&L and concentration.")
        if st.button("Analyse portfolio",key="home_portfolio",use_container_width=True):
            st.session_state.atlas_page="Portfolio Review"; st.rerun()
        panel_close()
    with b:
        panel_open("02 / SERVICES","Research capabilities")
        st.markdown("Understand available tools, analytical methods and the modules still on the roadmap.")
        if st.button("Explore services",key="home_services",use_container_width=True):
            st.session_state.atlas_page="Services"; st.rerun()
        panel_close()
    with c:
        panel_open("03 / ABOUT","How ATLAS works")
        st.markdown("Review the product principles, data limitations and independent research approach.")
        if st.button("About ATLAS",key="home_about",use_container_width=True):
            st.session_state.atlas_page="About"; st.rerun()
        panel_close()
    st.markdown('<div class="smallnote">Market data is indicative and may be delayed. Portfolio analytics depend on the quality and completeness of uploaded data.</div>',unsafe_allow_html=True)

elif page=="Market Scanners":
    hero("MARKET SCANNERS / TECHNICAL DISCOVERY","Find the setup. <em>Verify the evidence.</em>","Rule-based daily technical screening across the reconciled NIFTY 500 universe, with explicit history coverage and source timestamps.")
    try:
        scanner_snapshot=load_universe_snapshot()
        scanner_members=pricing_universe(scanner_snapshot)
        scanner_symbols=scanner_members["symbol"].dropna().astype(str).str.upper().tolist()
        scanner_universe_label=f"NIFTY 500 · {len(scanner_symbols)} reconciled instruments · snapshot {scanner_snapshot.manifest['snapshot_date']}"
    except (FileNotFoundError,ValueError,KeyError,OSError):
        scanner_symbols=[symbol for symbol,_ in NIFTY_UNIVERSE]
        scanner_universe_label=f"NIFTY 50 fallback · {len(scanner_symbols)} instruments · no verified NIFTY 500 snapshot"
    st.caption(scanner_universe_label)
    st.markdown("**Scan definition**")
    st.markdown("- Daily OHLCV history; SMA-50 and SMA-200 trend; Wilder RSI-14; MACD line versus signal; current volume versus 20-day average.")
    st.markdown("- A complete result requires at least 200 valid daily observations. Missing or insufficient symbols are reported separately, never assigned synthetic values.")
    selected_filters=st.multiselect(
        "Apply conditions to results",
        ["Bullish trend (Close > SMA-50 > SMA-200)","RSI between 50 and 70","MACD bullish","Volume at least 1.5× 20-day average"],
        default=[],
        key="atlas_scanner_filters",
    )
    scan_col,refresh_col=st.columns([1,1])
    with scan_col:
        run_scan=st.button("Run technical scan",type="primary",use_container_width=True)
    with refresh_col:
        refresh_scan=st.button("Refresh cached history",use_container_width=True)
    if refresh_scan:
        fetch_scanner_histories.clear()
        st.info("Scanner history cache cleared. Run the scan to retrieve updated daily bars.")
    if run_scan:
        with st.spinner(f"Retrieving daily history for up to {len(scanner_symbols)} instruments and calculating indicators…"):
            try:
                scanner_histories=fetch_scanner_histories(tuple(scanner_symbols))
                scan_results,scan_diagnostics=scan_technical_universe(scanner_histories)
                st.session_state.atlas_scan_results=scan_results
                st.session_state.atlas_scan_diagnostics=scan_diagnostics
                st.session_state.atlas_scan_requested=len(scanner_symbols)
            except Exception as exc:
                st.error(f"Technical scan could not be completed: {exc}")
    if "atlas_scan_results" in st.session_state:
        scan_results=st.session_state.atlas_scan_results.copy()
        scan_diagnostics=st.session_state.atlas_scan_diagnostics.copy()
        for condition in selected_filters:
            if condition.startswith("Bullish trend"):
                scan_results=scan_results[scan_results["trend"].eq("Bullish")]
            elif condition.startswith("RSI"):
                scan_results=scan_results[scan_results["rsi_14"].between(50,70)]
            elif condition=="MACD bullish":
                scan_results=scan_results[scan_results["macd_bullish"]]
            elif condition.startswith("Volume"):
                scan_results=scan_results[scan_results["volume_surge"]]
        scanned=int(scan_diagnostics["status"].eq("scanned").sum()) if not scan_diagnostics.empty else 0
        unavailable=int(len(scan_diagnostics)-scanned)
        m1,m2,m3=st.columns(3)
        with m1: metric("INSTRUMENTS SCANNED",str(scanned),"At least 200 daily observations")
        with m2: metric("UNAVAILABLE / INSUFFICIENT",str(unavailable),"No fabricated indicator values")
        with m3: metric("MATCHING FILTERS",str(len(scan_results)),"After selected conditions")
        if not scan_results.empty:
            display=scan_results.rename(columns={
                "symbol":"Symbol","as_of":"Data as of","close":"Close",
                "change_1d_pct":"1D change %","rsi_14":"RSI 14",
                "sma_50":"SMA 50","sma_200":"SMA 200","trend":"Trend",
                "macd_bullish":"MACD bullish","volume_ratio":"Volume / 20D avg",
                "volume_surge":"Volume surge",
            })
            st.dataframe(display,use_container_width=True,hide_index=True)
            st.download_button(
                "Export scan results CSV",
                scan_results.to_csv(index=False).encode("utf-8"),
                "atlas-technical-scan.csv","text/csv",
                key="atlas_scan_export",
            )
        else:
            st.info("No instruments match the selected conditions, or no valid history was returned.")
        with st.expander("Coverage and instrument diagnostics"):
            st.caption(f"Requested universe: {st.session_state.get('atlas_scan_requested',len(scanner_symbols))} · Successfully scanned: {scanned} · Unavailable/insufficient: {unavailable}.")
            st.dataframe(scan_diagnostics,use_container_width=True,hide_index=True)
        st.caption("Methodology: daily raw OHLCV; indicators use the latest provider observation. Yahoo Finance is third-party, not exchange-authorised. This is a rule-based discovery tool, not a buy/sell recommendation or backtested strategy.")
    else:
        st.info("No scan has been run in this session. Run the scan to retrieve the universe's daily history.")

elif page=="Stock Intelligence":
    hero("STOCK INTELLIGENCE / TECHNICAL RESEARCH","Study the price. <em>Test the trend.</em>","Explore validated daily OHLCV history, trend, momentum and volatility indicators. Technical outputs are descriptive research metrics, not trade recommendations.")
    st.caption("Data source: Yahoo Finance third-party historical data. Prices may be delayed or incomplete; not an exchange-authorised feed.")
    stock_options={}
    try:
        snapshot=load_universe_snapshot()
        eligible=pricing_universe(snapshot)
        stock_options={
            str(row.symbol): str(row.symbol)+".NS"
            for row in eligible.itertuples(index=False)
        }
        st.caption(f"Universe: reconciled NIFTY 500 snapshot dated {snapshot.manifest['snapshot_date']} ({snapshot.freshness}).")
    except (FileNotFoundError, ValueError, KeyError, OSError):
        stock_options={symbol:ticker for symbol,ticker in NIFTY_UNIVERSE}
        st.warning("No verified NIFTY 500 snapshot is deployed. Search is restricted to the NIFTY 50 fallback.")
    if stock_options:
        selected=st.selectbox("Select listed instrument",options=sorted(stock_options),index=0,key="atlas_stock_select")
        ticker=stock_options[selected]
        period=st.selectbox("Historical window",["1y","2y","5y","max"],index=1,key="atlas_stock_period")
        if st.button("Load stock research",type="primary",key="atlas_load_stock"):
            fetch_stock_history.clear()
        try:
            with st.spinner(f"Loading {selected} historical data…"):
                history=fetch_stock_history(ticker,period=period)
                frame=history.frame.copy()
                indicators=calculate_indicators(frame)
            latest=indicators.iloc[-1]
            previous=indicators["close"].iloc[-2] if len(indicators)>1 else np.nan
            change_pct=(latest["close"]/previous-1)*100 if pd.notna(previous) and previous else np.nan
            k1,k2,k3,k4=st.columns(4)
            with k1: metric("LATEST CLOSE",money(latest["close"]),f"{change_pct:+.2f}% vs prior observation" if pd.notna(change_pct) else "Change unavailable")
            with k2: metric("RSI · 14",f"{latest['rsi_14']:.1f}" if pd.notna(latest["rsi_14"]) else "Warming up","Momentum oscillator · 0–100")
            with k3: metric("MACD",f"{latest['macd']:.2f}" if pd.notna(latest["macd"]) else "Warming up","12 / 26 EMA spread")
            with k4: metric("ATR · 14",f"{latest['atr_14']:.2f}" if pd.notna(latest["atr_14"]) else "Warming up","Absolute volatility")
            st.caption(f"Instrument: {selected} ({ticker}) · Provider: {history.provenance.provider} · Latest observation: {history.provenance.as_of} · Retrieved: {history.provenance.retrieved_at}")
            with st.expander("Corporate-action observations",expanded=False):
                try:
                    action_events=corporate_action_events(frame)
                    if action_events.empty:
                        st.info("The provider explicitly reported no dividend or split events in this historical window. This is provider-reported coverage, not independent exchange verification.")
                    else:
                        st.dataframe(action_events.rename(columns={
                            "date":"Ex-date / observation date",
                            "event_type":"Event",
                            "value":"Provider-reported value",
                        }),use_container_width=True,hide_index=True)
                        st.caption("Source: Yahoo Finance provider action fields. Events are not independently reconciled against NSE/BSE corporate-action announcements.")
                except MarketDataError as action_error:
                    st.warning(str(action_error))
            chart_data=frame.join(indicators.drop(columns=["close"]),how="left")
            fig=go.Figure()
            fig.add_trace(go.Candlestick(
                x=chart_data.index,open=chart_data["open"],high=chart_data["high"],
                low=chart_data["low"],close=chart_data["close"],name="Daily OHLC"
            ))
            for col,label in [("sma_20","SMA 20"),("sma_50","SMA 50"),("sma_200","SMA 200")]:
                fig.add_trace(go.Scatter(x=chart_data.index,y=chart_data[col],name=label,mode="lines"))
            fig.update_layout(
                template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",height=590,
                margin=dict(l=8,r=8,t=25,b=10),xaxis_rangeslider_visible=False,
                legend=dict(orientation="h",y=1.02,x=0)
            )
            st.plotly_chart(fig,use_container_width=True)
            left,right=st.columns(2)
            with left:
                rsi_fig=go.Figure()
                rsi_fig.add_trace(go.Scatter(x=indicators.index,y=indicators["rsi_14"],name="RSI 14"))
                rsi_fig.add_hline(y=70,line_dash="dash")
                rsi_fig.add_hline(y=30,line_dash="dash")
                rsi_fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",height=280,title="Relative Strength Index")
                st.plotly_chart(rsi_fig,use_container_width=True)
            with right:
                macd_fig=go.Figure()
                macd_fig.add_trace(go.Scatter(x=indicators.index,y=indicators["macd"],name="MACD"))
                macd_fig.add_trace(go.Scatter(x=indicators.index,y=indicators["macd_signal"],name="Signal"))
                macd_fig.add_trace(go.Bar(x=indicators.index,y=indicators["macd_histogram"],name="Histogram"))
                macd_fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",height=280,title="MACD · 12 / 26 / 9")
                st.plotly_chart(macd_fig,use_container_width=True)
            fields=["close","sma_20","sma_50","sma_200","ema_12","ema_26","rsi_14","macd","macd_signal","macd_histogram","bollinger_upper_20","bollinger_lower_20","atr_14","plus_di_14","minus_di_14","adx_14","volume_sma_20"]
            st.subheader("Latest indicator readings")
            st.dataframe(
                indicators[fields].tail(1).T.rename(columns={indicators.index[-1]:"Latest"}).style.format("{:,.3f}",na_rep="Not available"),
                use_container_width=True
            )
            with st.expander("Indicator methodology"):
                st.markdown("""
                - **SMA / EMA:** rolling and exponentially weighted closing-price averages.
                - **RSI (14):** Wilder-smoothed average gains and losses.
                - **MACD (12, 26, 9):** difference between 12- and 26-period EMAs, with a 9-period signal EMA.
                - **Bollinger Bands (20, 2):** 20-period mean plus/minus two population standard deviations.
                - **ATR (14), +DI, −DI and ADX (14):** Wilder-smoothed true range and directional movement.
                - Warm-up observations remain missing until sufficient history exists. No forward filling is performed.
                """)
        except (MarketDataError, ValueError, KeyError) as exc:
            st.error(f"Could not produce stock research for {selected}: {exc}")
    else:
        st.info("No reconciled instruments are available in the current universe snapshot.")

elif page=="Fundamental Intelligence":
    hero("FUNDAMENTAL INTELLIGENCE / FINANCIAL STATEMENTS","Understand the business. <em>Interrogate the numbers.</em>","Review reported financial statements and calculate growth, profitability, leverage and cash-flow quality metrics. Missing statement line items are left unavailable—not estimated.")
    st.caption("Source: Yahoo Finance third-party statement data. These are not verified exchange filings, audited statements or a licensed financial-data feed. Confirm material figures against company filings.")
    stock_options={}
    try:
        snapshot=load_universe_snapshot()
        eligible=pricing_universe(snapshot)
        stock_options={str(row.symbol):str(row.symbol)+".NS" for row in eligible.itertuples(index=False)}
        st.caption(f"Universe: reconciled NIFTY 500 snapshot dated {snapshot.manifest['snapshot_date']} ({snapshot.freshness}).")
    except (FileNotFoundError,ValueError,KeyError,OSError):
        stock_options={symbol:ticker for symbol,ticker in NIFTY_UNIVERSE}
        st.warning("No verified NIFTY 500 snapshot is deployed. Company selection is restricted to the NIFTY 50 fallback.")
    if stock_options:
        c1,c2=st.columns([2,1])
        with c1:
            selected=st.selectbox("Select company",options=sorted(stock_options),key="atlas_fundamental_symbol")
        with c2:
            frequency_label=st.selectbox("Reporting frequency",["Annual","Quarterly"],key="atlas_fundamental_frequency")
        frequency="annual" if frequency_label=="Annual" else "quarterly"
        if st.button("Load financial statements",type="primary",key="atlas_load_fundamentals"):
            fetch_fundamental_statements.clear()
        try:
            with st.spinner(f"Retrieving {frequency} statements for {selected}…"):
                statements=fetch_fundamental_statements(stock_options[selected],frequency)
                metrics_frame=calculate_fundamental_metrics(statements)
            latest=metrics_frame.iloc[-1]
            previous=metrics_frame.iloc[-2] if len(metrics_frame)>1 else pd.Series(dtype=float)
            def display_metric(value,suffix="",decimals=1):
                return f"{value:,.{decimals}f}{suffix}" if pd.notna(value) and np.isfinite(value) else "Unavailable"
            st.subheader(f"{selected} · {frequency_label} financial profile")
            st.caption(f"Provider: {statements.provider} · Latest reporting period: {metrics_frame.index[-1].date()} · Retrieved: {statements.retrieved_at} · Status: {statements.data_status}")
            cards=[
                ("REVENUE",latest["revenue"],"₹ / provider reporting units"),
                ("REVENUE GROWTH",latest["revenue_growth_pct"],"% period-on-period"),
                ("EBITDA MARGIN",latest["ebitda_margin_pct"],"% of revenue"),
                ("NET PROFIT MARGIN",latest["net_margin_pct"],"% of revenue"),
                ("ROE",latest["roe_pct"],"% period-end equity"),
                ("DEBT / EQUITY",latest["debt_to_equity"],"x"),
                ("OPERATING CASH FLOW",latest["operating_cashflow"],"₹ / provider reporting units"),
                ("FREE CASH FLOW",latest["free_cashflow"],"₹ / provider reporting units"),
            ]
            for row_start in range(0,len(cards),4):
                cols=st.columns(4)
                for col,(label,value,unit) in zip(cols,cards[row_start:row_start+4]):
                    with col:
                        metric(label,display_metric(value,"%" if label in {"REVENUE GROWTH","EBITDA MARGIN","NET PROFIT MARGIN","ROE"} else "",2 if label=="DEBT / EQUITY" else 1),unit)
            st.subheader("Financial performance")
            chart_fields=[
                ("revenue","Revenue"),("ebitda","EBITDA"),("net_income","Net income"),
                ("operating_cashflow","Operating cash flow"),("free_cashflow","Free cash flow")
            ]
            chart_choice=st.selectbox("Financial metric",options=[x[1] for x in chart_fields],key="atlas_fundamental_chart")
            field=dict((label,key) for key,label in chart_fields)[chart_choice]
            chart=metrics_frame[[field]].dropna().reset_index()
            if not chart.empty:
                fig=px.bar(chart,x="period_end",y=field,title=chart_choice)
                fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",height=330)
                st.plotly_chart(fig,use_container_width=True)
            else:
                st.info(f"{chart_choice} is not reported in the available statement data.")
            st.subheader("Calculated ratios and growth")
            ratio_fields=[
                "revenue_growth_pct","net_income_growth_pct","eps_growth_pct",
                "gross_margin_pct","ebitda_margin_pct","net_margin_pct",
                "debt_to_equity","cash_conversion","fcf_to_net_income",
                "roa_pct","roe_pct","interest_coverage"
            ]
            st.dataframe(
                metrics_frame[ratio_fields].T.rename(columns={period:period.strftime("%Y-%m-%d") for period in metrics_frame.index}).style.format("{:,.2f}",na_rep="Unavailable"),
                use_container_width=True
            )
            with st.expander("Reported statement line items"):
                tabs=st.tabs(["Income statement","Balance sheet","Cash flow"])
                for tab,frame in zip(tabs,[statements.income,statements.balance,statements.cashflow]):
                    with tab:
                        if frame.empty:
                            st.info("Statement not returned by provider.")
                        else:
                            st.dataframe(frame.T.sort_index(ascending=False),use_container_width=True)
            with st.expander("Definitions and limitations"):
                st.markdown("""
                - Growth compares adjacent returned periods; annual and quarterly growth are not interchangeable. Quarterly growth here is sequential, not year-on-year.
                - Margins use reported revenue. EBITDA is shown only when reported, or when operating income and depreciation/amortisation are both available.
                - Debt/equity uses reported total debt and period-end equity. ROE and ROA use period-end balances, not average balances.
                - Free cash flow uses the reported value when available; otherwise operating cash flow less absolute capital expenditure.
                - Cash conversion is operating cash flow / net income. Negative or zero denominators are not presented as meaningful ratios.
                - Bank and financial-company ratios require sector-specific interpretation. Generic industrial-company leverage and cash-flow metrics can be misleading for banks, insurers and NBFCs.
                - No P/E, P/B or EV/EBITDA is displayed until the share-count, price timestamp, enterprise-value bridge and EPS basis can be matched reliably.
                """)
        except (FundamentalsError,ValueError,KeyError,TypeError) as exc:
            st.error(f"Fundamental data unavailable for {selected}: {exc}")
    else:
        st.info("No reconciled instruments are available in the current universe snapshot.")


elif page=="Fundamental Screener":
    hero("FUNDAMENTAL SCREENER / BOUNDED DISCOVERY","Find financial patterns. <em>Verify the evidence.</em>","Screen a controlled set of companies using reported annual or quarterly financial statements. Missing metrics remain unavailable; each company retrieval is independently reported.")
    st.caption("Provider: Yahoo Finance third-party statements. Not verified exchange filings or audited data. This first release is capped at 25 companies per run; provider coverage is not guaranteed.")
    stock_options={}
    stock_metadata={}
    try:
        snapshot=load_universe_snapshot()
        eligible=pricing_universe(snapshot)
        stock_options={str(row.symbol):str(row.symbol)+".NS" for row in eligible.itertuples(index=False)}
        stock_metadata={
            str(row.symbol): (
                str(next((v for k,v in row._asdict().items() if k.lower()=="sector"), "") or ""),
                str(next((v for k,v in row._asdict().items() if k.lower()=="industry"), "") or ""),
            )
            for row in eligible.itertuples(index=False)
        }
        st.caption(f"Universe: reconciled NIFTY 500 snapshot dated {snapshot.manifest['snapshot_date']} ({snapshot.freshness}).")
    except (FileNotFoundError,ValueError,KeyError,OSError):
        stock_options={symbol:ticker for symbol,ticker in NIFTY_UNIVERSE}
        bank_symbols={"AXISBANK","HDFCBANK","ICICIBANK","INDUSINDBK","KOTAKBANK"}
        nbfc_symbols={"BAJFINANCE","BAJAJFINSV","CHOLAFIN","JIOFIN"}
        insurer_symbols={"HDFCLIFE","SBILIFE"}
        for symbol in stock_options:
            if symbol in bank_symbols:
                stock_metadata[symbol]=("Financial Services","Private Sector Bank")
            elif symbol in nbfc_symbols:
                stock_metadata[symbol]=("Financial Services","Non Banking Financial Company (NBFC)")
            elif symbol in insurer_symbols:
                stock_metadata[symbol]=("Financial Services","Life Insurance")
            else:
                stock_metadata[symbol]=("","")
        st.warning("No verified NIFTY 500 snapshot is deployed. Screener universe is restricted to the NIFTY 50 fallback; fallback financial classifications are explicit, other instruments remain unclassified.")
    if stock_options:
        f1,f2=st.columns([2,1])
        with f1:
            selected_symbols=st.multiselect(
                "Companies to evaluate (maximum 25)",
                options=sorted(stock_options),
                default=[],
                max_selections=MAX_COMPANIES_PER_RUN,
                key="atlas_fundamental_scan_symbols",
                help="Select a focused group. The screener will not automatically request statements for all 500 companies."
            )
        with f2:
            frequency_label=st.selectbox("Reporting frequency",["Annual","Quarterly"],key="atlas_fundamental_scan_frequency")
        frequency="annual" if frequency_label=="Annual" else "quarterly"
        st.caption(f"{len(selected_symbols)} selected · maximum {MAX_COMPANIES_PER_RUN} per run · results cached for six hours.")
        if st.button("Run fundamental scan",type="primary",key="atlas_run_fundamental_scan",disabled=not selected_symbols):
            # A deliberate scan request must bypass the six-hour result cache.
            # Otherwise users can press Run and receive stale provider output.
            fetch_fundamental_scan.clear()
            st.session_state.atlas_fundamental_scan_error=""
            pairs=tuple((symbol,stock_options[symbol]) for symbol in selected_symbols)
            metadata_rows=tuple(
                (symbol, *stock_metadata.get(symbol, ("","")))
                for symbol in selected_symbols
            )
            with st.spinner(f"Evaluating {len(pairs)} companies using {frequency} statements…"):
                try:
                    scan_results,scan_diagnostics=fetch_fundamental_scan(pairs,frequency,metadata_rows)
                    st.session_state.atlas_fundamental_scan_results=scan_results
                    st.session_state.atlas_fundamental_scan_diagnostics=scan_diagnostics
                    st.session_state.atlas_fundamental_scan_symbols=list(selected_symbols)
                    st.session_state.atlas_fundamental_scan_error=""
                except Exception as exc:
                    st.session_state.atlas_fundamental_scan_error=str(exc)
        if st.session_state.get("atlas_fundamental_scan_error"):
            st.error(f"Fundamental scan failed: {st.session_state.atlas_fundamental_scan_error}")
        scan_results=st.session_state.get("atlas_fundamental_scan_results",pd.DataFrame())
        if not scan_results.empty and "Screening group" not in scan_results.columns:
            st.error("The screener returned an unexpected result schema. Clear the app cache and retry.")
            scan_results=pd.DataFrame(columns=["Symbol","Screening group"])
        scan_diagnostics=st.session_state.get("atlas_fundamental_scan_diagnostics",pd.DataFrame())
        if not scan_diagnostics.empty:
            evaluated=int((scan_diagnostics["Status"]=="Evaluated").sum())
            unavailable=int((scan_diagnostics["Status"]=="Unavailable").sum())
            m1,m2,m3=st.columns(3)
            with m1: metric("REQUESTED",str(len(scan_diagnostics)),"Selected companies")
            with m2: metric("EVALUATED",str(evaluated),f"{evaluated/max(len(scan_diagnostics),1)*100:.1f}% of requested")
            with m3: metric("UNAVAILABLE",str(unavailable),"Provider or statement failure")
            st.subheader("Sector-aware screening")
            groups=sorted(scan_results["Screening group"].dropna().unique().tolist()) if "Screening group" in scan_results else ["unclassified"]
            group_labels={
                "non_financial":"Non-financial operating companies",
                "bank":"Banks","nbfc":"NBFCs","insurance":"Insurance",
                "other_financial":"Other financial institutions",
                "unclassified":"Unclassified (limited filters)",
            }
            selected_groups=st.multiselect(
                "Business groups to include",
                options=groups,
                default=groups,
                format_func=lambda value: group_labels.get(value,value),
                key="atlas_fs_groups",
            )
            group_results=scan_results.loc[scan_results["Screening group"].isin(selected_groups)].copy()
            st.caption("Filters are explicit thresholds, not a proprietary quality score. Sector-inapplicable metrics are excluded rather than treated as zero.")
            a,b,c=st.columns(3)
            with a:
                use_revenue=st.checkbox("Minimum revenue growth",value=False,key="atlas_fs_use_revenue")
                min_revenue=st.number_input("Revenue growth ≥ %",value=0.0,step=5.0,key="atlas_fs_revenue") if use_revenue else None
                use_profit=st.checkbox("Minimum net-profit growth",value=False,key="atlas_fs_use_profit")
                min_profit=st.number_input("Net profit growth ≥ %",value=0.0,step=5.0,key="atlas_fs_profit") if use_profit else None
            with b:
                use_ebitda=st.checkbox("Minimum EBITDA margin",value=False,key="atlas_fs_use_ebitda")
                min_ebitda=st.number_input("EBITDA margin ≥ %",value=10.0,step=1.0,key="atlas_fs_ebitda") if use_ebitda else None
                use_roe=st.checkbox("Minimum ROE",value=False,key="atlas_fs_use_roe")
                min_roe=st.number_input("ROE ≥ %",value=15.0,step=1.0,key="atlas_fs_roe") if use_roe else None
            with c:
                use_debt=st.checkbox("Maximum debt / equity",value=False,key="atlas_fs_use_debt")
                max_debt=st.number_input("Debt / equity ≤ x",value=1.0,min_value=0.0,step=0.1,key="atlas_fs_debt") if use_debt else None
                positive_fcf=st.checkbox("Require positive free cash flow",value=False,key="atlas_fs_positive_fcf")
            if not group_results.empty:
                filtered=filter_fundamental_results(
                    group_results,
                    min_revenue_growth=min_revenue,
                    min_net_income_growth=min_profit,
                    min_ebitda_margin=min_ebitda,
                    min_roe=min_roe,
                    max_debt_to_equity=max_debt,
                    require_positive_fcf=positive_fcf,
                )
                st.subheader(f"Results · {len(filtered)} companies pass the active filters")
                st.dataframe(filtered,use_container_width=True,hide_index=True)
                if use_ebitda or use_debt or positive_fcf:
                    excluded_groups=sorted(
                        set(group_results["Screening group"])
                        - {
                            group for group in set(group_results["Screening group"])
                            if (
                                (not use_ebitda or "EBITDA margin %" in applicable_metrics(group))
                                and (not use_debt or "Debt / equity" in applicable_metrics(group))
                                and (not positive_fcf or "Positive free cash flow" in applicable_metrics(group))
                            )
                        }
                    )
                    if excluded_groups:
                        st.info("Some selected business groups were excluded from one or more active filters because those metrics are not applicable: "+", ".join(excluded_groups)+".")
                st.download_button(
                    "Export filtered results",
                    filtered.to_csv(index=False).encode("utf-8"),
                    "atlas-fundamental-screen.csv","text/csv",
                    key="atlas_fundamental_screen_export"
                )
            else:
                st.warning("No companies returned a usable income statement. Review the diagnostics below.")
            with st.expander("Company-level coverage diagnostics",expanded=unavailable>0):
                st.dataframe(scan_diagnostics,use_container_width=True,hide_index=True)
            with st.expander("Methodology and limitations"):
                st.markdown("""
                - Growth uses adjacent returned periods and is only calculated when the prior-period base is positive. Quarterly growth is sequential, not year-on-year.
                - EBITDA margin, net margin, ROE and debt/equity are shown only when the required reported inputs exist. ROE uses period-end equity, not average equity.
                - Cash conversion and FCF/net income require positive net income. FCF may be calculated as operating cash flow less absolute capital expenditure when reported FCF is absent.
                - Generic debt, cash-flow and profitability ratios are not directly comparable across banks, insurers, NBFCs and industrial companies. Dedicated bank/NBFC filing-input analysis is available below; insurers remain on conservative growth/ROE filters only.
                - Yahoo Finance statement availability, units, consolidation basis and reporting-period coverage can vary. Verify shortlisted figures against company filings.
                - No composite score, valuation multiple, recommendation, peer ranking or historical backtest is produced.
                """)
        elif not scan_diagnostics.empty:
            st.warning("The scan completed, but no company returned a usable income statement. Expand Company-level coverage diagnostics to inspect provider errors. Try fewer companies or the other reporting frequency.")
            with st.expander("Company-level coverage diagnostics", expanded=True):
                st.dataframe(scan_diagnostics,use_container_width=True,hide_index=True)
        else:
            st.info("Select up to 25 companies and run a scan. No provider requests are made before you press the button.")
    else:
        st.info("No eligible instruments are available in the current universe snapshot.")

    st.divider()
    st.subheader("Dedicated bank and NBFC analysis")
    st.caption("Upload a filing-sourced CSV using the ATLAS template. Yahoo generic statements do not provide a reliable, consistent regulatory data contract for NIM, GNPA, NNPA, provision coverage or capital adequacy.")
    sector_template_columns = [
        "Symbol", "source_reference", "statement_scope", "currency", "unit_scale",
        "period_type", "period_end", "net_interest_income",
        "average_interest_earning_assets", "net_income", "average_total_assets",
        "average_equity", "gross_npa", "gross_advances", "net_npa",
        "net_advances", "npa_provisions", "capital_adequacy_pct",
        "loan_impairment_charge", "average_gross_advances",
    ]
    sector_template = pd.DataFrame(columns=sector_template_columns)
    st.download_button(
        "Download bank / NBFC filing-input template",
        sector_template.to_csv(index=False).encode("utf-8"),
        "atlas-financial-sector-template.csv", "text/csv",
        key="atlas_sector_template",
    )
    sector_type = st.radio(
        "Financial institution type", ["Bank", "Lending NBFC"],
        horizontal=True, key="atlas_sector_type",
    )
    sector_upload = st.file_uploader(
        "Upload standardised filing metrics CSV",
        type=["csv"], key="atlas_sector_metrics_upload",
    )
    if sector_upload is not None:
        try:
            sector_raw = pd.read_csv(sector_upload)
            st.caption(f"Loaded {len(sector_raw)} rows. Each row must represent one company and one reporting period.")
            if st.button("Calculate sector-specific metrics", type="primary", key="atlas_sector_calculate"):
                try:
                    sector_metrics = (
                        calculate_bank_metrics(sector_raw)
                        if sector_type == "Bank"
                        else calculate_nbfc_metrics(sector_raw)
                    )
                    st.session_state.atlas_sector_metrics = sector_metrics
                    st.session_state.atlas_sector_metrics_type = sector_type
                    st.session_state.atlas_sector_metrics_error = ""
                except (FinancialSectorError, ValueError, TypeError) as exc:
                    st.session_state.atlas_sector_metrics_error = str(exc)
            if st.session_state.get("atlas_sector_metrics_error"):
                st.error(st.session_state.atlas_sector_metrics_error)
        except (ValueError, UnicodeDecodeError, pd.errors.ParserError) as exc:
            st.error(f"Could not read sector metrics CSV: {exc}")
    saved_sector = st.session_state.get("atlas_sector_metrics")
    if isinstance(saved_sector, pd.DataFrame) and not saved_sector.empty:
        saved_type = st.session_state.get("atlas_sector_metrics_type", "")
        if saved_type == sector_type:
            st.caption("Filing-source and scope fields are retained with every calculated row. Ratios use supplied average balances; quarterly credit cost is not annualised.")
            st.dataframe(saved_sector, use_container_width=True, hide_index=True)
            if sector_type == "Bank":
                x1, x2, x3 = st.columns(3)
                with x1:
                    min_nim = st.number_input("Minimum NIM %", value=2.5, step=0.1, key="atlas_bank_min_nim")
                    min_roa = st.number_input("Minimum ROA %", value=0.8, step=0.1, key="atlas_bank_min_roa")
                with x2:
                    max_gnpa = st.number_input("Maximum GNPA %", value=3.0, step=0.25, key="atlas_bank_max_gnpa")
                    max_nnpa = st.number_input("Maximum NNPA %", value=1.0, step=0.1, key="atlas_bank_max_nnpa")
                with x3:
                    min_pcr = st.number_input("Minimum provision coverage %", value=70.0, step=5.0, key="atlas_bank_min_pcr")
                    min_capital = st.number_input("Minimum capital adequacy %", value=12.0, step=0.5, key="atlas_bank_min_capital")
                bank_pass = filter_banks(
                    saved_sector, min_nim_pct=min_nim, min_roa_pct=min_roa,
                    max_gnpa_pct=max_gnpa, max_nnpa_pct=max_nnpa,
                    min_provision_coverage_pct=min_pcr,
                    min_capital_adequacy_pct=min_capital,
                )
                st.subheader(f"Bank screen · {len(bank_pass)} pass all active thresholds")
                st.dataframe(bank_pass, use_container_width=True, hide_index=True)
            else:
                x1, x2, x3 = st.columns(3)
                with x1:
                    min_nim = st.number_input("Minimum NIM %", value=5.0, step=0.25, key="atlas_nbfc_min_nim")
                    min_roa = st.number_input("Minimum ROA %", value=2.0, step=0.1, key="atlas_nbfc_min_roa")
                with x2:
                    max_gnpa = st.number_input("Maximum GNPA %", value=3.0, step=0.25, key="atlas_nbfc_max_gnpa")
                    max_nnpa = st.number_input("Maximum NNPA %", value=1.0, step=0.1, key="atlas_nbfc_max_nnpa")
                with x3:
                    max_credit_cost = st.number_input("Maximum credit cost %", value=1.5, step=0.1, key="atlas_nbfc_max_credit_cost")
                    min_pcr = st.number_input("Minimum provision coverage %", value=70.0, step=5.0, key="atlas_nbfc_min_pcr")
                nbfc_pass = filter_nbfcs(
                    saved_sector, min_nim_pct=min_nim, min_roa_pct=min_roa,
                    max_gnpa_pct=max_gnpa, max_nnpa_pct=max_nnpa,
                    max_credit_cost_pct=max_credit_cost,
                    min_provision_coverage_pct=min_pcr,
                )
                st.subheader(f"NBFC screen · {len(nbfc_pass)} pass all active thresholds")
                st.dataframe(nbfc_pass, use_container_width=True, hide_index=True)
            st.download_button(
                "Export calculated sector metrics",
                saved_sector.to_csv(index=False).encode("utf-8"),
                "atlas-sector-metrics.csv", "text/csv",
                key="atlas_sector_export",
            )
            st.caption("All inputs must use the same currency and scale within each company. The tool checks source reference, statement scope, currency, unit scale and reporting frequency consistency. It does not validate that the cited filing itself is authentic or correctly transcribed.")

    st.divider()
    st.subheader("Import filing-linked operating metrics")
    st.caption("Import a raw JSON response exported from the connected structured-data source. This path retains each filing observation's metric ID, reporting date, scope, basis, source quote, source filing reference and confidence. It quarantines stale, unsupported, ambiguous-unit, date-conflicted or weak-evidence observations.")
    operating_upload = st.file_uploader(
        "Upload structured operating-metrics JSON",
        type=["json"], key="atlas_operating_metrics_json",
    )
    op1, op2, op3 = st.columns([1, 1, 1])
    with op1:
        operating_symbol = st.text_input("NSE symbol", placeholder="HDFCBANK", key="atlas_operating_symbol")
    with op2:
        operating_group = st.selectbox("Business group", ["Bank", "NBFC"], key="atlas_operating_group")
    with op3:
        min_confidence = st.number_input("Minimum evidence confidence", min_value=0.0, max_value=1.0, value=0.80, step=0.05, key="atlas_operating_confidence")
    if st.button("Validate and import observations", type="primary", disabled=operating_upload is None or not operating_symbol.strip(), key="atlas_import_operating_metrics"):
        try:
            accepted, rejected = normalise_operating_metrics(
                operating_upload.getvalue(),
                operating_symbol,
                operating_group.lower(),
                min_confidence=min_confidence,
            )
            existing = st.session_state.get("atlas_operating_observations", pd.DataFrame())
            combined = pd.concat([existing, accepted], ignore_index=True)
            if not combined.empty:
                combined = combined.drop_duplicates(
                    subset=["Symbol", "Metric ID", "Period end", "Scope", "Frequency", "Basis", "Book", "Loan base", "Asset base"],
                    keep="last",
                )
            st.session_state.atlas_operating_observations = combined
            st.session_state.atlas_operating_rejected = rejected
            st.session_state.atlas_operating_import_message = f"Accepted {len(accepted)} observations; quarantined {len(rejected)}."
        except (OperatingMetricError, ValueError, TypeError) as exc:
            st.session_state.atlas_operating_import_message = f"Import failed: {exc}"
            st.session_state.atlas_operating_rejected = pd.DataFrame()
    if st.session_state.get("atlas_operating_import_message"):
        st.info(st.session_state.atlas_operating_import_message)
    operating_data = st.session_state.get("atlas_operating_observations")
    if isinstance(operating_data, pd.DataFrame) and not operating_data.empty:
        st.markdown("**Latest filing-linked observations**")
        latest_data = latest_observations(operating_data)
        st.dataframe(latest_data, use_container_width=True, hide_index=True)
        comparable_data = comparable_observations(latest_data)
        st.markdown("**Strict cross-company comparable observations**")
        if comparable_data.empty:
            st.info("No cross-company groups currently pass the strict gate. ATLAS requires matching period end, unit, frequency, scope, basis, book, loan base and asset base; unspecified dimensions are excluded.")
        else:
            st.dataframe(comparable_data, use_container_width=True, hide_index=True)
        st.download_button(
            "Export normalized operating metrics",
            operating_data.to_csv(index=False).encode("utf-8"),
            "atlas-filing-linked-operating-metrics.csv", "text/csv",
            key="atlas_operating_metrics_export",
        )
        with st.expander("Source evidence and quarantined observations"):
            st.dataframe(
                operating_data[["Symbol", "Metric", "Period end", "Scope", "Frequency", "Source reference", "Source page", "Source quote", "Confidence"]],
                use_container_width=True, hide_index=True,
            )
            rejected_data = st.session_state.get("atlas_operating_rejected")
            if isinstance(rejected_data, pd.DataFrame) and not rejected_data.empty:
                st.warning("Some rows were excluded because their source evidence, units or metric definitions were insufficient.")
                st.dataframe(rejected_data, use_container_width=True, hide_index=True)
elif page=="Portfolio Review":
    hero("PORTFOLIO REVIEW / PRIVATE WORKSPACE","Your holdings. <em>Fully examined.</em>","Upload your broker holdings statement and run one analysis. ATLAS validates the file, calculates exposures and identifies the portfolio questions that deserve attention. No fabricated account values.")
    panel_open("PORTFOLIO INPUT","Analyse your holdings")
    st.markdown("Upload a CSV or Excel holdings statement. ATLAS recognises common broker column names and processes the file in this session.")
    upload=st.file_uploader("Upload holdings statement",type=["csv","xlsx","xls"],key="portfolio_upload")
    raw=None; sheet_name=None
    if upload is not None:
        try:
            if upload.name.lower().endswith(".csv"): raw=pd.read_csv(upload)
            else:
                sheets,preferred=read_broker_workbook(upload)
                sheet_names=list(sheets)
                default_index=sheet_names.index(preferred)
                sheet_name=st.selectbox("Worksheet",sheet_names,index=default_index,key="atlas_sheet")
                raw=sheets[sheet_name]
            st.caption("Columns detected: "+", ".join(map(str,raw.columns)))
            if st.button("Analyse my holdings",type="primary",use_container_width=True):
                try:
                    new,issues=import_holdings(raw)
                    st.session_state.atlas_holdings=new; st.session_state.atlas_issues=issues
                    st.session_state.atlas_source=upload.name+(f" / {sheet_name}" if sheet_name else "")
                    st.session_state.atlas_source_sha256=hashlib.sha256(upload.getvalue()).hexdigest()
                    st.session_state.atlas_analysed=True; st.session_state.atlas_import_error=""
                    st.rerun()
                except Exception as exc:
                    st.session_state.atlas_import_error=str(exc)
                    st.session_state.atlas_raw_columns=list(raw.columns)
        except Exception as exc: st.error(f"Could not read file: {exc}")
    else: st.caption("No portfolio loaded. Upload your own holdings statement to begin.")
    if st.session_state.get("atlas_import_error") and raw is not None:
        st.warning(st.session_state.atlas_import_error)
        cols=st.session_state.get("atlas_raw_columns",[])
        if cols:
            st.markdown("**Map the columns in your broker file**")
            def guess(names):
                return next((c for c in cols if _column_key(c) in {_column_key(n) for n in names}),cols[0])
            a,b,c=st.columns(3)
            with a: sym=st.selectbox("Stock / symbol",cols,index=cols.index(guess(["symbol","ticker","tradingsymbol","instrument","stockname"])))
            with b: qty=st.selectbox("Quantity",cols,index=cols.index(guess(["quantity","qty","netqty","netquantity"])))
            with c:
                opts=["Not supplied"]+cols; g=guess(["ltp","currentprice","lastprice","marketprice","price"])
                price=st.selectbox("Current price (optional)",opts,index=opts.index(g) if g in opts else 0)
            a,b,c=st.columns(3)
            with a:
                opts=["Not supplied"]+cols; g=guess(["averagecost","avgcost","averageprice","avgprice","buyprice"])
                avg=st.selectbox("Average cost (optional)",opts,index=opts.index(g) if g in opts else 0)
            with b:
                opts=["Not supplied"]+cols; g=guess(["marketvalue","currentvalue","holdingvalue"])
                value=st.selectbox("Market value (optional)",opts,index=opts.index(g) if g in opts else 0)
            with c:
                opts=["Not supplied"]+cols; g=guess(["investedvalue","costvalue","totalcost"])
                invested=st.selectbox("Invested value (optional)",opts,index=opts.index(g) if g in opts else 0)
            if st.button("Analyse with this mapping",type="primary",use_container_width=True):
                try:
                    mapping={"symbol":sym,"quantity":qty}
                    for k,v in [("price",price),("avg",avg),("value",value),("invested",invested)]:
                        if v!="Not supplied": mapping[k]=v
                    new,issues=import_holdings(raw,mapping)
                    st.session_state.atlas_holdings=new; st.session_state.atlas_issues=issues
                    st.session_state.atlas_source=upload.name; st.session_state.atlas_source_sha256=hashlib.sha256(upload.getvalue()).hexdigest()
                    st.session_state.atlas_analysed=True
                    st.session_state.atlas_import_error=""; st.rerun()
                except Exception as exc: st.error(f"Import failed: {exc}")
    panel_close()

    # Transaction-ledger analytics are independent of the snapshot import above.
    heading("Transaction ledger / FIFO accounting","Upload a transaction-level CSV to calculate realised P&L, open-lot cost basis, dividends and cash balance.")
    st.caption("Required columns: date, action, symbol, quantity, price, fees, taxes, amount. Actions: BUY, SELL, DIVIDEND, DEPOSIT, WITHDRAWAL. Leave unused fields blank. Accounting convention: FIFO; buy costs capitalise fees/taxes; sell proceeds are net of fees/taxes.")
    ledger_template=pd.DataFrame(columns=["date","action","symbol","quantity","price","fees","taxes","amount"])
    st.download_button("Download ledger CSV template",ledger_template.to_csv(index=False).encode("utf-8"),"atlas-transaction-ledger-template.csv","text/csv",key="atlas_ledger_template")
    ledger_upload=st.file_uploader("Upload transaction ledger CSV",type=["csv"],key="atlas_transaction_ledger")
    if ledger_upload is not None:
        try:
            ledger_frame=pd.read_csv(ledger_upload)
            _corporate_events=pd.DataFrame()
            _normalized_ledger_for_identity=normalise_ledger(ledger_frame)
            _corporate_symbols=_normalized_ledger_for_identity["symbol"].dropna().astype(str).str.strip().str.upper().unique().tolist()
            _corporate_isins=sorted({
                SYMBOL_TO_ISIN[symbol] for symbol in _corporate_symbols
                if symbol in SYMBOL_TO_ISIN
            })
            _corporate_store_configured=bool(os.getenv("ATLAS_CORPORATE_ACTIONS_DATABASE_URL") or os.getenv("ATLAS_APP_DATABASE_URL"))
            if _corporate_isins and _corporate_store_configured:
                try:
                    _corporate_events=load_verified_nse_corporate_actions(isins=_corporate_isins)
                except Exception as exc:
                    st.warning(f"Verified NSE corporate-action feed unavailable; FIFO results use unadjusted transactions: {exc}")
            elif not _corporate_store_configured:
                st.warning("Corporate-action database is not configured; FIFO results do not include split, bonus or dividend event adjustments.")
            try:
                ledger_result=process_ledger(
                    ledger_frame,
                    symbol_to_isin=SYMBOL_TO_ISIN,
                    corporate_actions=_corporate_events,
                )
            except CorporateActionAccountingError as exc:
                st.warning(f"Corporate-action evidence failed validation; no actions were applied to FIFO lots: {exc}")
                ledger_result=process_ledger(ledger_frame,symbol_to_isin=SYMBOL_TO_ISIN)
            corporate_dividends=ledger_result.dividend_entitlements
            if ledger_result.applied_corporate_action_ids:
                st.caption(
                    f"Applied {len(ledger_result.applied_corporate_action_ids)} verified NSE corporate-action "
                    "events chronologically through the FIFO ledger. Only exact-ISIN, verified events are applied."
                )
            elif _corporate_store_configured:
                st.caption("No verified NSE corporate-action events were applied to the open FIFO lots. The RSS feed is incomplete; absence of an applied event is not proof that no action occurred.")
            if ledger_result.open_lots["isin"].isna().any():
                st.warning("Some open FIFO lots lack an exact NIFTY 500 ISIN mapping and were excluded from corporate-action adjustment.")
            if not corporate_dividends.empty:
                st.info("Estimated dividend entitlements are shown separately and are not added to ledger cash; reconcile them against broker statement payments to avoid double counting.")
                st.dataframe(corporate_dividends,use_container_width=True,hide_index=True)
            if AUTHENTICATED_USER_ID:
                persist_col1, persist_col2, persist_col3 = st.columns([1, 1, 1.2])
                with persist_col1:
                    persist_account = st.text_input("Private account name", value="Primary portfolio", key="atlas_persist_account")
                with persist_col2:
                    persist_broker = st.text_input("Broker", value="Broker statement", key="atlas_persist_broker")
                with persist_col3:
                    st.caption("Imports are tenant-isolated. Exact repeated rows are flagged for review, not silently double-counted.")
                if st.button("Save ledger to private workspace", type="primary", key="atlas_save_ledger"):
                    try:
                        _digest = hashlib.sha256(ledger_upload.getvalue()).hexdigest()
                        _saved = persist_ledger_import(
                            ledger_frame,
                            user_id=AUTHENTICATED_USER_ID,
                            account_name=persist_account,
                            broker_name=persist_broker,
                            file_sha256=_digest,
                        )
                        st.success(
                            f"Ledger {_saved['status']}: {_saved['accepted_count']} accepted, "
                            f"{_saved['review_count']} rows require duplicate review."
                        )
                        _statement_rows=list_statement_rows(
                            user_id=AUTHENTICATED_USER_ID,batch_id=_saved["batch_id"]
                        )
                        if not _statement_rows.empty:
                            with st.expander("Broker statement reconciliation details",expanded=_saved["review_count"]>0):
                                st.dataframe(_statement_rows,use_container_width=True,hide_index=True)
                    except Exception as exc:
                        st.error(f"Private ledger persistence unavailable: {exc}")
            elif AUTH_REQUIRED:
                st.error("A signed-in identity is required to save a private portfolio.")
            else:
                st.caption("This session is not authenticated. Enable ATLAS_REQUIRE_AUTH and configure Streamlit OIDC to save private portfolio data.")
            l1,l2,l3,l4=st.columns(4)
            with l1: metric("REALISED P&L",money(ledger_result.realised_pnl),"FIFO, net of sell charges")
            with l2: metric("DIVIDEND INCOME",money(ledger_result.dividend_income),"Retained as ledger cash")
            with l3: metric("LEDGER CASH",money(ledger_result.cash_balance),"Deposits + proceeds + dividends − buys − withdrawals")
            with l4: metric("OPEN POSITIONS",str(len(ledger_result.positions)),"Remaining FIFO lots")
            if ledger_result.minimum_cash_balance < -1e-9:
                st.warning(
                    f"Ledger cash fell to {money(ledger_result.minimum_cash_balance)} "
                    f"on {ledger_result.minimum_cash_date.date()}. Later deposits may have "
                    "restored the closing balance; this interim funding shortfall remains "
                    "visible. Confirm whether margin, opening cash or omitted transactions apply."
                )
            st.dataframe(ledger_result.positions,use_container_width=True,hide_index=True)
            if not ledger_result.transactions.empty:
                with st.expander("Realised trade accounting"):
                    st.dataframe(ledger_result.transactions,use_container_width=True,hide_index=True)
            try:
                symbols=ledger_result.positions["symbol"].tolist()
                if symbols:
                    latest_prices, ledger_as_of=fetch_portfolio_mark_prices(symbols)
                else:
                    # A fully liquidated or cash-only account still has a
                    # meaningful terminal value and should remain measurable.
                    latest_prices={}
                    ledger_as_of=datetime.now(timezone.utc)
                marked=portfolio_valuation(ledger_result,latest_prices)
                if symbols:
                    st.caption(f"Latest available price coverage: {marked['price_coverage_pct']:.1f}% · Raw close prices; third-party data, not exchange-authorised.")
                else:
                    st.caption("Cash-only valuation; no open securities require market prices.")
                if pd.notna(marked["market_value"]):
                    st.metric("ESTIMATED LEDGER EQUITY",money(marked["market_value"]),"Open positions + ledger cash")
                    try:
                        if ledger_as_of is None: raise LedgerError("No valid valuation timestamp is available for XIRR.")
                        rate=xirr(ledger_result.external_flows,marked["market_value"],ledger_as_of)
                        st.metric("MONEY-WEIGHTED RETURN (XIRR)",f"{rate:+.2f}%","Annualised · external deposits/withdrawals and terminal value")
                    except LedgerError as exc:
                        st.info(f"XIRR unavailable: {exc}")
                else:
                    st.info("Full portfolio valuation and XIRR are unavailable because one or more open positions lack a usable price.")
            except Exception as exc:
                st.warning(f"Ledger valuation unavailable: {exc}")
        except (LedgerError,ValueError,TypeError,KeyError) as exc:
            st.error(f"Transaction ledger could not be processed: {exc}")

    if not st.session_state.get("atlas_analysed",False):
        st.markdown('<div class="panel"><div class="eyebrow">AWAITING YOUR DATA</div><h3>No portfolio has been analysed</h3><p>Your metrics will appear only after you upload and analyse your own holdings. ATLAS will not show a made-up sample portfolio as if it were yours.</p></div>',unsafe_allow_html=True)
    else:
        h,total=analyse(st.session_state.atlas_holdings.copy())
        if AUTHENTICATED_USER_ID:
            persist_a, persist_b, persist_c = st.columns([1,1,1.2])
            with persist_a:
                holdings_account=st.text_input("Snapshot account",value="Primary portfolio",key="atlas_holdings_account")
            with persist_b:
                holdings_broker=st.text_input("Snapshot broker",value="Broker statement",key="atlas_holdings_broker")
            with persist_c:
                if st.button("Save holdings snapshot",key="atlas_save_holdings",type="primary"):
                    try:
                        source_hash=st.session_state.get("atlas_source_sha256")
                        if not source_hash: raise PortfolioStoreError("Re-upload the source statement to establish its file hash.")
                        saved_snapshot=persist_holdings_snapshot(
                            h.copy(),
                            user_id=AUTHENTICATED_USER_ID,
                            account_name=holdings_account,
                            broker_name=holdings_broker,
                            file_sha256=source_hash,
                            validation_issues=st.session_state.get("atlas_issues",[]),
                        )
                        st.success(f"Holdings snapshot {saved_snapshot['status']}: {saved_snapshot['snapshot_id']}")
                    except Exception as exc: st.error(f"Could not persist holdings snapshot: {exc}")
            try:
                _saved_snapshots=list_holdings_snapshots(user_id=AUTHENTICATED_USER_ID)
                if not _saved_snapshots.empty:
                    with st.expander("Saved holdings snapshots"):
                        st.dataframe(_saved_snapshots,use_container_width=True,hide_index=True)
            except Exception as exc: st.warning(f"Saved holdings history unavailable: {exc}")
        cost=h["Cost value"].sum(min_count=len(h)); pnl=h["P&L"].sum(min_count=len(h))
        ret=(total/cost-1)*100 if pd.notna(cost) and cost>0 else np.nan
        st.caption(f"ANALYSIS SOURCE · {st.session_state.atlas_source} · {len(h)} unique positions")
        a,b,c,d=st.columns(4)
        with a: metric("MARKET VALUE",money(total),f"{len(h)} unique positions")
        with b: metric("INVESTED VALUE",money(cost) if pd.notna(cost) else "Incomplete","Imported cost basis")
        with c: metric("UNREALISED P&L",money(pnl) if pd.notna(pnl) else "N/A",f"{ret:+.2f}% on cost" if pd.notna(ret) else "Cost basis incomplete")
        with d: metric("LARGEST POSITION",f'{h["Weight %"].max():.1f}%',str(h.iloc[0].Symbol))
        left,right=st.columns([.85,1.15])
        with left:
            panel_open("ALLOCATION","Where your capital sits")
            fig=px.pie(h,names="Symbol",values="Market value",hole=.66,color_discrete_sequence=px.colors.qualitative.Bold)
            fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",margin=dict(l=0,r=0,t=10,b=0),height=340)
            st.plotly_chart(fig,use_container_width=True); panel_close()
        with right:
            panel_open("POSITION LEDGER","Holdings breakdown")
            st.dataframe(h.style.format({"Quantity":"{:,.2f}","Average cost":"₹{:,.2f}","Current price":"₹{:,.2f}","Market value":"₹{:,.2f}","Cost value":"₹{:,.2f}","P&L":"₹{:,.2f}","Return %":"{:+.2f}%","Weight %":"{:.2f}%"}),use_container_width=True,hide_index=True); panel_close()
        if st.session_state.atlas_issues:
            with st.expander("Data validation notes",expanded=True):
                for issue in st.session_state.atlas_issues: st.warning(issue)
        st.download_button("Export portfolio analysis",h.to_csv(index=False).encode("utf-8"),"atlas-portfolio-analysis.csv","text/csv")
        heading("Portfolio intelligence","Historical risk, concentration, momentum and practical portfolio-improvement actions.")
        profile_col,horizon_col=st.columns(2)
        with profile_col:
            risk_profile=st.selectbox("Risk profile",["Conservative","Balanced","Growth-oriented"],index=1,key="atlas_risk_profile")
        with horizon_col:
            horizon=st.selectbox("Investment horizon",["Under 2 years","2–5 years","5–7 years","7+ years"],index=2,key="atlas_horizon")
        with st.spinner("Analysing available one-year price history for your holdings…"):
            try:
                hist=fetch_portfolio_history(h["Symbol"].tolist())
            except Exception:
                hist=pd.DataFrame()
        available=[sym for sym in h["Symbol"] if sym in hist.columns] if not hist.empty else []
        adjusted_exclusions=hist.attrs.get("excluded_symbols",{}) if isinstance(hist,pd.DataFrame) else {}
        if adjusted_exclusions:
            excluded_holdings={sym:reason for sym,reason in adjusted_exclusions.items() if sym in set(h["Symbol"])}
            if excluded_holdings:
                st.warning(
                    f"{len(excluded_holdings)} holding(s) were excluded from historical total-return "
                    "and risk analytics because adjusted-close data was unavailable or invalid. "
                    "Raw close was not substituted."
                )
                with st.expander("Adjusted-price exclusions"):
                    st.dataframe(
                        pd.DataFrame(
                            [{"Symbol":sym,"Reason":reason} for sym,reason in excluded_holdings.items()]
                        ),
                        use_container_width=True,hide_index=True,
                    )
        risk_table=pd.DataFrame()
        portfolio_daily=pd.Series(dtype=float)
        if available:
            prices=hist[available].dropna(how="all")
            returns=prices.pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan)
            weights_map=h.set_index("Symbol")["Weight %"].to_dict()
            matched_weights=pd.Series({sym:weights_map[sym] for sym in available},dtype=float)
            coverage=float(matched_weights.sum())
            matched_weights=matched_weights/matched_weights.sum()
            complete_returns=returns[available].dropna(how="any")
            portfolio_daily=complete_returns.mul(matched_weights,axis=1).sum(axis=1)
            rows=[]
            for sym in available:
                r=returns[sym].dropna()
                if len(r)<30: continue
                vol=float(r.std(ddof=1)*np.sqrt(252)*100)
                wealth=(1+r).cumprod()
                dd=float(((wealth/wealth.cummax())-1).min()*100)
                last=float(prices[sym].dropna().iloc[-1])
                first=float(prices[sym].dropna().iloc[0])
                momentum=float((last/first-1)*100) if first>0 else np.nan
                ma50=float(prices[sym].dropna().tail(50).mean()) if len(prices[sym].dropna())>=50 else np.nan
                ma200=float(prices[sym].dropna().tail(200).mean()) if len(prices[sym].dropna())>=200 else np.nan
                trend="Above 50D & 200D" if pd.notna(ma200) and last>ma50>ma200 else ("Below long-term trend" if pd.notna(ma200) and last<ma200 else "Mixed / limited history")
                rows.append({"Symbol":sym,"Weight %":weights_map[sym],"Annualised volatility %":vol,"Max drawdown %":dd,"1Y price change %":momentum,"Trend":trend})
            if rows:
                risk_table=pd.DataFrame(rows)
                # Relative risk score ranks holdings within this portfolio; it is not a probability of loss.
                vol_rank=risk_table["Annualised volatility %"].rank(pct=True)
                dd_rank=risk_table["Max drawdown %"].abs().rank(pct=True)
                risk_table["Relative risk score"]=(100*(.55*vol_rank+.45*dd_rank)).round(0).astype(int)
                risk_table["Risk band"]=pd.cut(risk_table["Relative risk score"],[-1,33,66,101],labels=["Lower","Moderate","Higher"])
                risk_table=risk_table.sort_values(["Relative risk score","Weight %"],ascending=[False,False])
                portfolio_vol=float(portfolio_daily.std(ddof=1)*np.sqrt(252)*100) if len(portfolio_daily)>2 else np.nan
                portfolio_var=float(-np.quantile(portfolio_daily,.05)*100) if len(portfolio_daily)>20 else np.nan
                benchmark_daily=returns["NIFTY 50"].dropna() if "NIFTY 50" in returns.columns else pd.Series(dtype=float)
                paired=pd.concat([portfolio_daily.rename("portfolio"),benchmark_daily.rename("benchmark")],axis=1).dropna()
                beta=float(paired["portfolio"].cov(paired["benchmark"])/paired["benchmark"].var()) if len(paired)>30 and paired["benchmark"].var()>0 else np.nan
                wealth=(1+portfolio_daily).cumprod()
                portfolio_dd=float(((wealth/wealth.cummax())-1).min()*100) if len(wealth)>2 else np.nan
                c1,c2,c3,c4=st.columns(4)
                with c1: metric("HISTORY COVERAGE",f"{coverage:.1f}%","Portfolio weight with price history")
                with c2: metric("ANNUALISED VOLATILITY",f"{portfolio_vol:.1f}%" if pd.notna(portfolio_vol) else "N/A","Weighted daily-return proxy")
                with c3: metric("DAILY VaR · 95%",f"{portfolio_var:.2f}%" if pd.notna(portfolio_var) else "N/A","Historical one-day loss threshold")
                with c4: metric("HISTORICAL DRAWDOWN",f"{portfolio_dd:.1f}%" if pd.notna(portfolio_dd) else "N/A","From reconstructed return series")
                st.markdown(f"**Estimated beta vs NIFTY 50:** {beta:.2f}" if pd.notna(beta) else "**Estimated beta vs NIFTY 50:** unavailable (insufficient overlapping history)")
                if len(paired)>30:
                    comparison=pd.DataFrame({"Portfolio proxy":(1+paired["portfolio"]).cumprod()*100,"NIFTY 50":(1+paired["benchmark"]).cumprod()*100},index=paired.index)
                    comparison=comparison.reset_index(names="Date").melt(id_vars="Date",var_name="Series",value_name="Growth of 100")
                    fig=px.line(comparison,x="Date",y="Growth of 100",color="Series",template="plotly_dark",title="Portfolio proxy vs NIFTY 50 · growth of 100")
                    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",height=300,margin=dict(l=10,r=10,t=45,b=10),legend_title=None)
                    st.plotly_chart(fig,use_container_width=True)
                st.caption("Risk estimates use up to one year of validated adjusted-close history for total-return analysis. Instruments without complete, positive, finite adjusted-close observations are excluded; raw close is reserved for current mark-to-market valuation. Portfolio history is a current-weight proxy, not a time-weighted account return. VaR is not a maximum-loss estimate.")
                heading("Holding-level risk ranking","Higher scores mean higher observed volatility and drawdown relative to the other holdings in this portfolio.")
                display_risk=risk_table.copy()
                st.dataframe(display_risk.style.format({"Weight %":"{:.2f}%","Annualised volatility %":"{:.1f}%","Max drawdown %":"{:.1f}%","1Y price change %":"{:+.1f}%"}),use_container_width=True,hide_index=True)
                riskiest=risk_table.iloc[0]
                strongest=risk_table.sort_values(["1Y price change %","Relative risk score"],ascending=[False,True]).iloc[0]
                x1,x2=st.columns(2)
                with x1:
                    panel_open("RISK WATCH","Highest observed risk")
                    st.markdown(f"**{riskiest['Symbol']}** has the highest relative risk score (**{int(riskiest['Relative risk score'])}/100**) in the holdings with sufficient history. Annualised volatility: **{riskiest['Annualised volatility %']:.1f}%**; historical drawdown: **{riskiest['Max drawdown %']:.1f}%**.")
                    panel_close()
                with x2:
                    panel_open("HISTORICAL LEADER","Strongest recent price profile")
                    st.markdown(f"**{strongest['Symbol']}** has the strongest one-year price change among holdings with sufficient history (**{strongest['1Y price change %']:+.1f}%**). This is a historical momentum observation, not a declaration that it is the best or safest stock to buy.")
                    panel_close()
            else:
                st.warning("Price history was returned, but fewer than 30 usable daily observations were available for the holdings.")
        else:
            st.warning("Historical price data could not be retrieved for the uploaded holdings. Your statement-based allocation and P&L remain available; historical risk cannot be estimated reliably until data is available.")
        heading("Portfolio construction review","A practical review of concentration and the selected risk profile.")
        weights=h["Weight %"].to_numpy()
        top=float(weights.max()); top3=float(np.sort(weights)[-min(3,len(weights)):].sum()); n=len(h)
        target={"Conservative":15,"Balanced":20,"Growth-oriented":30}[risk_profile]
        flags=[]
        if top>target:
            flags.append(("HIGH",f"{h.iloc[0].Symbol} is {top:.1f}% of the portfolio, above the {target}% single-position review threshold for a {risk_profile.lower()} profile. Consider whether this exposure is intentional before adding more."))
        if top3>55:
            flags.append(("MEDIUM",f"Your three largest positions represent {top3:.1f}% of portfolio value. Check whether they share sector, rate, commodity or business-cycle risks."))
        if n<8:
            flags.append(("MEDIUM",f"The portfolio has {n} positions. Diversification may be limited; adding more names is not automatically better unless they bring genuinely different risk exposures."))
        if risk_table.empty:
            flags.append(("REVIEW","Individual-stock historical risk is unavailable. Do not interpret statement P&L as a risk measure."))
        elif (risk_table["Risk band"]=="Higher").any():
            names=", ".join(risk_table.loc[risk_table["Risk band"]=="Higher","Symbol"].head(3).tolist())
            flags.append(("REVIEW",f"Relative high-risk holdings: {names}. Review position size, liquidity and the underlying investment thesis."))
        for level,msg in flags:
            (st.error if level=="HIGH" else st.warning if level=="MEDIUM" else st.info)(f"{level} · {msg}")
        heading("Forward plan","Guidance should reflect your time horizon and capacity to absorb losses.")
        guidance=[]
        if risk_profile=="Conservative":
            guidance += ["Prioritise capital preservation, liquidity and lower portfolio drawdown; avoid allowing a single volatile position to dominate.","Review whether concentrated single-stock exposure is appropriate; consider diversified instruments only after checking their costs and risks."]
        elif risk_profile=="Balanced":
            guidance += ["Keep a deliberate core/satellite structure and set position-size limits before adding to winners.","Rebalance when a holding breaches its target allocation or when the original investment thesis changes—not simply because of short-term price noise."]
        else:
            guidance += ["Accept higher volatility only where the business thesis, valuation and downside case are documented.","Use position sizing and a cash reserve so that one adverse earnings event does not impair the entire portfolio."]
        if horizon in ["Under 2 years","2–5 years"]:
            guidance.append("For this horizon, match equity exposure to the date the money is needed; avoid relying on volatile equities for near-term liabilities.")
        else:
            guidance.append("For a longer horizon, review business quality, earnings growth, cash conversion, leverage, valuation and governance at each results cycle.")
        guidance += ["Before any new purchase, record the thesis, valuation range, expected catalyst, downside case and condition that would invalidate the thesis.","Compare holdings against a suitable benchmark and review sector overlap, liquidity, taxes and transaction costs before rebalancing."]
        for item in guidance: st.markdown("- "+item)
        st.caption("ATLAS provides research and portfolio diagnostics, not personalised regulated investment advice. Historical risk and momentum do not establish future returns. Fundamental quality and valuation checks are required before describing any stock as attractive.")
        if st.button("Refresh historical risk data",key="refresh_portfolio_risk"):
            fetch_portfolio_history.clear()
            st.rerun()
        st.markdown('<div class="smallnote">Market values use the uploaded statement. Historical risk is calculated only where provider price history is available; unavailable symbols are explicitly excluded and coverage is shown.</div>',unsafe_allow_html=True)
    

elif page=="Research Workspace":
    hero("PRIVATE RESEARCH WORKSPACE","Save your process. <em>Keep your evidence.</em>","Private watchlists, reproducible scan configurations, EOD price alerts and research notes. All saved objects are scoped to your authenticated account.")
    if not AUTHENTICATED_USER_ID:
        st.info("Sign in is required. Set ATLAS_REQUIRE_AUTH=true and configure Streamlit OIDC before using private research storage.")
    elif not os.getenv("ATLAS_APP_DATABASE_URL"):
        st.warning("Private storage is not configured. Set ATLAS_APP_DATABASE_URL and apply migration 006 before saving.")
    else:
        tab_watch, tab_scans, tab_alerts, tab_notes = st.tabs(["Watchlists","Saved scans","Price alerts","Research notes"])
        with tab_watch:
            heading("Private watchlists","Save up to 500 validated NIFTY 500 symbols per watchlist.")
            watch_name=st.text_input("Watchlist name",key="atlas_watchlist_name")
            watch_symbols=st.text_area("Symbols (comma or newline separated)",key="atlas_watchlist_symbols")
            if st.button("Save watchlist",key="atlas_save_watchlist",type="primary"):
                symbols=list(dict.fromkeys(x.strip().upper() for x in watch_symbols.replace(",", "\\n").splitlines() if x.strip()))
                allowed={symbol for symbol,_ in NIFTY_UNIVERSE}
                invalid=[symbol for symbol in symbols if symbol not in allowed]
                if invalid:
                    st.error("Unknown or unreconciled NIFTY 500 symbols: "+", ".join(invalid[:20]))
                else:
                    try:
                        watch_id=save_watchlist(user_id=AUTHENTICATED_USER_ID,name=watch_name,symbols=symbols)
                        st.success(f"Saved watchlist {watch_id}.")
                    except Exception as exc: st.error(f"Could not save watchlist: {exc}")
            try:
                saved_watchlists=list_watchlists(user_id=AUTHENTICATED_USER_ID)
                if not saved_watchlists.empty:
                    st.dataframe(saved_watchlists,use_container_width=True,hide_index=True)
                else: st.caption("No saved watchlists yet.")
            except Exception as exc: st.error(f"Could not load saved watchlists: {exc}")

        with tab_scans:
            heading("Reproducible scan configurations","Store filter definitions, universe and analysis parameters; results are not frozen as current market facts.")
            scan_name=st.text_input("Scan name",key="atlas_scan_name")
            scan_type=st.selectbox("Scan type",["fundamental","technical","sector","custom"],key="atlas_scan_type")
            scan_config=st.text_area("Configuration JSON",value='{"universe":"NIFTY500","filters":{},"version":1}',height=130,key="atlas_scan_config")
            if st.button("Save scan configuration",key="atlas_save_scan",type="primary"):
                try:
                    configuration=json.loads(scan_config)
                    if not isinstance(configuration,dict): raise ValueError("Configuration must be a JSON object.")
                    scan_id=save_scan(user_id=AUTHENTICATED_USER_ID,name=scan_name,scan_type=scan_type,configuration=configuration)
                    st.success(f"Saved scan {scan_id}.")
                except Exception as exc: st.error(f"Could not save scan: {exc}")
            try:
                saved_scans=list_saved_scans(user_id=AUTHENTICATED_USER_ID)
                if not saved_scans.empty: st.dataframe(saved_scans,use_container_width=True,hide_index=True)
                else: st.caption("No saved scans yet.")
            except Exception as exc: st.error(f"Could not load saved scans: {exc}")

        with tab_alerts:
            heading("EOD price alerts","Evaluate saved price thresholds on demand using timestamped third-party daily closes. These are not exchange-authorised real-time alerts.")
            alert_name=st.text_input("Alert name",key="atlas_alert_name")
            alert_symbols=[symbol for symbol,_ in NIFTY_UNIVERSE]
            if alert_symbols:
                alert_symbol=st.selectbox("Symbol",alert_symbols,key="atlas_alert_symbol")
            else:
                alert_symbol=st.text_input("Symbol",key="atlas_alert_symbol_fallback").strip().upper()
            alert_type=st.selectbox("Condition",["price_above","price_below","daily_change_pct_above","daily_change_pct_below"],key="atlas_alert_type")
            threshold=st.number_input("Threshold (₹ for price; % for daily change)",value=100.0,key="atlas_alert_threshold")
            if st.button("Save price alert",key="atlas_save_alert",type="primary"):
                try:
                    alert_id=save_alert(
                        user_id=AUTHENTICATED_USER_ID,name=alert_name,alert_type=alert_type,
                        configuration={"symbol":alert_symbol,"threshold":float(threshold)},
                    )
                    st.success(f"Saved alert {alert_id}.")
                except Exception as exc: st.error(f"Could not save alert: {exc}")
            try:
                saved_alerts=list_alerts(user_id=AUTHENTICATED_USER_ID)
                if not saved_alerts.empty:
                    st.dataframe(saved_alerts,use_container_width=True,hide_index=True)
                    if st.button("Evaluate enabled alerts now",key="atlas_evaluate_alerts"):
                        enabled=saved_alerts.loc[saved_alerts["is_enabled"].astype(bool)]
                        symbols=sorted({
                            str(item.get("symbol","")).upper()
                            for item in enabled["configuration"]
                            if isinstance(item,dict) and item.get("symbol")
                        })
                        with st.spinner("Retrieving timestamped EOD observations…"):
                            observations=fetch_alert_observations(symbols)
                        evaluations=[]
                        for alert in enabled.itertuples(index=False):
                            try:
                                config=alert.configuration if isinstance(alert.configuration,dict) else json.loads(alert.configuration)
                                observation=observations.get(str(config.get("symbol","")).upper())
                                if not observation: raise AlertEvaluationError("No valid provider observation for this symbol.")
                                result=evaluate_price_alert(alert.alert_type,config,observation)
                                record_alert_evaluation(user_id=AUTHENTICATED_USER_ID,alert_id=str(alert.alert_id),triggered=result["triggered"])
                                evaluations.append(result)
                            except Exception as exc:
                                evaluations.append({"symbol":str(getattr(alert,"name","Alert")),"triggered":False,"error":str(exc)})
                        if evaluations:
                            evaluation_frame=pd.DataFrame(evaluations)
                            st.dataframe(evaluation_frame,use_container_width=True,hide_index=True)
                            triggered=[item for item in evaluations if item.get("triggered")]
                            if triggered: st.warning(f"{len(triggered)} alert condition(s) triggered.")
                            else: st.success("No saved alert conditions triggered on the retrieved observations.")
                        else: st.caption("No enabled alerts to evaluate.")
                else: st.caption("No saved alerts yet.")
            except Exception as exc: st.error(f"Could not load/evaluate alerts: {exc}")
            st.caption("Alert evaluation is currently user-initiated in the workspace. Email, push and scheduled background delivery require a configured notification service and deployment credentials.")

        with tab_notes:
            heading("Research notes","Store thesis notes against exact NSE symbols.")
            note_symbols=[symbol for symbol,_ in NIFTY_UNIVERSE]
            if note_symbols: note_symbol=st.selectbox("Company",note_symbols,key="atlas_note_symbol")
            else: note_symbol=st.text_input("NSE symbol",key="atlas_note_symbol_fallback").strip().upper()
            note_title=st.text_input("Note title",key="atlas_note_title")
            note_body=st.text_area("Research note",height=160,key="atlas_note_body")
            note_tags=st.text_input("Tags (comma separated)",key="atlas_note_tags")
            if st.button("Save research note",key="atlas_save_note",type="primary"):
                try:
                    note_id=save_research_note(
                        user_id=AUTHENTICATED_USER_ID,symbol=note_symbol,title=note_title,
                        note_body=note_body,tags=[x.strip() for x in note_tags.split(",") if x.strip()],
                    )
                    st.success(f"Saved note {note_id}.")
                except Exception as exc: st.error(f"Could not save research note: {exc}")
            try:
                notes=list_research_notes(user_id=AUTHENTICATED_USER_ID)
                if not notes.empty: st.dataframe(notes,use_container_width=True,hide_index=True)
                else: st.caption("No research notes yet.")
            except Exception as exc: st.error(f"Could not load research notes: {exc}")

        with st.expander("Delete my private workspace",expanded=False):
            st.warning("This permanently deletes your saved portfolios, broker imports, holdings snapshots, watchlists, scans, alerts and research notes. It does not delete the OIDC identity or exchange-wide ATLAS data.")
            delete_confirmation=st.text_input("Type DELETE to confirm",key="atlas_delete_workspace_confirmation")
            if st.button("Permanently delete my workspace",key="atlas_delete_workspace",type="secondary"):
                if delete_confirmation != "DELETE":
                    st.error("Exact confirmation text is required.")
                else:
                    try:
                        deleted_counts=delete_user_workspace(user_id=AUTHENTICATED_USER_ID)
                        st.success(f"Private workspace deleted. Records removed: {deleted_counts}")
                        st.rerun()
                    except Exception as exc: st.error(f"Workspace deletion failed: {exc}")

elif page=="Services":
    hero("WHAT ATLAS OFFERS / RESEARCH SERVICES","A connected research <em>workflow.</em>","ATLAS is designed to help investors and analysts move from market observation to portfolio measurement and structured research. These are the current capabilities and the roadmap—not claims that unfinished tools are already operational.")
    services=[
    ("01","Market Monitor","Benchmark monitoring plus daily quote coverage for the validated NIFTY 500 universe; intraday polling is restricted to a smaller liquid subset.","Available in this build; third-party data"),
    ("02","Portfolio Review","CSV/Excel holdings import, validation, duplicate consolidation, allocation, cost basis and unrealised P&L.","Available in this build"),
    ("03","Portfolio Construction","Concentration diagnostics, top-position exposure, missing cost-basis flags and prioritised review prompts.","Available in this build"),
    ("04","Equity Research","Company fundamentals, financial statements, valuation, peer comparison and earnings-quality analysis.","Planned"),
    ("05","News & Events Intelligence","Company-matched news, corporate announcements, earnings calendar and event-impact research.","Planned"),
    ("06","Quantitative Research","Backtesting, benchmark comparison, walk-forward validation, portfolio optimisation and scenario analysis.","Planned"),
    ("07","Risk Analytics","Volatility, drawdown, VaR, expected shortfall, factor exposure and stress testing.","Planned"),
    ("08","Research Workspace","Tenant-scoped watchlists, saved scan configurations, EOD price alerts and research notes are implemented; OIDC and private database deployment are required to activate persistence.","Implemented; deployment-gated"),
    ("09","Market Scanners","On-demand daily technical screening across the reconciled NIFTY 500 universe, with RSI, trend, MACD, volume filters and coverage diagnostics.","Available in this build")]
    for i in range(0,len(services),2):
        a,b=st.columns(2)
        for col,item in zip([a,b],services[i:i+2]):
            with col:
                panel_open("SERVICE / "+item[0],item[1])
                st.markdown(item[2])
                st.markdown(f'<span class="tag">{item[3]}</span>',unsafe_allow_html=True)
                panel_close()
    st.info("Roadmap items are not represented as available functionality. Market quotes are third-party indicative data; portfolio analytics rely on user-supplied files.")

elif page=="About":
    hero("ABOUT ATLAS / PRODUCT PRINCIPLES","Built for research, not <em>noise.</em>","ATLAS Finance is an independent financial analytics project focused on Indian equities. Its purpose is to make market context, portfolio exposures and research workflows easier to inspect.")
    heading("Why ATLAS exists")
    st.markdown("Investors often work across disconnected tools: one for prices, another for holdings, another for company research and another for risk. ATLAS aims to bring these workflows into a coherent workspace with transparent calculations and explicit data limitations.")
    a,b=st.columns(2)
    with a:
        panel_open("PRINCIPLE 01","Evidence over presentation")
        st.markdown("A polished chart is not evidence. ATLAS should identify the source, timestamp, coverage and assumptions behind every important output.")
        panel_close()
        panel_open("PRINCIPLE 02","Explainable analytics")
        st.markdown("Portfolio calculations and diagnostic rules should be inspectable, reproducible and testable—not hidden behind opaque scores.")
        panel_close()
    with b:
        panel_open("PRINCIPLE 03","User-controlled research")
        st.markdown("The user supplies portfolio data and makes their own decisions. ATLAS does not place orders or claim to manage capital.")
        panel_close()
        panel_open("PRINCIPLE 04","Honest product boundaries")
        st.markdown("Features are labelled available or planned. Third-party market data is not described as exchange-authorised real-time data.")
        panel_close()
    heading("Current product status")
    st.markdown("This is a development-stage research application. It is not a registered broker, exchange, portfolio manager, investment adviser or research analyst. No SEBI registration or endorsement is claimed.")

else:
    hero("LEGAL / TERMS OF USE","Clear boundaries. <em>Responsible research.</em>","Please read these terms before using ATLAS Finance. This development-stage application is provided for informational, educational and analytical purposes.")
    sections=[
    ("1. Acceptance","By accessing ATLAS Finance, you agree to use the application subject to these terms. If you do not agree, discontinue use."),
    ("2. Informational purpose","ATLAS provides market information, portfolio calculations and research utilities. Nothing on the platform is investment advice, a recommendation, solicitation, offer, or assurance of returns."),
    ("3. No regulated services","ATLAS does not claim to be registered with SEBI as an investment adviser, research analyst, broker, portfolio manager or exchange. No regulated service is offered through this development build."),
    ("4. Market data","Market quotes may be delayed, incomplete, stale or unavailable. Third-party data providers and exchanges control data availability and licensing. Verify important prices and corporate actions with official sources before acting."),
    ("5. User data and uploads","You are responsible for ensuring that you have the right to upload any portfolio or financial data. In development mode, uploads are processed in the application session. Private persistent storage is available only after OIDC, migration 006, a restricted application database role and deployment secrets have been configured and verified. Do not upload credentials, passwords or API keys."),
    ("6. Accuracy and availability","The application is provided on an as-is and as-available basis. Calculations depend on the accuracy, completeness and format of the supplied data. Software defects, provider outages and data errors may occur."),
    ("7. No execution or custody","ATLAS does not connect to a broker for order placement, hold funds, execute trades or take custody of assets."),
    ("8. Limitation of responsibility","To the extent permitted by applicable law, the project and its contributors disclaim liability for losses arising from reliance on platform outputs, data interruptions, calculation errors or investment decisions."),
    ("9. Intellectual property","The ATLAS name, interface and original project materials are provided for the project’s development and demonstration. Third-party names, data and marks belong to their respective owners."),
    ("10. Changes","These terms may be revised as the product evolves. Continued use after a revision constitutes acceptance of the revised terms."),
    ("11. Governing law","These terms are intended to be interpreted under the laws of India, subject to applicable mandatory consumer and data-protection laws.")
    ]
    for title,body in sections:
        panel_open("TERMS OF USE",title); st.markdown(body); panel_close()
    st.warning("This is a product-development draft, not legal advice or a lawyer-reviewed privacy policy. A separate privacy notice, data-retention policy, security review and jurisdiction-specific legal review are required before public production use.")

# Horizontal live market ticker — compact, continuous and provider-data-only.
if "atlas_quotes" in st.session_state and st.session_state.atlas_quotes is not None:
    tape=st.session_state.atlas_quotes.copy()
    tape=tape[tape["Price"].notna()].copy()
    tape=tape.drop_duplicates(subset=["Instrument"],keep="first")
    # Keep benchmark indices first, followed by the largest available equity universe.
    priority={"NIFTY 50":0,"BANK NIFTY":1,"SENSEX":2}
    tape["_priority"]=tape["Instrument"].map(priority).fillna(10)
    tape=tape.sort_values(["_priority","Instrument"],kind="stable")
    entries=[]
    for _,row in tape.iterrows():
        symbol=str(row["Instrument"])
        value=money(row["Price"])
        change=float(row["Change %"]) if pd.notna(row["Change %"]) else None
        change_text=f"{change:+.2f}%" if change is not None else "—"
        tone="positive" if change is not None and change>=0 else "negative"
        entries.append(f'<span class="market-tape-item"><b>{html_escape(symbol, quote=True)}</b><strong>{html_escape(value, quote=True)}</strong><em class="{tone}">{html_escape(change_text, quote=True)}</em></span>')
    if entries:
        tape_html="".join(entries)
        st.markdown(f'<div class="atlas-market-tape" role="region" aria-label="Indian market ticker"><div class="market-tape-track"><div class="market-tape-group">{tape_html}</div><div class="market-tape-group" aria-hidden="true">{tape_html}</div></div></div>',unsafe_allow_html=True)

# Global footer, with section navigation
st.markdown('<div class="footer"><div class="footerline"><span>◈ ATLAS FINANCE · INDIAN EQUITY RESEARCH WORKSPACE</span><span>Independent project · Development stage</span></div><hr><div class="footerline"><span>Market data: Yahoo Finance, third-party and potentially delayed. Verify independently.</span><span>Not investment advice · No order execution · No SEBI registration claimed</span></div></div>',unsafe_allow_html=True)
