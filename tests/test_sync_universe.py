import json
from pathlib import Path

import pandas as pd

from atlas.sync_universe import sync_snapshot


class FakeResponse:
    headers = {"Content-Type": "text/csv"}
    content = (
        b"Company Name,Industry,Symbol,Series,ISIN Code\n"
        b"Alpha Limited,Technology,ALPHA,EQ,INE000A01011\n"
        b"Beta Limited,Banks,BETA,EQ,INE000B01012\n"
    )
    def raise_for_status(self):
        return None


class FakeSession:
    def get(self, url, **kwargs):
        return FakeResponse()


def test_sync_writes_snapshot_and_provenance_manifest(tmp_path):
    csv_path, manifest_path = sync_snapshot(
        source_url="https://example.com/nifty500.csv",
        snapshot_date="2026-12-01",
        output_dir=tmp_path,
        source_name="Test source",
        session=FakeSession(),
    )
    assert csv_path.exists()
    assert manifest_path.exists()
    snapshot = pd.read_csv(csv_path)
    manifest = json.loads(manifest_path.read_text())
    assert snapshot.symbol.tolist() == ["ALPHA", "BETA"]
    assert manifest["constituent_count"] == 2
    assert manifest["count_validation"] == "observed_count_only"
    assert manifest["snapshot_id"] == snapshot.snapshot_id.iloc[0]
    assert manifest["source_url"] == "https://example.com/nifty500.csv"


def test_sync_can_enforce_expected_count(tmp_path):
    import pytest
    from atlas.sources import ConstituentSourceError
    with pytest.raises(ConstituentSourceError, match="Expected 500"):
        sync_snapshot(
            source_url="https://example.com/nifty500.csv",
            snapshot_date="2026-12-01",
            output_dir=tmp_path,
            expected_count=500,
            session=FakeSession(),
        )
    assert list(Path(tmp_path).iterdir()) == []
