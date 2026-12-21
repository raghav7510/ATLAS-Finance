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
from atlas.provider_audit import classify_observation, extract_symbol_frame
from atlas.universe_registry import load_universe_snapshot, pricing_universe

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-size",type=int,default=25)
    parser.add_argument("--period",default="5d")
    parser.add_argument("--max-age-days",type=int,default=5)
    parser.add_argument("--output-dir",default="reports/market_data_audit")
    args=parser.parse_args()
    if args.batch_size<1 or args.max_age_days<0:
        raise SystemExit("batch-size must be positive and max-age-days cannot be negative.")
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
            records.append({"symbol":symbol,"yahoo_ticker":ticker,**result,
                "batch_elapsed_seconds":elapsed,"provider":"yfinance","exchange_authorised":False})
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
        "batch_size":args.batch_size,"period":args.period,"max_age_days":args.max_age_days,
        "elapsed_seconds":round(time.monotonic()-started,3),
        "csv_file":str(csv_path),"disclaimer":"Third-party Yahoo Finance observations; not guaranteed real-time, complete, exchange-authorised, or licensed for redistribution."
    }
    json_path.write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
