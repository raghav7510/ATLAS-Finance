import pytest

from atlas.nse_security_master import (
    NSESecurityMasterError,
    parse_nse_equity_security_master,
)


def test_parses_official_style_security_master_and_hashes_payload():
    payload = (
        b'"SYMBOL","NAME OF COMPANY","SERIES","ISIN NUMBER"\n'
        b'"ALPHA","Alpha Industries Limited","EQ","INE000A01011"\n'
        b'"BETA","Beta Limited","BE","INE000B01012"\n'
    )
    master, metadata = parse_nse_equity_security_master(
        payload, retrieved_at="2026-12-22T10:00:00+05:30"
    )
    assert list(master["symbol"]) == ["ALPHA", "BETA"]
    assert metadata["row_count"] == 2
    assert len(metadata["payload_sha256"]) == 64
    assert metadata["retrieved_at"] == "2026-12-22T04:30:00+00:00"


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"not,a,security,master\n1,2,3,4\n",
        b'"SYMBOL","NAME OF COMPANY","SERIES","ISIN NUMBER"\n'
        b'"ALPHA","Alpha Industries Limited","EQ","BAD"\n',
        b'"SYMBOL","NAME OF COMPANY","SERIES","ISIN NUMBER"\n'
        b'"ALPHA","Alpha Industries Limited","EQ","INE000A01011"\n'
        b'"ALPHA","Alpha Industries Limited","EQ","INE000B01012"\n',
    ],
)
def test_rejects_invalid_or_duplicate_security_master(payload):
    with pytest.raises(NSESecurityMasterError):
        parse_nse_equity_security_master(payload)


def test_rejects_naive_retrieval_timestamp():
    payload = (
        b'"SYMBOL","NAME OF COMPANY","SERIES","ISIN NUMBER"\n'
        b'"ALPHA","Alpha Industries Limited","EQ","INE000A01011"\n'
    )
    with pytest.raises(NSESecurityMasterError, match="timezone"):
        parse_nse_equity_security_master(payload, retrieved_at="2026-12-22T10:00:00")

def test_security_master_minimum_row_guard_rejects_truncated_live_snapshot():
    payload = (
        b'"SYMBOL","NAME OF COMPANY","SERIES","ISIN NUMBER"\n'
        b'"ALPHA","Alpha Industries Limited","EQ","INE000A01011"\n'
    )
    with pytest.raises(NSESecurityMasterError, match="minimum expected"):
        parse_nse_equity_security_master(
            payload,
            retrieved_at="2026-12-22T10:00:00+05:30",
            minimum_rows=1000,
        )
