import json

import pandas as pd
import pytest

from scripts.refresh_nifty500_membership import refresh_nifty500_membership
from atlas.universe import normalise_constituent_snapshot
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
            "ISIN Code": f"INE{i:03d}A01011",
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

def test_refresh_records_membership_additions_and_removals(tmp_path):
    previous_raw = pd.read_csv(__import__("io").BytesIO(csv_payload()), dtype="string")
    previous = normalise_constituent_snapshot(
        previous_raw, snapshot_date="2026-12-21",
        source_url="https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv",
        retrieved_at="2026-12-21T10:00:00+00:00",
    )
    previous["instrument_id"] = "NSE:" + previous["isin"].astype(str)
    previous["match_method"] = "published_index_isin"
    previous["match_status"] = "matched"
    previous.to_csv(tmp_path / "nifty500_instruments_20261221.csv", index=False)

    current_raw = previous_raw.copy()
    current_raw.loc[499, "Company Name"] = "New Member Limited"
    current_raw.loc[499, "Symbol"] = "NEW499"
    current_raw.loc[499, "ISIN Code"] = "INE999A01011"
    result = refresh_nifty500_membership(
        output_dir=tmp_path,
        snapshot_date="2026-12-22",
        session=FakeSession(current_raw.to_csv(index=False).encode()),
    )
    changes = pd.read_csv(result["changes"])
    assert len(changes) == 2
    assert set(zip(changes["symbol"], changes["event"])) == {
        ("CO499", "REMOVED"), ("NEW499", "ADDED")
    }
    manifest = json.loads(result["manifest"].read_text())
    assert manifest["previous_snapshot_date"] == "2026-12-21"
    assert manifest["membership_additions"] == 1
    assert manifest["membership_removals"] == 1
