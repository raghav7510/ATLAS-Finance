from datetime import datetime, timezone
from hashlib import sha256

import pytest

from atlas.nse_corporate_action_rss import (
    NSECorporateActionFeedError,
    parse_nse_corporate_action_rss,
)


def test_parses_rss_items_and_preserves_raw_observations():
    payload = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel>
      <title>NSE Corporate Actions</title>
      <link>https://www.nseindia.com</link>
      <description>Corporate action feed</description>
      <lastBuildDate>Tue, 22 Dec 2026 10:00:00 +0530</lastBuildDate>
      <item>
        <title>Example Limited - Ex-Date: 23-Dec-2026</title>
        <description>Example Limited - Ex-Date: 23-Dec-2026</description>
        <link>https://www.nseindia.com/example</link>
        <guid>nse-example-1</guid>
        <pubDate>Tue, 22 Dec 2026 09:00:00 +0530</pubDate>
      </item>
    </channel></rss>"""

    result = parse_nse_corporate_action_rss(
        payload, retrieved_at="2026-12-22T10:01:00+05:30"
    )

    assert result["item_count"] == 1
    assert result["items"][0]["title"] == "Example Limited - Ex-Date: 23-Dec-2026"
    assert result["items"][0]["guid"] == "nse-example-1"
    assert result["items"][0]["published_at_utc"] == "2026-12-22T03:30:00+00:00"
    assert result["payload_sha256"] == sha256(payload).hexdigest()
    assert result["retrieved_at"] == "2026-12-22T10:01:00+05:30"
    assert "No event type" in result["limitations"][2]


def test_missing_or_invalid_pubdate_is_not_invented():
    payload = b"""<rss version="2.0"><channel><item>
      <title>Example</title><pubDate>not-a-date</pubDate>
    </item></channel></rss>"""
    result = parse_nse_corporate_action_rss(payload)
    assert result["items"][0]["published_at_utc"] is None


@pytest.mark.parametrize("payload", [b"", b"not xml", b"<html>blocked</html>"])
def test_rejects_empty_invalid_or_non_rss_payload(payload):
    with pytest.raises(NSECorporateActionFeedError):
        parse_nse_corporate_action_rss(payload)


def test_rejects_oversized_payload():
    with pytest.raises(NSECorporateActionFeedError, match="5 MiB"):
        parse_nse_corporate_action_rss(b"x" * (5 * 1024 * 1024 + 1))
