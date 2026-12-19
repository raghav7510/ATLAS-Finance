from __future__ import annotations
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="ATLAS Finance",page_icon="◈",layout="wide",initial_sidebar_state="collapsed")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&family=Sora:wght@500;600;700;800&display=swap');
.stApp{background:radial-gradient(ellipse at 75% 0%,#233d7a33,transparent 35%),#080f1d;color:#eef3ff;font-family:Manrope,sans-serif}
.block-container{max-width:1500px;padding:1rem clamp(1rem,4vw,4rem) 3rem}
header[data-testid="stHeader"]{background:transparent}#MainMenu,footer{visibility:hidden}
.brandbar{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #293954;padding:8px 0 18px;margin-bottom:25px}
.brand{font:800 20px Sora;letter-spacing:-.05em}.brand b{display:inline-grid;place-items:center;border:1px solid #829cff;color:#91a9ff;border-radius:10px;width:34px;height:34px;margin-right:9px}.brand small{font:10px 'DM Mono';letter-spacing:.12em;color:#8494b2;margin-left:6px}
.status,.eyebrow,.kicker,.metric .label{font:10px 'DM Mono';letter-spacing:.13em;color:#8fa8ff}.status i{display:inline-block;background:#23c998;width:7px;height:7px;border-radius:50%;margin-right:8px}
.hero{padding:30px;border:1px solid #2b4162;border-radius:17px;background:linear-gradient(115deg,#172b49,#0d1829);margin:8px 0 22px}.hero h1{font:800 clamp(32px,4.5vw,58px)/1.12 Sora;letter-spacing:-.06em;margin:14px 0;color:#f4f7ff}.hero h1 em{font-style:normal;color:#91a9ff}.hero p{color:#a5b4cc;max-width:850px;line-height:1.8;margin:0}
.panel,.metric{background:linear-gradient(145deg,#142239,#0d1829);border:1px solid #293954;border-radius:14px;padding:18px 20px;margin-bottom:15px}.panel h3{font:700 16px Sora;margin:6px 0 13px}.metric{min-height:105px}.metric .label{color:#91a0bc}.metric .value{font:700 clamp(18px,2vw,25px) Sora;margin:10px 0 4px;color:#f5f8ff}.metric .sub{font-size:10px;color:#8b9bb8}
.stButton button,.stDownloadButton button{border-radius:9px;border:1px solid #34496b;font-weight:700;background:#172842;color:#eff4ff}.stButton button[kind="primary"]{background:#426dff;border-color:#426dff}
.stTabs [data-baseweb="tab-list"]{gap:8px;background:#0d1829;border:1px solid #263650;border-radius:10px;padding:5px}
div[data-testid="stFileUploader"]{background:#101d30;border:1px dashed #526a94;border-radius:12px;padding:12px}
div[data-testid="stDataFrame"]{border:1px solid #263650;border-radius:10px}
.footer{border-top:1px solid #25344c;padding:20px 0 0;margin-top:30px;display:flex;justify-content:space-between;color:#7586a4;font:10px 'DM Mono'}
</style>
""",unsafe_allow_html=True)

def hero(k,t,d):
    st.markdown(f'<div class="hero"><div class="kicker">{k}</div><h1>{t}</h1><p>{d}</p></div>',unsafe_allow_html=True)
def metric(k,v,s=""):
    st.markdown(f'<div class="metric"><div class="label">{k}</div><div class="value">{v}</div><div class="sub">{s}</div></div>',unsafe_allow_html=True)
def cash(v): return "₹"+format(float(v),",.2f")

def tv(kind,height=420):
    if kind=="chart":
        src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js"
        cfg='{"symbol":"NSE:NIFTY","interval":"D","timezone":"Asia/Kolkata","theme":"dark","style":"1","locale":"en","allow_symbol_change":true,"support_host":"https://www.tradingview.com"}'
    elif kind=="ticker":
        src="https://s3.tradingview.com/external-embedding/embed-widget-ticker-tape.js"
        cfg='{"symbols":[{"proName":"NSE:NIFTY","title":"NIFTY 50"},{"proName":"BSE:SENSEX","title":"SENSEX"},{"proName":"NSE:BANKNIFTY","title":"BANK NIFTY"},{"proName":"NSE:RELIANCE","title":"RELIANCE"},{"proName":"NSE:HDFCBANK","title":"HDFC BANK"},{"proName":"NSE:INFY","title":"INFOSYS"},{"proName":"NSE:TCS","title":"TCS"}],"showSymbolLogo":true,"isTransparent":true,"displayMode":"adaptive","colorTheme":"dark","locale":"en"}'
    else:
        src="https://s3.tradingview.com/external-embedding/embed-widget-market-overview.js"
        cfg='{"colorTheme":"dark","dateRange":"12M","showChart":true,"locale":"en","width":"100%","height":"100%","isTransparent":true,"showSymbolLogo":true,"tabs":[{"title":"Indices","symbols":[{"s":"NSE:NIFTY","d":"NIFTY 50"},{"s":"BSE:SENSEX","d":"SENSEX"},{"s":"NSE:BANKNIFTY","d":"BANK NIFTY"}]},{"title":"Large caps","symbols":[{"s":"NSE:RELIANCE","d":"Reliance"},{"s":"NSE:HDFCBANK","d":"HDFC Bank"},{"s":"NSE:INFY","d":"Infosys"},{"s":"NSE:TCS","d":"TCS"}]},{"title":"Global","symbols":[{"s":"NASDAQ:NDX","d":"Nasdaq 100"},{"s":"SP:SPX","d":"S&P 500"}]}]}'
    extra=65 if kind=="ticker" else 20
    body=f'<div class="tradingview-widget-container" style="height:{height}px;width:100%"><div class="tradingview-widget-container__widget" style="height:calc(100% - 32px);width:100%"></div><script src="{src}" async>{cfg}</script></div>'
    components.html(body,height=height+extra,scrolling=False)

def sample():
    return pd.DataFrame([["RELIANCE",12,1280,1420],["HDFCBANK",20,1680,1740],["INFY",25,1550,1610],["ICICIBANK",15,1220,1300],["TCS",8,3900,3820],["ITC",50,430,410],["SBIN",30,790,845]],columns=["Symbol","Quantity","AverageCost","CurrentPrice"])

def import_holdings(raw):
    x=raw.copy()
    aliases={"symbol":["symbol","ticker","stock","instrument","tradingsymbol","security","company"],"quantity":["quantity","qty","shares","units","netquantity"],"avg":["averagecost","avgcost","averageprice","avgprice","buyprice","costprice"],"price":["currentprice","ltp","lastprice","marketprice","price","close"],"value":["marketvalue","currentvalue","holdingvalue","value"],"invested":["investedvalue","costvalue","totalcost","buyvalue"]}
    x.columns=[str(c).lower().replace(" ","").replace("_","") for c in x.columns]
    m={k:next((c for c in x.columns if c in v),None) for k,v in aliases.items()}
    if not m["symbol"] or not m["quantity"]: raise ValueError("File must contain Symbol and Quantity/Qty columns.")
    issues=[]; rows=[]
    for i,r in x.iterrows():
        sym=str(r[m["symbol"]]).strip().upper()
        q=pd.to_numeric(str(r[m["quantity"]]).replace(",",""),errors="coerce")
        if not sym or sym=="NAN" or pd.isna(q) or q<=0:
            issues.append(f"Row {i+2}: invalid symbol or quantity; excluded."); continue
        def val(k):
            if not m[k]: return np.nan
            return pd.to_numeric(str(r[m[k]]).replace("₹","").replace(",",""),errors="coerce")
        avg,price,value,invested=val("avg"),val("price"),val("value"),val("invested")
        mv=q*price if pd.notna(price) and price>0 else (value if pd.notna(value) and value>0 else (q*avg if pd.notna(avg) and avg>0 else np.nan))
        if pd.isna(mv) or mv<=0:
            issues.append(f"Row {i+2} ({sym}): no usable current price, market value or average cost; excluded."); continue
        cost=q*avg if pd.notna(avg) and avg>0 else invested
        if pd.isna(price): issues.append(f"Row {i+2} ({sym}): current price unavailable; valued using supplied value or cost.")
        rows.append({"Symbol":sym,"Quantity":float(q),"Market value":float(mv),"Cost value":float(cost) if pd.notna(cost) else np.nan})
    if not rows: raise ValueError("No valid holdings found. Check the required columns and values.")
    z=pd.DataFrame(rows); out=[]
    for sym,g in z.groupby("Symbol"):
        q=g.Quantity.sum(); mv=g["Market value"].sum(); cv=g["Cost value"].sum(min_count=1)
        out.append({"Symbol":sym,"Quantity":q,"Average cost":cv/q if pd.notna(cv) else np.nan,"Current price":mv/q,"Market value":mv,"Cost value":cv})
    return pd.DataFrame(out),issues,len(raw)

def analyse(h):
    x=h.copy(); x["P&L"]=x["Market value"]-x["Cost value"]; x["Return %"]=x["P&L"]/x["Cost value"]*100
    total=x["Market value"].sum(); x["Weight %"]=x["Market value"]/total*100
    return x.sort_values("Market value",ascending=False),total

if "atlas_h" not in st.session_state:
    st.session_state.atlas_h,st.session_state.atlas_issues,st.session_state.atlas_rows=import_holdings(sample())
    st.session_state.atlas_source="Illustrative sample portfolio"

st.markdown('<div class="brandbar"><div class="brand"><b>◈</b>ATLAS <small>FINANCE</small></div><div class="status"><i></i> RESEARCH WORKSTATION / INDIA</div></div>',unsafe_allow_html=True)
page=st.radio("NAVIGATION",["Overview","Portfolio","Intelligence"],horizontal=True,label_visibility="collapsed",key="atlas_page")
h=st.session_state.atlas_h.copy(); view,total=analyse(h)
cost=view["Cost value"].sum(min_count=1); pnl=view["P&L"].sum(min_count=1)
ret=(total/cost-1)*100 if pd.notna(cost) and cost>0 else np.nan
top=float(view["Weight %"].max()); topname=str(view.iloc[0]["Symbol"])

if page=="Overview":
    hero("INDIAN EQUITY INTELLIGENCE · ATLAS FINANCE","The market, <em>without the noise.</em>","A research workstation for Indian equities. Follow market conditions, understand portfolio exposures and turn your holdings into a structured investment review.")
    st.markdown('<div class="eyebrow">LIVE MARKET TAPE · TRADINGVIEW</div>',unsafe_allow_html=True); tv("ticker",55)
    a,b=st.columns([1.25,1])
    with a:
        st.markdown('<div class="panel"><div class="eyebrow">MARKET TERMINAL</div><h3>NIFTY 50 · LIVE CHART</h3>',unsafe_allow_html=True); tv("chart",430); st.markdown('</div>',unsafe_allow_html=True)
    with b:
        st.markdown('<div class="panel"><div class="eyebrow">YOUR PORTFOLIO SNAPSHOT</div><h3>Capital at a glance</h3></div>',unsafe_allow_html=True)
        x,y=st.columns(2)
        with x: metric("PORTFOLIO VALUE",cash(total),f"{len(view)} unique positions")
        with y: metric("UNREALISED P&L",cash(pnl) if pd.notna(pnl) else "N/A",f"{ret:+.2f}% on cost" if pd.notna(ret) else "Cost basis incomplete")
        x,y=st.columns(2)
        with x: metric("TOP POSITION",f"{top:.1f}%",topname)
        with y: metric("DATA SOURCE","LOCAL","Uploaded or sample holdings")
        st.markdown('<div class="panel"><div class="eyebrow">THREE WORKSPACES</div><h3>Market · Portfolio · Intelligence</h3><p style="color:#91a0bc;line-height:1.8">Track market context. Import your actual holdings. Review concentration, risk flags and portfolio construction actions.</p></div>',unsafe_allow_html=True)
    st.markdown('<div class="eyebrow">MARKET OVERVIEW · INDICES / LARGE CAPS / GLOBAL</div>',unsafe_allow_html=True); tv("overview",460)
    st.markdown('<div class="footer"><span>ATLAS FINANCE / DEVELOPMENT BUILD</span><span>TradingView data timing and availability depend on provider entitlements.</span></div>',unsafe_allow_html=True)

elif page=="Portfolio":
    hero("PORTFOLIO WORKSPACE / 02","Know exactly <em>what you own.</em>","Import a broker export or your own CSV/Excel holdings. ATLAS validates rows, consolidates duplicate symbols and calculates allocation and cost-basis performance.")
    st.markdown('<div class="panel"><div class="eyebrow">IMPORT HOLDINGS</div><h3>Upload CSV or Excel workbook</h3><p style="color:#91a0bc">Recognised fields: Symbol, Quantity, Average Cost, Current Price, Market Value. Files are processed in this Streamlit session and are not sent to a broker.</p>',unsafe_allow_html=True)
    uploaded=st.file_uploader("Choose portfolio file",type=["csv","xlsx","xls"],key="atlas_upload")
    a,b=st.columns(2)
    with a:
        if st.button("Load sample portfolio",type="primary",use_container_width=True):
            st.session_state.atlas_h,st.session_state.atlas_issues,st.session_state.atlas_rows=import_holdings(sample()); st.session_state.atlas_source="Illustrative sample portfolio"; st.rerun()
    with b:
        st.download_button("Download CSV template","Symbol,Quantity,AverageCost,CurrentPrice\nRELIANCE,12,1280,1420\nHDFCBANK,20,1680,1740\nINFY,25,1550,1610\n","atlas-portfolio-template.csv","text/csv",use_container_width=True)
    st.markdown('</div>',unsafe_allow_html=True)
    if uploaded is not None:
        try:
            raw=pd.read_csv(uploaded) if uploaded.name.lower().endswith(".csv") else pd.read_excel(uploaded)
            new,issues,nrows=import_holdings(raw); st.session_state.atlas_h=new; st.session_state.atlas_issues=issues; st.session_state.atlas_rows=nrows; st.session_state.atlas_source=uploaded.name
            st.success(f"Imported {len(new)} unique holdings from {uploaded.name}.")
        except Exception as e: st.error(f"Import failed: {e}")
    view,total=analyse(st.session_state.atlas_h.copy()); cost=view["Cost value"].sum(min_count=1); pnl=view["P&L"].sum(min_count=1)
    ret=(total/cost-1)*100 if pd.notna(cost) and cost>0 else np.nan
    a,b,c,d=st.columns(4)
    with a: metric("MARKET VALUE",cash(total),f"{len(view)} positions")
    with b: metric("INVESTED VALUE",cash(cost) if pd.notna(cost) else "N/A","Imported cost basis")
    with c: metric("UNREALISED P&L",cash(pnl) if pd.notna(pnl) else "N/A",f"{ret:+.2f}% on cost" if pd.notna(ret) else "Cost basis incomplete")
    with d: metric("LARGEST POSITION",f"{view['Weight %'].max():.1f}%",str(view.iloc[0].Symbol))
    left,right=st.columns([.8,1.2])
    with left:
        st.markdown('<div class="panel"><div class="eyebrow">CAPITAL ALLOCATION</div><h3>Portfolio weights</h3>',unsafe_allow_html=True)
        fig=px.pie(view,names="Symbol",values="Market value",hole=.65,color_discrete_sequence=px.colors.qualitative.Bold); fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",margin=dict(l=0,r=0,t=10,b=0),height=350)
        st.plotly_chart(fig,use_container_width=True); st.markdown('</div>',unsafe_allow_html=True)
    with right:
        st.markdown('<div class="panel"><div class="eyebrow">POSITION LEDGER</div><h3>Holdings breakdown</h3>',unsafe_allow_html=True)
        st.dataframe(view.style.format({"Quantity":"{:,.2f}","Average cost":"₹{:,.2f}","Current price":"₹{:,.2f}","Market value":"₹{:,.2f}","Cost value":"₹{:,.2f}","P&L":"₹{:,.2f}","Return %":"{:+.2f}%","Weight %":"{:.2f}%"}),use_container_width=True,hide_index=True)
        st.markdown('</div>',unsafe_allow_html=True)
    if st.session_state.atlas_issues:
        with st.expander("Import validation warnings",expanded=True):
            for issue in st.session_state.atlas_issues: st.warning(issue)
    st.caption(f"Source: {st.session_state.atlas_source}. No live repricing of individual holdings in this build.")
    st.download_button("Export analysed holdings CSV",view.to_csv(index=False).encode("utf-8"),"atlas-portfolio-analysis.csv","text/csv")

else:
    hero("PORTFOLIO INTELLIGENCE / 03","What your portfolio <em>is telling you.</em>","A transparent review of concentration, diversification and data completeness. Findings are calculated from your imported holdings—not invented recommendations.")
    view,total=analyse(st.session_state.atlas_h.copy()); weights=view["Weight %"].to_numpy(); top=float(weights.max()); top3=float(np.sort(weights)[-3:].sum()); n=len(view); coverage=float(view["Cost value"].notna().mean()*100)
    score=100-(25 if top>35 else 15 if top>25 else 8 if top>18 else 0)-(20 if top3>70 else 12 if top3>55 else 0)-(20 if n<5 else 10 if n<8 else 0)-(10 if coverage<100 else 0); score=max(0,score)
    label="Basic checks look balanced" if score>=75 else "Some portfolio risks need review" if score>=50 else "Concentration or data gaps need attention"
    a,b=st.columns([3,1])
    with a: st.markdown(f'<div class="panel"><div class="eyebrow">PORTFOLIO HEALTH CHECK</div><h3>{label}</h3><p style="color:#91a0bc">Based on {n} holdings and {cash(total)}. This is a simple heuristic, not a probability of profit or a formal risk rating.</p><p style="color:#91a0bc">Largest position: {topname} ({top:.1f}%) · Top three: {top3:.1f}%</p></div>',unsafe_allow_html=True)
    with b: metric("CONSTRUCTION CHECK",f"{score}/100","Heuristic only")
    strengths=[]; risks=[]; actions=[]
    if n>=8: strengths.append(f"{n} unique holdings provide more breadth than a very concentrated portfolio.")
    if top<=20: strengths.append(f"Largest position {topname} is {top:.1f}% of total value.")
    if coverage==100: strengths.append("Cost basis is present for all holdings.")
    if not strengths: strengths.append("Holdings imported and consolidated by symbol; a measurable review baseline is available.")
    if top>25: risks.append(f"{topname} is {top:.1f}% of portfolio value; a single-company event could materially affect the portfolio."); actions.append(("HIGH","Review single-stock concentration","Set a position-size limit aligned with your risk budget; use staged rules rather than reacting to short-term moves."))
    if top3>60: risks.append(f"Your three largest holdings represent {top3:.1f}% of total value."); actions.append(("HIGH","Review top-three exposure","Check whether the largest holdings share sector, factor, interest-rate or commodity risks."))
    if n<5: risks.append(f"Only {n} holdings are present; company-level diversification may be limited."); actions.append(("MEDIUM","Evaluate diversification","Review sector, market-cap and business-driver exposures. Do not add holdings just to increase the count."))
    if coverage<100: risks.append(f"Cost basis is missing for {100-coverage:.1f}% of holdings; portfolio return is incomplete."); actions.append(("HIGH","Complete cost-basis data","Add average purchase prices or invested values for every position."))
    if not risks: risks.append("No major concentration threshold was breached by this simple screen. This does not establish that the portfolio is low-risk.")
    actions += [("MEDIUM","Check sector and factor overlap","Different tickers can still share the same macroeconomic, commodity or demand exposure."),("MEDIUM","Review fundamentals and valuation","Examine earnings growth, cash-flow conversion, leverage, promoter ownership, valuation and the original investment thesis."),("LOW","Define monitoring rules","Set thesis-break conditions, maximum position weights and review triggers.")]
    l,r=st.columns(2)
    with l:
        st.markdown('<div class="panel"><div class="eyebrow">POSITIVE OBSERVATIONS</div><h3>What looks constructive</h3>',unsafe_allow_html=True)
        for x in strengths: st.success(x)
        st.markdown('</div>',unsafe_allow_html=True)
    with r:
        st.markdown('<div class="panel"><div class="eyebrow">RISK FLAGS</div><h3>What needs attention</h3>',unsafe_allow_html=True)
        for x in risks: st.warning(x)
        st.markdown('</div>',unsafe_allow_html=True)
    st.markdown('<div class="panel"><div class="eyebrow">PRIORITISED REVIEW</div><h3>Portfolio improvement checklist</h3>',unsafe_allow_html=True)
    for i,(priority,title,desc) in enumerate(actions,1):
        st.markdown(f"**{i:02d} · {title}**  \n{priority} · {desc}")
        if i<len(actions): st.divider()
    st.markdown('</div>',unsafe_allow_html=True)
    st.markdown('<div class="eyebrow">CURRENT MARKET CONTEXT · LIVE WIDGET</div>',unsafe_allow_html=True); tv("overview",460)
    st.info("Market context is supplied by TradingView. ATLAS does not yet match news, earnings events or sector trends to each holding. This is not personalised investment advice.")
    st.markdown('<div class="footer"><span>ATLAS FINANCE / INTELLIGENCE</span><span>Evidence before conviction · Not investment advice</span></div>',unsafe_allow_html=True)
