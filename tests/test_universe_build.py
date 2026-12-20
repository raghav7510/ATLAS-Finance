from pathlib import Path
import json

import pandas as pd

from atlas.universe_build import build_reconciled_universe


def test_build_keeps_unresolved_members_and_writes_manifest(tmp_path: Path):
    constituents = pd.DataFrame({
        "Company Name": ["Alpha Ltd", "Bagmane REIT", "Beta Ltd"],
        "Industry": ["IT", "Realty", "Finance"],
        "Symbol": ["ALPHA", "BAGMANE", "BETA"],
        "Series": ["EQ", "RR", "BE"],
        "ISIN Code": ["INE000A01011", "INE000D25014", "INE000B01012"],
    })
    master = pd.DataFrame({
        "SYMBOL": ["ALPHA", "BETA"],
        "NAME OF COMPANY": ["Alpha Ltd", "Beta Ltd"],
        " SERIES": ["EQ", "BE"],
        " ISIN NUMBER": ["INE000A01011", "INE000B01012"],
    })
    cpath, mpath = tmp_path / "constituents.csv", tmp_path / "master.csv"
    constituents.to_csv(cpath, index=False)
    master.to_csv(mpath, index=False)

    outputs = build_reconciled_universe(
        constituents_path=cpath,
        security_master_path=mpath,
        output_dir=tmp_path / "out",
        snapshot_date="2026-12-20",
        retrieved_at="2026-12-20T22:00:00+05:30",
        constituent_source_url="https://example.com/nifty500.csv",
        master_source_url="https://example.com/equity.csv",
    )
    result = pd.read_csv(outputs["universe"])
    report = pd.read_csv(outputs["reconciliation_report"])
    manifest = json.loads(outputs["manifest"].read_text())

    assert len(result) == 3
    assert result["match_status"].tolist() == ["matched", "unresolved", "matched"]
    assert report["symbol"].tolist() == ["BAGMANE"]
    assert manifest["constituent_count"] == 3
    assert manifest["matched_count"] == 2
    assert manifest["unresolved_count"] == 1
    assert manifest["unresolved_symbols"] == ["BAGMANE"]
