from pathlib import Path

import pandas as pd

from atlas.nse_corporate_action_rss import parse_nse_corporate_action_rss
from atlas.nse_security_identity import resolve_nse_rss_identity


def master(rows=None):
    rows = rows or [
        {"company_name": "Alpha Industries Limited", "symbol": "ALPHA",
         "series": "EQ", "isin": "INE000A01011"},
        {"company_name": "Beta Limited", "symbol": "BETA",
         "series": "BE", "isin": "INE000B01012"},
    ]
    return pd.DataFrame(rows)


def test_resolves_only_exact_normalized_name_and_series():
    observations = [{
        "company_name": "ALPHA INDUSTRIES LIMITED",
        "source_fields": {"series": "EQ"},
    }]
    result = resolve_nse_rss_identity(observations, master())[0]
    assert result["identity_status"] == "resolved_exact_name_series"
    assert result["symbol"] == "ALPHA"
    assert result["isin"] == "INE000A01011"


def test_resolves_exact_name_without_series_only_when_master_match_is_unique():
    result = resolve_nse_rss_identity(
        [{"company_name": "Alpha Industries Limited", "source_fields": {}}],
        master(),
    )[0]
    assert result["identity_status"] == "resolved_exact_name_unique_master"
    assert result["identity_match_method"] == "exact_normalized_company_name_unique_master_instrument"
    assert result["isin"] == "INE000A01011"


def test_does_not_fuzzy_match_company_names():
    result = resolve_nse_rss_identity(
        [{"company_name": "Alpha Industry Ltd", "source_fields": {"series": "EQ"}}],
        master(),
    )[0]
    assert result["identity_status"] == "unresolved_no_exact_master_match"


def test_duplicate_master_candidates_are_quarantined():
    rows = master().to_dict("records")
    rows.append({"company_name": "Alpha Industries Limited", "symbol": "ALPHA2",
                 "series": "EQ", "isin": "INE000C01013"})
    result = resolve_nse_rss_identity(
        [{"company_name": "Alpha Industries Limited", "source_fields": {"series": "EQ"}}],
        master(rows),
    )[0]
    assert result["identity_status"] == "ambiguous_multiple_master_rows"
    assert result["isin"] is None
    assert result["identity_candidate_count"] == 2


def test_malformed_isin_in_master_is_not_eligible():
    rows = [{"company_name": "Alpha Industries Limited", "symbol": "ALPHA",
             "series": "EQ", "isin": "BAD"}]
    result = resolve_nse_rss_identity(
        [{"company_name": "Alpha Industries Limited", "source_fields": {"series": "EQ"}}],
        master(rows),
    )[0]
    assert result["identity_status"] == "unresolved_no_exact_master_match"


def test_missing_master_schema_fails_closed():
    import pytest
    with pytest.raises(ValueError, match="missing required fields"):
        resolve_nse_rss_identity([], pd.DataFrame({"symbol": ["ALPHA"]}))


def test_null_values_in_security_master_are_skipped_not_crashing():
    rows = [
        {"company_name": "Alpha Industries Limited", "symbol": "ALPHA",
         "series": "EQ", "isin": "INE000A01011"},
        {"company_name": pd.NA, "symbol": pd.NA,
         "series": pd.NA, "isin": pd.NA},
    ]
    result = resolve_nse_rss_identity(
        [{"company_name": "Alpha Industries Limited", "source_fields": {"series": "EQ"}}],
        master(rows),
    )[0]
    assert result["identity_status"] == "resolved_exact_name_series"
    assert result["isin"] == "INE000A01011"


def test_missing_series_is_ambiguous_when_issuer_has_multiple_master_series():
    rows = master().to_dict("records")
    rows.append({"company_name": "Alpha Industries Limited", "symbol": "ALPHA", "series": "BE", "isin": "INE000A01012"})
    result = resolve_nse_rss_identity(
        [{"company_name": "Alpha Industries Limited", "source_fields": {}}],
        master(rows),
    )[0]
    assert result["identity_status"] == "ambiguous_multiple_master_rows"
    assert result["identity_candidate_count"] == 2
    assert result["isin"] is None


def test_actual_nse_rss_fixture_preserves_series_for_exact_identity_resolution():
    fixture = Path(__file__).parent / "fixtures" / "nse_corporate_actions_rss_sample.xml"
    parsed = parse_nse_corporate_action_rss(fixture.read_bytes())
    security_master = master([
        {"company_name": "GAIL (India) Limited", "symbol": "GAIL", "series": "EQ", "isin": "INE129A01019"},
        {"company_name": "Bosch Limited", "symbol": "BOSCHLTD", "series": "EQ", "isin": "INE323A01026"},
        {"company_name": "Shivalik Bimetal Controls Limited", "symbol": "SBCL", "series": "EQ", "isin": "INE386G01018"},
    ])
    resolved = resolve_nse_rss_identity(parsed["items"], security_master)
    assert [row["identity_status"] for row in resolved] == [
        "resolved_exact_name_series", "resolved_exact_name_series", "resolved_exact_name_series"
    ]
    assert [row["symbol"] for row in resolved] == ["GAIL", "BOSCHLTD", "SBCL"]
