        universe_status=str(quotes["Universe"].iloc[0]) if "Universe" in quotes.columns and not quotes.empty else "Universe status unavailable"
        universe_name="NIFTY 500" if universe_status.startswith("NIFTY 500") else "NIFTY 50"
        usable=quotes[~quotes["Instrument"].isin(["NIFTY 50","BANK NIFTY","SENSEX"])].copy()
        coverage=quote_coverage_summary(
            usable,
            usable["Instrument"].astype(str).tolist(),
            as_of=pd.Timestamp.now(tz="UTC"),
            max_age_days=5,
        )
        usable["Status"]=usable["Instrument"].map(
            lambda symbol: (
                "Quote unavailable"
                if str(symbol).strip().upper() in set(coverage["missing_symbols"])
                else "Quote available · fresh"
                if str(symbol).strip().upper() in set(coverage["fresh_symbols"])
                else "Quote available · stale"
                if str(symbol).strip().upper() in set(coverage["stale_symbols"])
                else "Quote available · invalid timestamp"
            )
        )
        usable=usable.sort_values("Change %",ascending=False,na_position="last")
        q1,q2,q3,q4=st.columns(4)
        universe_count=coverage["expected"]
        available_count=coverage["available"]
        with q1: metric("UNIVERSE",universe_name,f"{universe_count} reconciled constituents" if universe_name=="NIFTY 500" else "Fallback watchlist")
        with q2: metric("QUOTES AVAILABLE",str(available_count),f"{coverage['coverage_pct']:.1f}% coverage")
        with q3: metric("UNAVAILABLE",str(coverage["missing"]),"No usable quote")
        with q4:
            latest=coverage["latest_observation"]
            metric("LATEST OBSERVATION",pd.Timestamp(latest).strftime("%d %b · %H:%M") if latest else "Unavailable","Provider timestamp")
        st.caption(