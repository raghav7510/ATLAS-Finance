"""HTTP adapter for downloading a permitted index constituent CSV source."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import requests

from atlas.universe import normalise_constituent_snapshot


DEFAULT_TIMEOUT_SECONDS = 20
MAX_DOWNLOAD_BYTES = 2_000_000


class ConstituentSourceError(RuntimeError):
    """Raised when a constituent source cannot be retrieved safely."""


def fetch_constituent_snapshot(
    source_url: str,
    *,
    snapshot_date: str,
    source_name: str,
    expected_count: int | None = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    session: Any = None,
):
    """Download and validate a constituent CSV while preserving retrieval provenance.

    The URL is deliberately supplied by configuration: deployments must use a
    source they are permitted to access and retain. This adapter does not scrape
    HTML pages or silently fall back to stale hard-coded constituents.
    """
    if not source_url.startswith("https://"):
        raise ValueError("Constituent source must use HTTPS.")
    if timeout < 1 or timeout > 120:
        raise ValueError("timeout must be between 1 and 120 seconds.")

    client = session or requests
    try:
        response = client.get(
            source_url,
            timeout=timeout,
            headers={"Accept": "text/csv,application/csv;q=0.9,*/*;q=0.1"},
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise ConstituentSourceError(f"Unable to retrieve constituent source: {exc}") from exc

    payload = response.content
    if not payload:
        raise ConstituentSourceError("Constituent source returned an empty response.")
    if len(payload) > MAX_DOWNLOAD_BYTES:
        raise ConstituentSourceError("Constituent source exceeded the 2 MB safety limit.")
    content_type = response.headers.get("Content-Type", "").lower()
    if "text/html" in content_type:
        raise ConstituentSourceError("Source returned HTML instead of a CSV file.")

    retrieved_at = datetime.now(timezone.utc).isoformat()
    try:
        import io
        import pandas as pd
        frame = pd.read_csv(io.BytesIO(payload))
        return normalise_constituent_snapshot(
            frame,
            snapshot_date=snapshot_date,
            source_url=source_url,
            retrieved_at=retrieved_at,
            source_name=source_name,
            expected_count=expected_count,
        )
    except (ValueError, UnicodeDecodeError, pd.errors.ParserError) as exc:
        raise ConstituentSourceError(f"Downloaded constituent CSV failed validation: {exc}") from exc
