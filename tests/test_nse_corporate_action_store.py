from datetime import datetime, timezone
import pytest

from atlas.nse_corporate_action_store import _observation_id, _aware_datetime


def test_observation_id_uses_guid_when_available():
    item = {"guid": "abc", "title": "headline"}
    first = _observation_id(item, "https://nse.example/rss")
    second = _observation_id({"guid": "abc", "title": "changed headline"}, "https://nse.example/rss")
    assert first == second


def test_observation_id_falls_back_to_raw_item_fingerprint():
    item = {"title": "headline", "description": "body", "link": "url", "pub_date_raw": "date"}
    assert _observation_id(item, "https://nse.example/rss") == _observation_id(item, "https://nse.example/rss")
    assert _observation_id(item, "https://nse.example/rss") != _observation_id(
        {**item, "description": "changed"}, "https://nse.example/rss"
    )


def test_retrieved_at_requires_explicit_timezone():
    with pytest.raises(ValueError, match="explicit timezone"):
        _aware_datetime("2026-12-21T10:00:00")
    assert _aware_datetime("2026-12-21T10:00:00+05:30").tzinfo == timezone.utc
