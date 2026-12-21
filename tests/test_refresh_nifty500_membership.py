import json

import pandas as pd
import pytest

from scripts.refresh_nifty500_membership import refresh_nifty500_membership
from atlas.universe_registry import load_universe_snapshot, pricing_universe


class FakeResponse:
    headers = {"Content-Type": "text/csv"}
    def __init__(self, content):
        self.content = content
    def raise_for_status(self):
        return None


class FakeSession:
    def __init__(self, content):
        self.content = content
    def get(self, url, **kwargs):
        assert url.startswith("https://")
        assert kwargs["timeout"] > 0
        return FakeResponse(self.content)


def csv_payload(count=500):
    rows = [
        {
            "Company Name": f"Company {i} Limited",
            "Industry": "Industrials",
            "Symbol": f"CO{i:03d}",
            "Series": "EQ",
            "ISIN Code": f"INE{i:07d}A01011",
        }
        for i in range(count)
    ]
    return pd.DataFrame(rows).to_csv(index=False).encode()


def test_refresh_persists_a_registry_compatible_500_member_snapshot(tmp_path):
    paths = refresh_nifty500_membership(
        output_dir=tmp_path,
        snapshot_date="2026-12-22",
        session=FakeSession(csv_payload()),
    )
    assert all(path.exists() for path in paths.values())
    snapshot = load_universe_snapshot(tmp_path, as_of="2026-12-22T12:00:00Z")
    members = pricing_universe(snapshot)
    manifest = json.loads(paths["manifest"].read_text())
    assert len(snapshot.members) == 500
    assert len(members) == 500
    assert members["instrument_id"].str.startswith("NSE:").all()
    assert members["match_method"].eq("published_index_isin").all()
    assert manifest["constituent_count"] == 500
    assert manifest["matched_count"] == 500
    assert manifest["unresolved_count"] == 0


def test_refresh_fails_closed_on_incomplete_membership(tmp_path):
    with pytest.raises(ValueError, match="Expected 500"):
        refresh_nifty500_membership(
            output_dir=tmp_path,
            snapshot_date="2026-12-22",
            session=FakeSession(csv_payload(499)),
        )
    assert list(tmp_path.iterdir()) == []


def test_refresh_fails_closed_on_missing_isin(tmp_path):
    frame = pd.read_csv(__import__("io").BytesIO(csv_payload()))
    frame.loc[0, "ISIN Code"] = None
    with pytest.raises(ValueError, match="without ISIN"):
        refresh_nifty500_membership(
            output_dir=tmp_path,
            snapshot_date="2026-12-22",
            session=FakeSession(frame.to_csv(index=False).encode()),
        )
    assert list(tmp_path.iterdir()) == []


def test_refresh_rejects_html_and_non_https_sources(tmp_path):
    with pytest.raises(ValueError, match="HTTPS"):
        refresh_nifty500_membership(
            output_dir=tmp_path,
            source_url="http://example.com/members.csv",
            session=FakeSession(csv_payload()),
        )
    class HtmlSession:
        def get(self, *args, **kwargs):
            return FakeResponse(b"<html>blocked</html>")
    with pytest.raises(ValueError, match="HTML"):
        refresh_nifty500_membership(
            output_dir=tmp_path,
            session=HtmlSession(),
        )
