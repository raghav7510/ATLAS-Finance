import pandas as pd
import pytest
import requests

from atlas.sources import ConstituentSourceError, fetch_constituent_snapshot


CSV = (
    b"Company Name,Industry,Symbol,Series,ISIN Code\n"
    b"Alpha Limited,Technology,ALPHA,EQ,INE000A01011\n"
    b"Beta Limited,Banks,BETA,EQ,INE000B01012\n"
)


class FakeResponse:
    def __init__(self, content=CSV, content_type="text/csv", error=None):
        self.content = content
        self.headers = {"Content-Type": content_type}
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response or FakeResponse()
        self.error = error
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return self.response


def test_fetches_and_validates_configured_csv_source():
    session = FakeSession()
    result = fetch_constituent_snapshot(
        "https://example.com/nifty500.csv",
        snapshot_date="2026-12-01",
        source_name="Test source",
        expected_count=2,
        session=session,
    )
    assert result.symbol.tolist() == ["ALPHA", "BETA"]
    assert result.source_name.eq("Test source").all()
    assert session.calls[0][1]["timeout"] == 20


def test_rejects_non_https_source():
    with pytest.raises(ValueError, match="HTTPS"):
        fetch_constituent_snapshot(
            "http://example.com/list.csv",
            snapshot_date="2026-12-01",
            source_name="Test",
            expected_count=2,
        )


def test_rejects_html_error_page():
    session = FakeSession(FakeResponse(content=b"<html>blocked</html>", content_type="text/html"))
    with pytest.raises(ConstituentSourceError, match="HTML"):
        fetch_constituent_snapshot(
            "https://example.com/list.csv",
            snapshot_date="2026-12-01",
            source_name="Test",
            expected_count=2,
            session=session,
        )


def test_rejects_empty_download():
    session = FakeSession(FakeResponse(content=b""))
    with pytest.raises(ConstituentSourceError, match="empty response"):
        fetch_constituent_snapshot(
            "https://example.com/list.csv",
            snapshot_date="2026-12-01",
            source_name="Test",
            expected_count=2,
            session=session,
        )


def test_rejects_oversized_download():
    session = FakeSession(FakeResponse(content=b"x" * 2_000_001))
    with pytest.raises(ConstituentSourceError, match="2 MB"):
        fetch_constituent_snapshot(
            "https://example.com/list.csv",
            snapshot_date="2026-12-01",
            source_name="Test",
            expected_count=2,
            session=session,
        )


def test_wraps_network_errors():
    session = FakeSession(error=requests.Timeout("timed out"))
    with pytest.raises(ConstituentSourceError, match="Unable to retrieve"):
        fetch_constituent_snapshot(
            "https://example.com/list.csv",
            snapshot_date="2026-12-01",
            source_name="Test",
            expected_count=2,
            session=session,
        )


def test_rejects_invalid_timeout():
    with pytest.raises(ValueError, match="timeout"):
        fetch_constituent_snapshot(
            "https://example.com/list.csv",
            snapshot_date="2026-12-01",
            source_name="Test",
            expected_count=2,
            timeout=0,
        )


def test_rejects_wrong_constituent_count_after_download():
    session = FakeSession()
    with pytest.raises(ConstituentSourceError, match="Expected 500"):
        fetch_constituent_snapshot(
            "https://example.com/list.csv",
            snapshot_date="2026-12-01",
            source_name="Test",
            expected_count=500,
            session=session,
        )
