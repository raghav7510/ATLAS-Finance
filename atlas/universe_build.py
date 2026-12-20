"""Build a reconciled NIFTY 500 instrument universe from supplied source files.

The command preserves unresolved constituents in its report; it never invents
instrument identities or silently drops non-equity index members.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile

import pandas as pd

from atlas.instruments import normalise_security_master, reconcile_constituents
from atlas.universe import normalise_constituent_snapshot


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except Exception:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass
        raise


def build_reconciled_universe(
    *,
    constituents_path: str | Path,
    security_master_path: str | Path,
    output_dir: str | Path,
    snapshot_date: str,
    retrieved_at: str,
    constituent_source_url: str,
    master_source_url: str,
    constituent_source_name: str = "NSE Indices",
    master_source_name: str = "NSE security master",
) -> dict[str, Path]:
    members = normalise_constituent_snapshot(
        constituents_path,
        snapshot_date=snapshot_date,
        source_url=constituent_source_url,
        retrieved_at=retrieved_at,
        source_name=constituent_source_name,
    )
    master = normalise_security_master(
        security_master_path,
        source_name=master_source_name,
        source_url=master_source_url,
        retrieved_at=retrieved_at,
    )
    matches = reconcile_constituents(members, master)
    combined = members.merge(
        matches[["symbol", "instrument_id", "match_method", "match_status"]],
        on="symbol",
        how="left",
        validate="one_to_one",
    )
    if combined["match_status"].isna().any():
        raise RuntimeError("Internal reconciliation error: one or more constituents disappeared.")

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    stamp = pd.Timestamp(snapshot_date).strftime("%Y%m%d")
    universe_path = destination / f"nifty500_instruments_{stamp}.csv"
    master_path = destination / f"nse_security_master_{stamp}.csv"
    report_path = destination / f"nifty500_reconciliation_{stamp}.csv"
    manifest_path = destination / f"nifty500_manifest_{stamp}.json"

    # Persist the source-normalised master and a full membership join. The
    # unresolved rows remain present in the membership file and report.
    _atomic_write(universe_path, combined.to_csv(index=False))
    _atomic_write(master_path, master.to_csv(index=False))
    _atomic_write(report_path, combined.loc[
        combined["match_status"].ne("matched"),
        ["symbol", "company_name", "isin", "series", "match_method", "match_status"],
    ].to_csv(index=False))
    manifest = {
        "index_code": "NIFTY500",
        "snapshot_date": str(pd.Timestamp(snapshot_date).date()),
        "retrieved_at": str(pd.Timestamp(retrieved_at).isoformat()),
        "constituent_source": {"name": constituent_source_name, "url": constituent_source_url},
        "security_master_source": {"name": master_source_name, "url": master_source_url},
        "constituent_count": int(len(members)),
        "constituent_snapshot_id": str(members["snapshot_id"].iloc[0]),
        "security_master_count": int(len(master)),
        "matched_count": int(combined["match_status"].eq("matched").sum()),
        "unresolved_count": int(combined["match_status"].eq("unresolved").sum()),
        "ambiguous_count": int(combined["match_status"].eq("ambiguous").sum()),
        "series_counts": {str(k): int(v) for k, v in members["series"].value_counts(dropna=False).items()},
        "unresolved_symbols": combined.loc[combined["match_status"].eq("unresolved"), "symbol"].tolist(),
        "instrument_identity_policy": "ISIN first; symbol+series only when constituent ISIN is absent",
    }
    _atomic_write(manifest_path, json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return {
        "universe": universe_path,
        "security_master": master_path,
        "reconciliation_report": report_path,
        "manifest": manifest_path,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a reconciled NIFTY 500 universe.")
    parser.add_argument("--constituents", required=True, help="NSE Indices constituent CSV")
    parser.add_argument("--security-master", required=True, help="NSE security-master CSV")
    parser.add_argument("--snapshot-date", required=True, help="Effective date represented by the constituent file")
    parser.add_argument("--retrieved-at", required=True, help="Timezone-aware ISO timestamp")
    parser.add_argument("--constituent-source-url", required=True)
    parser.add_argument("--master-source-url", required=True)
    parser.add_argument("--output-dir", default="data/universe")
    args = parser.parse_args()
    paths = build_reconciled_universe(
        constituents_path=args.constituents,
        security_master_path=args.security_master,
        output_dir=args.output_dir,
        snapshot_date=args.snapshot_date,
        retrieved_at=args.retrieved_at,
        constituent_source_url=args.constituent_source_url,
        master_source_url=args.master_source_url,
    )
    for name, path in paths.items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
