"""Run a live Yahoo Finance coverage audit against the persisted NIFTY 500 snapshot."""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
import pandas as pd
import yfinance as yf

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from atlas.provider_audit import classify_observation, extract_symbol_frame, alternate_yahoo_tickers, resolved_observation_status, resolved_session_status
from atlas.universe_registry import load_universe_snapshot, pricing_universe

def audit_exit_code(summary, *, minimum_coverage_pct=90.0, minimum_session_freshness_pct=85.0):
    """Fail closed when full-universe quote coverage or session freshness is inadequate."""
    for name, value in (
        ("minimum_coverage_pct", minimum_coverage_pct),
        ("minimum_session_freshness_pct", minimum_session_freshness_pct),
    ):
        if not 0 <= float(value) <= 100:
            raise ValueError(f"{name} must be between 0 and 100.")
    if summary.get("snapshot_freshness") not in {"current", "fresh"}:
        return 2
    if float(summary.get("resolved_coverage_pct") or 0) < float(minimum_coverage_pct):
        return 2
    if float(summary.get("resolved_session_freshness_pct") or 0) < float(minimum_session_freshness_pct):
        return 2
    return 0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-size",type=int,default=25)
    parser.add_argument("--period",default="5d")
    parser.add_argument("--max-age-days",type=int,default=5)
    parser.add_argument("--minimum-coverage-pct",type=float,default=90.0)
    parser.add_argument("--minimum-session-freshness-pct",type=float,default=85.0)
    parser.add_argument("--output-dir",default="reports/market_data_audit")
    args=parser.parse_args()
    if args.batch_size<1 or args.max_age_days<0:
        raise SystemExit("batch-size must be positive and max-age-days cannot be negative.")
    if not 0 <= args.minimum_coverage_pct <= 100 or not 0 <= args.minimum_session_freshness_pct <= 100:
        raise SystemExit("Coverage thresholds must be between 0 and 100.")
    snapshot=load_universe_snapshot()
    members=pricing_universe(snapshot)
    symbols=members["symbol"].astype(str).str.strip().str.upper().tolist()
    evaluated=datetime.now(timezone.utc)
    started=time.monotonic()
    records=[]
    for offset in range(0,len(symbols),args.batch_size):
        batch=symbols[offset:offset+args.batch_size]
        tickers=[s+".NS" for s in batch]
        batch_started=time.monotonic()
        try:
            raw=yf.download(tickers,period=args.period,interval="1d",group_by="ticker",
                auto_adjust=False,actions=False,progress=False,threads=True,timeout=30)
            error=None
        except Exception as exc:
            raw=pd.DataFrame()
            error=f"{type(exc).__name__}: {exc}"
        elapsed=round(time.monotonic()-batch_started,3)
        for symbol,ticker in zip(batch,tickers):
            if error:
                result={"status":"batch_error","price":None,"as_of":None,"age_days":None,"rows":0}
            else:
                result=classify_observation(
                    extract_symbol_frame(raw,ticker,len(tickers)),
                    evaluated_at=evaluated,max_age_days=args.max_age_days)
            fallback_status="not_run"
            fallback_session_status="unknown"
            fallback_session_lag=None
            fallback_last_completed_session=None
            fallback_price=None
            fallback_as_of=None
            fallback_age_days=None
            fallback_error=None
            fallback_ticker=None
            if result["status"] not in ("available_fresh","available_stale"):
                # Retry the primary NSE ticker, then only explicitly verified aliases.
                candidates=(ticker, *alternate_yahoo_tickers(symbol))
                for candidate in candidates:
                    try:
                        direct=yf.Ticker(candidate).history(
                            period=args.period,interval="1d",auto_adjust=False,actions=False)
                        fallback=classify_observation(
                            direct,evaluated_at=evaluated,max_age_days=args.max_age_days)
                        fallback_status=fallback["status"]
                        fallback_session_status=fallback["session_status"]
                        fallback_session_lag=fallback["session_lag"]
                        fallback_last_completed_session=fallback["last_completed_session"]
                        fallback_price=fallback["price"]
                        fallback_as_of=fallback["as_of"]
                        fallback_age_days=fallback["age_days"]
                        fallback_ticker=candidate
                        if fallback_status in ("available_fresh","available_stale"):
                            break
                    except Exception as exc:
                        fallback_status="request_error"
                        fallback_error=f"{type(exc).__name__}: {exc}"
                        fallback_ticker=candidate
            resolved_status=resolved_observation_status(result["status"],fallback_status)
            resolved_session=resolved_session_status(result["session_status"],fallback_session_status)
            records.append({
                "symbol":symbol,"yahoo_ticker":ticker,**result,
                "direct_fallback_status":fallback_status,
                "resolved_status":resolved_status,
                "resolved_session_status":resolved_session,
                "direct_fallback_session_status":fallback_session_status,
                "direct_fallback_session_lag":fallback_session_lag,
                "direct_fallback_last_completed_session":fallback_last_completed_session,
                "direct_fallback_ticker":fallback_ticker,
                "direct_fallback_price":fallback_price,
                "direct_fallback_as_of":fallback_as_of,
                "direct_fallback_age_days":fallback_age_days,
                "direct_fallback_error":fallback_error,
                "batch_elapsed_seconds":elapsed,"provider":"yfinance",
                "exchange_authorised":False
            })
        print(f"Processed {min(offset+len(batch),len(symbols))}/{len(symbols)} symbols",flush=True)
    out=Path(args.output_dir)
    out.mkdir(parents=True,exist_ok=True)
    stamp=evaluated.strftime("%Y%m%dT%H%M%SZ")
    csv_path=out/f"yahoo_nifty500_audit_{stamp}.csv"
    json_path=out/f"yahoo_nifty500_audit_{stamp}.json"
    frame=pd.DataFrame(records)
    frame.to_csv(csv_path,index=False)
    counts=Counter(frame["status"].tolist())
    available=counts["available_fresh"]+counts["available_stale"]
    resolved_counts=Counter(frame["resolved_status"].tolist())
    resolved_available=resolved_counts["available_fresh"]+resolved_counts["available_stale"]
    session_counts=Counter(frame["session_status"].tolist())
    calendar_status_counts=Counter(frame["calendar_status"].tolist())
    resolved_session_counts=Counter(frame["resolved_session_status"].tolist())
    resolved_session_available=resolved_session_counts["fresh"]+resolved_session_counts["stale"]
    fallback_attempted=int(frame["direct_fallback_status"].ne("not_run").sum())
    fallback_recovered=int(frame["direct_fallback_status"].isin(["available_fresh","available_stale"]).sum())
    summary={
        "provider":"yfinance","exchange_authorised":False,"evaluated_at":evaluated.isoformat(),
        "snapshot_date":snapshot.manifest["snapshot_date"],"snapshot_age_days":snapshot.age_days,
        "snapshot_freshness":snapshot.freshness,"expected_symbols":len(symbols),
        "status_counts":dict(sorted(counts.items())),"available":available,
        "fresh":counts["available_fresh"],"stale":counts["available_stale"],
        "missing":counts["missing"],"invalid_price":counts["invalid_price"],
        "invalid_timestamp":counts["invalid_timestamp"],"batch_errors":counts["batch_error"],
        "coverage_pct":round(available/len(symbols)*100,2) if symbols else 0.0,
        "freshness_pct":round(counts["available_fresh"]/len(symbols)*100,2) if symbols else 0.0,
        "resolved_status_counts":dict(sorted(resolved_counts.items())),
        "resolved_available":resolved_available,
        "resolved_fresh":resolved_counts["available_fresh"],
        "resolved_stale":resolved_counts["available_stale"],
        "resolved_coverage_pct":round(resolved_available/len(symbols)*100,2) if symbols else 0.0,
        "resolved_freshness_pct":round(resolved_counts["available_fresh"]/len(symbols)*100,2) if symbols else 0.0,
        "session_status_counts":dict(sorted(session_counts.items())),
        "session_calendar_status_counts":dict(sorted(calendar_status_counts.items())),
        "session_calendar_year":evaluated.year,
        "session_calendar_source":"NSE published 2026 equity holiday schedule; regular session close 15:30 IST",
        "resolved_session_status_counts":dict(sorted(resolved_session_counts.items())),
        "resolved_session_available":resolved_session_available,
        "resolved_session_fresh":resolved_session_counts["fresh"],
        "resolved_session_stale":resolved_session_counts["stale"],
        "resolved_session_unknown":resolved_session_counts["unknown"],
        "resolved_session_coverage_pct":round(resolved_session_available/len(symbols)*100,2) if symbols else 0.0,
        "resolved_session_freshness_pct":round(resolved_session_counts["fresh"]/len(symbols)*100,2) if symbols else 0.0,
        "last_completed_nse_session":frame["last_completed_session"].dropna().max() if "last_completed_session" in frame else None,
        "direct_fallback_attempted":fallback_attempted,
        "direct_fallback_recovered":fallback_recovered,
        "direct_fallback_unrecovered":fallback_attempted-fallback_recovered,
        "batch_size":args.batch_size,"period":args.period,"max_age_days":args.max_age_days,
        "elapsed_seconds":round(time.monotonic()-started,3),
        "csv_file":str(csv_path),
        "minimum_coverage_pct":args.minimum_coverage_pct,
        "minimum_session_freshness_pct":args.minimum_session_freshness_pct,
        "disclaimer":"Third-party Yahoo Finance observations; not guaranteed real-time, complete, exchange-authorised, or licensed for redistribution."
    }
    gate_code=audit_exit_code(
        summary,
        minimum_coverage_pct=args.minimum_coverage_pct,
        minimum_session_freshness_pct=args.minimum_session_freshness_pct,
    )
    summary["gate_status"]="passed" if gate_code==0 else "failed"
    json_path.write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))
    return gate_code

if __name__=="__main__":
    raise SystemExit(main())
