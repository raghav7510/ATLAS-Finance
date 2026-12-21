"""Refresh the NIFTY 500 membership from the published Nifty Indices CSV.

The source-provided ISIN is the canonical identity. This workflow does not infer
series or silently join against an incomplete equity-only master (which omits
some listed REITs). Missing/malformed ISINs fail the refresh.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from atlas.universe import normalise_constituent_snapshot

SOURCE_URL = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
SOURCE_NAME = "Nifty Indices published NIFTY 500 constituent file"


def _atomic_write(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def refresh_nifty500_membership(
    *, output_dir: str | Path = "data/universe",
    snapshot_date: str | None = None,
    source_url: str = SOURCE_URL,
    session=None,
) -> dict[str, Path]:
    if not source_url.startswith("https://"):
        raise ValueError("NIFTY 500 source must use HTTPS.")
    client = session or requests.Session()
    if hasattr(client, "mount"):
        retry = Retry(
            total=3, connect=2, read=2, status=3, backoff_factor=1,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET"}), respect_retry_after_header=True,
        )
        client.mount("https://", HTTPAdapter(max_retries=retry))
    response = client.get(
        source_url,
        timeout=30,
        headers={
            "User-Agent": "Mozilla/5.0 ATLAS-Finance membership refresh",
            "Accept": "text/csv,application/csv,*/*;q=0.8",
            "Referer": "https://www.niftyindices.com/",
        },
    )
    response.raise_for_status()
    payload = response.content
    if not payload or len(payload) > 2_000_000:
        raise ValueError("NIFTY 500 source returned an empty or oversized payload.")
    if "text/html" in response.headers.get("Content-Type", "").lower() or b"<html" in payload[:512].lower():
        raise ValueError("NIFTY 500 source returned HTML instead of CSV.")
    import io
    raw = pd.read_csv(io.BytesIO(payload), dtype="string")
    retrieved_at = datetime.now(timezone.utc).isoformat()
    date_value = snapshot_date or datetime.now(timezone.utc).date().isoformat()
    members = normalise_constituent_snapshot(
        raw, snapshot_date=date_value, source_url=source_url,
        retrieved_at=retrieved_at, source_name=SOURCE_NAME, expected_count=500,
    )
    # The published CSV does not state an effective date. Preserve that fact;
    # snapshot_date below is an observation date used for freshness only.
    members["effective_from"] = pd.NaT
    members["observed_at"] = retrieved_at
    if members["isin"].isna().any():
        raise ValueError("Published membership contains rows without ISIN; refusing partial identity mapping.")
    if not members["isin"].str.fullmatch(r"IN[A-Z0-9]{10}", na=False).all():
        raise ValueError("Published membership contains malformed ISINs.")
    if members["isin"].duplicated().any() or members["symbol"].duplicated().any():
        raise ValueError("Published membership contains duplicate symbols or ISINs.")

    members["instrument_id"] = "NSE:" + members["isin"].astype(str)
    members["match_method"] = "published_index_isin"
    members["match_status"] = "matched"

    root = Path(output_dir)
    stamp = pd.Timestamp(date_value).strftime("%Y%m%d")
    snapshot_path = root / f"nifty500_instruments_{stamp}.csv"
    manifest_path = root / f"nifty500_manifest_{stamp}.json"
    report_path = root / f"nifty500_reconciliation_{stamp}.csv"
    changes_path = root / f"nifty500_membership_changes_{stamp}.csv"
    previous_files = []
    for candidate in root.glob("nifty500_instruments_*.csv"):
        try:
            previous_date = pd.to_datetime(candidate.stem.removeprefix("nifty500_instruments_"), format="%Y%m%d").date()
        except (ValueError, TypeError):
            continue
        if previous_date > pd.Timestamp(date_value).date():
            raise ValueError("Refusing to replace the latest membership with an older snapshot date.")
        if previous_date < pd.Timestamp(date_value).date():
            previous_files.append((previous_date, candidate))
    if previous_files:
        previous_date, previous_path = max(previous_files, key=lambda item: item[0])
        previous = pd.read_csv(previous_path, dtype={"symbol": "string", "isin": "string"})
        previous_symbols = set(previous["symbol"].astype(str).str.upper())
        current_symbols = set(members["symbol"].astype(str).str.upper())
        observed_date = pd.Timestamp(date_value).date().isoformat()
        changes = pd.DataFrame(
            [
                {"symbol": symbol, "event": "ADDED", "observed_date": observed_date}
                for symbol in sorted(current_symbols - previous_symbols)
            ] + [
                {"symbol": symbol, "event": "REMOVED", "observed_date": observed_date}
                for symbol in sorted(previous_symbols - current_symbols)
            ],
            columns=["symbol", "event", "observed_date"],
        )
        previous_snapshot_date = previous_date.isoformat()
    else:
        changes = pd.DataFrame(columns=["symbol", "event", "observed_date"])
        previous_snapshot_date = None
    manifest = {
        "index_code": "NIFTY500",
        "snapshot_date": str(pd.Timestamp(date_value).date()),
        "retrieved_at": retrieved_at,
        "constituent_source": {"name": SOURCE_NAME, "url": source_url},
        "constituent_count": int(len(members)),
        "matched_count": int(len(members)),
        "unresolved_count": 0,
        "ambiguous_count": 0,
        "constituent_snapshot_id": str(members["snapshot_id"].iloc[0]),
        "identity_policy": "Use the ISIN published in the NIFTY 500 membership file; do not infer series.",
        "publication_state": "published",
        "source_http_last_modified": response.headers.get("Last-Modified"),
        "source_etag": response.headers.get("ETag"),
        "source_content_length": response.headers.get("Content-Length"),
        "snapshot_date_semantics": "observation date only; the source CSV does not publish a distinct effective date",
        "previous_snapshot_date": previous_snapshot_date,
        "membership_additions": int(changes["event"].eq("ADDED").sum()),
        "membership_removals": int(changes["event"].eq("REMOVED").sum()),
    }
    _atomic_write(snapshot_path, members.to_csv(index=False))
    _atomic_write(manifest_path, json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    _atomic_write(report_path, members[["symbol", "isin", "match_status", "match_method"]].to_csv(index=False))
    _atomic_write(changes_path, changes.to_csv(index=False))
    return {"snapshot": snapshot_path, "manifest": manifest_path, "report": report_path, "changes": changes_path}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="data/universe")
    parser.add_argument("--snapshot-date", default=None,
                        help="Date represented by the published file; defaults to retrieval date.")
    parser.add_argument("--source-url", default=os.getenv("ATLAS_NIFTY500_SOURCE_URL", SOURCE_URL))
    args = parser.parse_args()
    paths = refresh_nifty500_membership(
        output_dir=args.output_dir, snapshot_date=args.snapshot_date, source_url=args.source_url,
    )
    for label, path in paths.items():
        print(f"{label}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
