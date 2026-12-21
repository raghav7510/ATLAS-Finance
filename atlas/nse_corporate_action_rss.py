"""Fetch and preserve the official NSE corporate-action RSS feed.

RSS is a discovery/monitoring source, not a complete structured corporate-action
master. Items are stored as raw observations; this module never infers ISIN,
symbol, event economics, or reconciliation status from company-name text.
"""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from xml.etree import ElementTree

import requests


NSE_CORPORATE_ACTION_RSS_URL = (
    "https://nsearchives.nseindia.com/content/RSS/Corporate_action.xml"
)
MAX_FEED_BYTES = 5 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 20


class NSECorporateActionFeedError(RuntimeError):
    """Raised when the official RSS feed cannot be safely retrieved or parsed."""


def _child_text(parent: ElementTree.Element, name: str) -> str:
    node = parent.find(name)
    if node is None or node.text is None:
        return ""
    return node.text.strip()


def _parse_pub_date(value: str) -> str | None:
    if not value:
        return None
    try:
        stamp = parsedate_to_datetime(value)
        if stamp.tzinfo is None:
            return None
        return stamp.astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def parse_nse_corporate_action_rss(
    payload: bytes,
    *,
    retrieved_at: str | None = None,
    source_url: str = NSE_CORPORATE_ACTION_RSS_URL,
) -> dict:
    """Parse an RSS 2.0 payload while retaining raw item fields and source hash."""
    if not isinstance(payload, bytes) or not payload:
        raise NSECorporateActionFeedError("RSS response is empty.")
    if len(payload) > MAX_FEED_BYTES:
        raise NSECorporateActionFeedError("RSS response exceeds the 5 MiB safety limit.")

    try:
        root = ElementTree.fromstring(payload)
    except ElementTree.ParseError as exc:
        raise NSECorporateActionFeedError(f"Invalid RSS XML: {exc}") from exc

    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise NSECorporateActionFeedError("Expected an RSS 2.0 document with a channel.")

    items = []
    for item in channel.findall("item"):
        title = _child_text(item, "title")
        description = _child_text(item, "description")
        link = _child_text(item, "link")
        guid = _child_text(item, "guid")
        pub_date_raw = _child_text(item, "pubDate")
        if not any((title, description, link, guid, pub_date_raw)):
            continue
        items.append({
            "title": title,
            "description": description,
            "link": link,
            "guid": guid,
            "pub_date_raw": pub_date_raw,
            "published_at_utc": _parse_pub_date(pub_date_raw),
        })

    return {
        "source": "NSE Corporate Actions RSS",
        "source_url": source_url,
        "retrieved_at": retrieved_at or datetime.now(timezone.utc).isoformat(),
        "payload_sha256": sha256(payload).hexdigest(),
        "payload_bytes": len(payload),
        "channel": {
            "title": _child_text(channel, "title"),
            "link": _child_text(channel, "link"),
            "description": _child_text(channel, "description"),
            "last_build_date": _child_text(channel, "lastBuildDate"),
        },
        "item_count": len(items),
        "items": items,
        "limitations": [
            "RSS is a rolling discovery feed and is not certified as a complete historical export.",
            "Feed items are raw observations; company names are not used as security identity keys.",
            "No event type, rupee value, ISIN, or exchange completeness is inferred by this parser.",
            "Feed publication timestamps may be absent or malformed and remain unverified.",
        ],
    }


def fetch_nse_corporate_action_rss(
    *,
    session: requests.Session | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    source_url: str = NSE_CORPORATE_ACTION_RSS_URL,
) -> tuple[dict, bytes, dict]:
    """Fetch the current official feed and return parsed data, exact bytes and headers."""
    client = session or requests.Session()
    try:
        response = client.get(
            source_url,
            headers={
                "User-Agent": "ATLAS-Finance/1.0 (corporate-action monitoring)",
                "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.1",
            },
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise NSECorporateActionFeedError(f"Could not fetch NSE RSS feed: {exc}") from exc

    payload = response.content
    parsed = parse_nse_corporate_action_rss(
        payload,
        source_url=source_url,
    )
    headers = {
        "content_type": response.headers.get("Content-Type", ""),
        "etag": response.headers.get("ETag", ""),
        "last_modified": response.headers.get("Last-Modified", ""),
        "http_date": response.headers.get("Date", ""),
        "status_code": response.status_code,
    }
    return parsed, payload, headers
