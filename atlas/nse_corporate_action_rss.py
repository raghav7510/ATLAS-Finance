"""Live NSE corporate-action RSS fetch and conservative parser."""
from __future__ import annotations
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import re
from xml.etree import ElementTree
import requests

NSE_CORPORATE_ACTION_RSS_URL = "https://nsearchives.nseindia.com/content/RSS/Corporate_action.xml"
MAX_FEED_BYTES = 5 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 20

class NSECorporateActionFeedError(RuntimeError):
    """Raised when the official RSS feed cannot be safely retrieved or parsed."""

def _child_text(parent: ElementTree.Element, name: str) -> str:
    node = parent.find(name)
    return node.text.strip() if node is not None and node.text else ""

def _parse_source_datetime(value: str) -> dict:
    result = {"raw": value, "utc": None, "local_unqualified": None,
              "parse_status": "missing" if not value else "unparsed"}
    if not value:
        return result
    try:
        stamp = parsedate_to_datetime(value)
        if stamp.tzinfo is not None:
            result.update(utc=stamp.astimezone(timezone.utc).isoformat(),
                          parse_status="timezone_aware")
            return result
    except (TypeError, ValueError, OverflowError):
        pass
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y"):
        try:
            stamp = datetime.strptime(value, fmt)
            result.update(local_unqualified=stamp.isoformat(),
                          parse_status="timezone_unqualified")
            return result
        except ValueError:
            continue
    return result

def _parse_title(title: str) -> dict:
    match = re.match(r"^(?P<company>.+?)\\s+-\\s+Ex-Date:\\s*(?P<date>\\d{2}-[A-Za-z]{3}-\\d{4})\\s*$", title)
    if not match:
        return {"company_name": None, "ex_date": None, "title_parse_status": "unparsed"}
    try:
        date = datetime.strptime(match.group("date"), "%d-%b-%Y").date().isoformat()
    except ValueError:
        return {"company_name": match.group("company").strip(), "ex_date": None,
                "title_parse_status": "invalid_ex_date"}
    return {"company_name": match.group("company").strip(), "ex_date": date,
            "title_parse_status": "parsed"}

def _parse_description_fields(description: str) -> dict:
    fields = {}
    for segment in description.split("|"):
        key, separator, value = segment.partition(":")
        if separator:
            normalized = " ".join(key.strip().lower().split())
            if normalized and normalized not in fields:
                fields[normalized] = value.strip()
    return fields

def parse_nse_corporate_action_rss(payload: bytes, *, retrieved_at: str | None = None,
                                   source_url: str = NSE_CORPORATE_ACTION_RSS_URL) -> dict:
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
        title, description = _child_text(item, "title"), _child_text(item, "description")
        link, guid, pub_raw = (_child_text(item, name) for name in ("link", "guid", "pubDate"))
        if not any((title, description, link, guid, pub_raw)):
            continue
        publication = _parse_source_datetime(pub_raw)
        items.append({
            "title": title, "description": description, "link": link, "guid": guid,
            "pub_date_raw": pub_raw, "published_at_utc": publication["utc"],
            "published_at_local_unqualified": publication["local_unqualified"],
            "published_at_parse_status": publication["parse_status"],
            **_parse_title(title), "source_fields": _parse_description_fields(description),
        })
    build_raw = _child_text(channel, "lastBuildDate")
    build = _parse_source_datetime(build_raw)
    return {
        "source": "NSE Corporate Actions RSS", "source_url": source_url,
        "retrieved_at": retrieved_at or datetime.now(timezone.utc).isoformat(),
        "payload_sha256": sha256(payload).hexdigest(), "payload_bytes": len(payload),
        "channel": {
            "title": _child_text(channel, "title"), "link": _child_text(channel, "link"),
            "description": _child_text(channel, "description"),
            "last_build_date_raw": build_raw, "last_build_at_utc": build["utc"],
            "last_build_at_local_unqualified": build["local_unqualified"],
            "last_build_parse_status": build["parse_status"],
            "ttl_minutes": _child_text(channel, "ttl"),
        },
        "item_count": len(items), "items": items,
        "limitations": [
            "RSS is a rolling discovery feed and is not certified as a complete historical export.",
            "Feed items are raw observations; company names are not used as security identity keys.",
            "No ISIN or ticker is inferred from a company name.",
            "Purpose and face-value fields are source text; event economics require a separate validated normalizer.",
            "Naive publication timestamps are retained without assuming a timezone.",
        ],
    }

def fetch_nse_corporate_action_rss(*, session: requests.Session | None = None,
                                   timeout: int = DEFAULT_TIMEOUT_SECONDS,
                                   source_url: str = NSE_CORPORATE_ACTION_RSS_URL) -> tuple[dict, bytes, dict]:
    client = session or requests.Session()
    try:
        response = client.get(source_url, headers={
            "User-Agent": "ATLAS-Finance/1.0 (corporate-action monitoring)",
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.1",
        }, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise NSECorporateActionFeedError(f"Could not fetch NSE RSS feed: {exc}") from exc
    payload = response.content
    parsed = parse_nse_corporate_action_rss(payload, source_url=source_url)
    headers = {key: response.headers.get(header, "") for key, header in {
        "content_type": "Content-Type", "etag": "ETag", "last_modified": "Last-Modified",
        "http_date": "Date"}.items()}
    headers["status_code"] = response.status_code
    return parsed, payload, headers
