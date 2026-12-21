from hashlib import sha256
from pathlib import Path

import pytest

from atlas.nse_corporate_action_rss import (
    NSECorporateActionFeedError,
    parse_nse_corporate_action_rss,
)

FIXTURE = Path(__file__).parent / "fixtures" / "nse_corporate_actions_rss_sample.xml"


def test_parses_actual_nse_feed_fixture_without_timezone_guessing():
    payload = FIXTURE.read_bytes()
    result = parse_nse_corporate_action_rss(
        payload, retrieved_at="2026-12-21T19:28:15.485703+00:00"
    )
    assert result["item_count"] == 3
    assert result["payload_sha256"] == sha256(payload).hexdigest()
    assert result["channel"]["ttl_minutes"] == "5"
    assert result["channel"]["last_build_parse_status"] == "timezone_unqualified"
    assert result["channel"]["last_build_at_utc"] is None
    assert result["channel"]["last_build_at_local_unqualified"] == "2026-12-21T18:01:19"
    items = result["items"]
    assert [item["company_name"] for item in items] == [
        "GAIL (India) Limited", "Bosch Limited", "Shivalik Bimetal Controls Limited"
    ]
    assert [item["ex_date"] for item in items] == [
        "2026-12-22", "2026-12-23", "2026-12-24"
    ]
    assert items[0]["source_fields"] == {
        "series": "EQ", "purpose": "INTERIM DIVIDEND - RS 5 PER SHARE",
        "face value": "10", "record date": "22-Dec-2026",
        "book closure start date": "-", "book closure end date": "-",
    }
    assert items[1]["source_fields"]["purpose"] == (
        "FACE VALUE SPLIT (SUB-DIVISION) - FROM RS 10/- PER SHARE TO RS 2/- PER SHARE"
    )
    assert items[2]["source_fields"]["purpose"] == "BONUS 2:1"
    for item in items:
        assert item["published_at_utc"] is None
        assert item["published_at_local_unqualified"] == "2026-12-21T06:12:14"
        assert item["published_at_parse_status"] == "timezone_unqualified"


def test_parses_timezone_aware_rfc822_publication_date():
    payload = b"""<rss version="2.0"><channel><item>
      <title>Example Limited - Ex-Date: 23-Dec-2026</title>
      <pubDate>Tue, 22 Dec 2026 09:00:00 +0530</pubDate>
    </item></channel></rss>"""
    result = parse_nse_corporate_action_rss(payload)
    assert result["items"][0]["published_at_utc"] == "2026-12-22T03:30:00+00:00"
    assert result["items"][0]["published_at_local_unqualified"] is None


def test_missing_or_invalid_pubdate_is_not_invented():
    payload = b"""<rss version="2.0"><channel><item>
      <title>Example</title><pubDate>not-a-date</pubDate>
    </item></channel></rss>"""
    result = parse_nse_corporate_action_rss(payload)
    assert result["items"][0]["published_at_utc"] is None
    assert result["items"][0]["published_at_parse_status"] == "unparsed"


@pytest.mark.parametrize("payload", [b"", b"not xml", b"<html>blocked</html>"])
def test_rejects_empty_invalid_or_non_rss_payload(payload):
    with pytest.raises(NSECorporateActionFeedError):
        parse_nse_corporate_action_rss(payload)


def test_rejects_oversized_payload():
    with pytest.raises(NSECorporateActionFeedError, match="5 MiB"):
        parse_nse_corporate_action_rss(b"x" * (5 * 1024 * 1024 + 1))
