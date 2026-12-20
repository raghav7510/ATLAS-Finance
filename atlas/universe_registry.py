"""Runtime loading and validation for persisted NIFTY 500 universe snapshots.

The registry never invents constituents. It loads only builder-produced files
whose manifest and membership snapshot agree, and reports freshness separately
from instrument reconciliation and quote availability.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class UniverseSnapshot:
    members: pd.DataFrame
    manifest: dict
    snapshot_path: Path
    manifest_path: Path
    freshness: str
    age_days: int


def load_universe_snapshot(
    data_dir: str | Path = "data/universe",
    *,
    as_of: str | pd.Timestamp | None = None,
    max_age_days: int = 45,
) -> UniverseSnapshot:
    """Load the newest internally consistent NIFTY500 snapshot from data_dir."""
    root = Path(data_dir)
    manifests = sorted(root.glob("nifty500_manifest_*.json"), reverse=True)
    if not manifests:
        raise FileNotFoundError(f"No NIFTY 500 manifest found in {root}.")

    errors = []
    for manifest_path in manifests:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("index_code") != "NIFTY500":
                raise ValueError("Manifest index_code is not NIFTY500.")
            stamp = pd.Timestamp(manifest["snapshot_date"]).strftime("%Y%m%d")
            snapshot_path = root / f"nifty500_instruments_{stamp}.csv"
            if not snapshot_path.is_file():
                raise FileNotFoundError(f"Missing membership file: {snapshot_path.name}")
            members = pd.read_csv(snapshot_path, dtype="string")
            required = {
                "index_code", "symbol", "company_name", "series", "snapshot_id",
                "source_url", "retrieved_at", "instrument_id", "match_status",
            }
            missing = required.difference(members.columns)
            if missing:
                raise ValueError("Membership file missing columns: " + ", ".join(sorted(missing)))
            if members.empty or members["symbol"].isna().any():
                raise ValueError("Membership file is empty or contains blank symbols.")
            if members["symbol"].duplicated().any():
                raise ValueError("Membership file contains duplicate symbols.")
            if not members["index_code"].eq("NIFTY500").all():
                raise ValueError("Membership file contains a different index code.")
            if len(members) != int(manifest["constituent_count"]):
                raise ValueError("Manifest constituent_count does not match membership file.")
            if int(members["match_status"].eq("matched").sum()) != int(manifest["matched_count"]):
                raise ValueError("Manifest matched_count does not match membership file.")
            if int(members["match_status"].eq("unresolved").sum()) != int(manifest["unresolved_count"]):
                raise ValueError("Manifest unresolved_count does not match membership file.")
            if int(members["match_status"].eq("ambiguous").sum()) != int(manifest["ambiguous_count"]):
                raise ValueError("Manifest ambiguous_count does not match membership file.")
            if not members["snapshot_id"].eq(members["snapshot_id"].iloc[0]).all():
                raise ValueError("Membership rows contain inconsistent snapshot hashes.")
            if members["snapshot_id"].iloc[0] != manifest.get("constituent_snapshot_id", members["snapshot_id"].iloc[0]):
                raise ValueError("Manifest constituent snapshot hash does not match membership file.")
            snapshot_date = pd.Timestamp(manifest["snapshot_date"]).date()
            now = pd.Timestamp(as_of) if as_of is not None else pd.Timestamp.now(tz="UTC")
            if now.tzinfo is None:
                now = now.tz_localize("UTC")
            else:
                now = now.tz_convert("UTC")
            age_days = max(0, (now.date() - snapshot_date).days)
            freshness = "current" if age_days <= max_age_days else "stale"
            return UniverseSnapshot(
                members=members,
                manifest=manifest,
                snapshot_path=snapshot_path,
                manifest_path=manifest_path,
                freshness=freshness,
                age_days=age_days,
            )
        except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
            errors.append(f"{manifest_path.name}: {exc}")
    raise ValueError("No valid NIFTY 500 snapshot found. " + " | ".join(errors))


def pricing_universe(snapshot: UniverseSnapshot) -> pd.DataFrame:
    """Return only reconciled instruments; retain all members in snapshot.members."""
    members = snapshot.members
    return members.loc[
        members["match_status"].eq("matched")
        & members["instrument_id"].notna()
        & members["instrument_id"].str.len().gt(0)
    ].copy().reset_index(drop=True)


def coverage_summary(snapshot: UniverseSnapshot, priced_symbols: set[str] | None = None) -> dict:
    """Summarise membership, reconciliation and optional quote coverage separately."""
    members = snapshot.members
    matched = int(members["match_status"].eq("matched").sum())
    unresolved = int(members["match_status"].eq("unresolved").sum())
    ambiguous = int(members["match_status"].eq("ambiguous").sum())
    priced = None
    if priced_symbols is not None:
        priced = int(members["symbol"].isin({s.upper() for s in priced_symbols}).sum())
    return {
        "constituents": int(len(members)),
        "matched": matched,
        "unresolved": unresolved,
        "ambiguous": ambiguous,
        "reconciliation_pct": round(matched / len(members) * 100, 2) if len(members) else 0.0,
        "priced": priced,
        "snapshot_date": snapshot.manifest["snapshot_date"],
        "snapshot_age_days": snapshot.age_days,
        "snapshot_freshness": snapshot.freshness,
    }
