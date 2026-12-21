from atlas.nse_security_identity import resolve_nse_rss_identity
from atlas.nse_security_master import parse_nse_equity_security_master


def test_official_master_snapshot_feeds_exact_identity_resolution():
    payload = (
        b'"SYMBOL","NAME OF COMPANY","SERIES","ISIN NUMBER"\n'
        b'"ALPHA","Alpha Industries Limited","EQ","INE000A01011"\n'
    )
    master, metadata = parse_nse_equity_security_master(
        payload, retrieved_at="2026-12-22T10:00:00+05:30"
    )
    assert metadata["payload_sha256"]
    resolved = resolve_nse_rss_identity(
        [{
            "company_name": "Alpha Industries Limited",
            "source_fields": {"series": "EQ"},
        }],
        master,
    )[0]
    assert resolved["identity_status"] == "resolved_exact_name_series"
    assert resolved["symbol"] == "ALPHA"
    assert resolved["isin"] == "INE000A01011"


def test_same_issuer_with_multiple_series_does_not_cross_resolve():
    payload = (
        b'"SYMBOL","NAME OF COMPANY","SERIES","ISIN NUMBER"\n'
        b'"ALPHA","Alpha Industries Limited","EQ","INE000A01011"\n'
        b'"ALPHA","Alpha Industries Limited","BE","INE000A01012"\n'
    )
    master, _ = parse_nse_equity_security_master(
        payload, retrieved_at="2026-12-22T10:00:00+05:30"
    )
    resolved = resolve_nse_rss_identity(
        [{
            "company_name": "Alpha Industries Limited",
            "source_fields": {"series": "EQ"},
        }],
        master,
    )[0]
    assert resolved["identity_status"] == "resolved_exact_name_series"
    assert resolved["isin"] == "INE000A01011"
