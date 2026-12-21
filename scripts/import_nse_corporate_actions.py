"""Create an auditable local import bundle from an NSE Corporate Actions CSV.

This command deliberately consumes a user-downloaded CSV. It does not scrape
NSE, bypass access controls, or claim that a download is complete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from atlas.nse_corporate_action_csv import (
    NSE_SOURCE_URL,
    normalise_nse_corporate_actions,
)


def build_import_bundle(
    csv_path: str | Path,
    universe_path: str | Path,
    output_dir: str | Path,
    *,
    source_url: str = NSE_SOURCE_URL,
    retrieved_at: str | None = None,
) -> dict:
    """Preserve the exact source bytes and write normalized, review and manifest files."""
    source_path = Path(csv_path)
    universe_file = Path(universe_path)
    parent = Path(output_dir)
    if not source_path.is_file():
        raise FileNotFoundError(f"Corporate-action CSV not found: {source_path}")
    if not universe_file.is_file():
        raise FileNotFoundError(f"Instrument snapshot not found: {universe_file}")

    source_bytes = source_path.read_bytes()
    source_sha256 = hashlib.sha256(source_bytes).hexdigest()
    timestamp = retrieved_at or pd.Timestamp.now(tz="Asia/Kolkata").isoformat()
    run_stamp = pd.Timestamp(timestamp).strftime("%Y%m%dT%H%M%S")
    run_dir = parent / f"nse_corporate_actions_{run_stamp}"
    run_dir.mkdir(parents=True, exist_ok=False)

    original_name = "source_original.csv"
    original_copy = run_dir / original_name
    original_copy.write_bytes(source_bytes)

    universe = pd.read_csv(universe_file, dtype="string")
    events, review = normalise_nse_corporate_actions(
        source_path,
        universe,
        source_url=source_url,
        retrieved_at=timestamp,
    )

    events_path = run_dir / "normalized_events.csv"
    review_path = run_dir / "manual_review.csv"
    events.to_csv(events_path, index=False)
    review.to_csv(review_path, index=False)

    manifest = {
        "source": "NSE Corporate Actions CSV (user-downloaded)",
        "source_url": source_url,
        "retrieved_at": timestamp,
        "source_file": original_name,
        "source_sha256": source_sha256,
        "source_bytes": len(source_bytes),
        "instrument_snapshot": str(universe_file),
        "instrument_snapshot_sha256": hashlib.sha256(universe_file.read_bytes()).hexdigest(),
        "normalizer": "atlas.nse_corporate_action_csv.normalise_nse_corporate_actions",
        "normalized_event_count": int(len(events)),
        "manual_review_count": int(len(review)),
        "outputs": {
            "normalized_events": events_path.name,
            "manual_review": review_path.name,
        },
        "limitations": [
            "This import represents only the supplied CSV export; completeness is not independently established.",
            "The instrument snapshot is the identity reference and may not be valid for every historical event date.",
            "Unsupported descriptions and unresolved identities remain in manual_review.csv.",
            "Provider reconciliation is a separate step and is not performed by this command.",
        ],
    }
    manifest_path = run_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {"run_dir": str(run_dir), **manifest}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, help="Path to the downloaded NSE corporate-actions CSV")
    parser.add_argument("--universe", required=True, help="Path to a dated instrument snapshot CSV")
    parser.add_argument("--output-dir", default="data/corporate_actions/imports")
    parser.add_argument("--source-url", default=NSE_SOURCE_URL)
    parser.add_argument("--retrieved-at", help="ISO-8601 timestamp with timezone; defaults to current IST")
    args = parser.parse_args()

    result = build_import_bundle(
        args.csv,
        args.universe,
        args.output_dir,
        source_url=args.source_url,
        retrieved_at=args.retrieved_at,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
