import json
from pathlib import Path

import pandas as pd
import pytest

from atlas.universe_registry import coverage_summary, load_universe_snapshot, pricing_universe


def write_snapshot(root: Path):
    root.mkdir(parents=True)
    members = pd.DataFrame({
        "index_code": ["NIFTY500", "NIFTY500", "NIFTY500"],
        "symbol": ["ALPHA", "BAGMANE", "BETA"],
        "company_name": ["Alpha Ltd", "Bagmane REIT", "Beta Ltd"],
        "series": ["EQ", "RR", "BE"],
        "snapshot_id": ["hash123"] * 3,
        "source_url": ["https://example.com/index.csv"] * 3,
        "retrieved_at": ["2026-12-20T16:30:00+00:00"] * 3,
        "instrument_id": ["NSE:INE000A01011", pd.NA, "NSE:INE000B01012"],
        "match_status": ["matched", "unresolved", "matched"],
    })
    members.to_csv(root / "nifty500_instruments_20261220.csv", index=False)
    manifest = {
        "index_code": "NIFTY500",
        "snapshot_date": "2026-12-20",
        "constituent_count": 3,
        "matched_count": 2,
        "unresolved_count": 1,
        "ambiguous_count": 0,
        "constituent_snapshot_id": "hash123",
    }
    (root / "nifty500_manifest_20261220.json").write_text(json.dumps(manifest))


def test_loads_valid_snapshot_and_separates_pricing_universe(tmp_path):
    root = tmp_path / "universe"
    write_snapshot(root)
    snapshot = load_universe_snapshot(root, as_of="2026-12-21T00:00:00Z")
    priced = pricing_universe(snapshot)
    summary = coverage_summary(snapshot, {"ALPHA"})

    assert len(snapshot.members) == 3
    assert priced["symbol"].tolist() == ["ALPHA", "BETA"]
    assert summary["constituents"] == 3
    assert summary["matched"] == 2
    assert summary["unresolved"] == 1
    assert summary["priced"] == 1
    assert summary["snapshot_freshness"] == "current"


def test_rejects_manifest_count_mismatch(tmp_path):
    root = tmp_path / "universe"
    write_snapshot(root)
    path = root / "nifty500_manifest_20261220.json"
    manifest = json.loads(path.read_text())
    manifest["constituent_count"] = 500
    path.write_text(json.dumps(manifest))

    with pytest.raises(ValueError, match="No valid NIFTY 500 snapshot"):
        load_universe_snapshot(root)


def test_marks_old_snapshot_stale(tmp_path):
    root = tmp_path / "universe"
    write_snapshot(root)
    snapshot = load_universe_snapshot(
        root, as_of="2027-03-01T00:00:00Z", max_age_days=45
    )
    assert snapshot.freshness == "stale"


def test_loads_published_20261221_nifty500_snapshot_with_full_isin_identity():
    """The dated published membership snapshot must reconcile all 500 members."""
    root = Path(__file__).resolve().parents[1] / "data" / "universe"
    snapshot = load_universe_snapshot(root, as_of="2026-12-21T23:59:00Z")
    priced = pricing_universe(snapshot)

    assert snapshot.manifest["snapshot_date"] == "2026-12-21"
    assert len(snapshot.members) == 500
    assert len(priced) == 500
    assert snapshot.members["symbol"].nunique() == 500
    assert snapshot.members["isin"].nunique() == 500
    assert snapshot.members["match_status"].eq("matched").all()
    assert snapshot.members["instrument_id"].eq("NSE:" + snapshot.members["isin"]).all()
    assert snapshot.manifest["unresolved_count"] == 0
    assert snapshot.manifest["ambiguous_count"] == 0
