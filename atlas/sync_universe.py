"""Command-line snapshot ingestion with atomic CSV and manifest writes."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile

from atlas.sources import fetch_constituent_snapshot


def sync_snapshot(
    *,
    source_url: str,
    snapshot_date: str,
    output_dir: str | Path,
    source_name: str = "NSE Indices",
    expected_count: int | None = None,
    session=None,
) -> tuple[Path, Path]:
    frame = fetch_constituent_snapshot(
        source_url,
        snapshot_date=snapshot_date,
        source_name=source_name,
        expected_count=expected_count,
        session=session,
    )
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    stamp = str(snapshot_date).replace("-", "")
    snapshot_id = str(frame["snapshot_id"].iloc[0])
    csv_path = destination / f"nifty500_{stamp}_{snapshot_id[:12]}.csv"
    manifest_path = destination / f"nifty500_{stamp}_{snapshot_id[:12]}.json"

    manifest = {
        "index_code": "NIFTY500",
        "snapshot_date": str(snapshot_date),
        "source_name": source_name,
        "source_url": source_url,
        "retrieved_at": frame["retrieved_at"].iloc[0].isoformat(),
        "snapshot_id": snapshot_id,
        "constituent_count": int(len(frame)),
        "symbols": sorted(frame["symbol"].tolist()),
        "count_validation": (
            "matched_expected_count" if expected_count is not None else "observed_count_only"
        ),
    }

    _atomic_write(csv_path, frame.to_csv(index=False))
    _atomic_write(manifest_path, json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return csv_path, manifest_path


def _atomic_write(path: Path, content: str) -> None:
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and persist a NIFTY 500 constituent snapshot.")
    parser.add_argument("--source-url", default=os.getenv("ATLAS_NIFTY500_SOURCE_URL"))
    parser.add_argument("--snapshot-date", required=True, help="Membership effective date represented by the source.")
    parser.add_argument("--source-name", default="NSE Indices")
    parser.add_argument("--output-dir", default="data/universe")
    parser.add_argument("--expected-count", type=int, default=None,
                        help="Optional strict row-count assertion; omitted means record observed count.")
    args = parser.parse_args()
    if not args.source_url:
        parser.error("Provide --source-url or set ATLAS_NIFTY500_SOURCE_URL.")
    csv_path, manifest_path = sync_snapshot(
        source_url=args.source_url,
        snapshot_date=args.snapshot_date,
        output_dir=args.output_dir,
        source_name=args.source_name,
        expected_count=args.expected_count,
    )
    print(f"Snapshot CSV: {csv_path}")
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
