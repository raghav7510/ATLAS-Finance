import pytest

from atlas.nse_corporate_action_normalizer import normalise_nse_rss_event


def _item(purpose):
    return {
        "company_name": "Example Limited",
        "ex_date": "2026-12-22",
        "source_fields": {"series": "EQ", "purpose": purpose},
    }


def test_explicit_dividend_is_normalized_to_inr_per_share():
    result = normalise_nse_rss_event(_item("INTERIM DIVIDEND - RS 5 PER SHARE"))
    assert result["event_type"] == "dividend"
    assert result["normalization_status"] == "normalized"
    assert result["value"] == 5.0
    assert result["value_unit"] == "INR_PER_SHARE"


def test_explicit_face_value_subdivision_derives_share_ratio():
    result = normalise_nse_rss_event(
        _item("FACE VALUE SPLIT (SUB-DIVISION) - FROM RS 10/- PER SHARE TO RS 2/- PER SHARE")
    )
    assert result["event_type"] == "stock_split"
    assert result["value"] == 5.0
    assert result["value_unit"] == "NEW_SHARES_PER_OLD_SHARE"
    assert result["ratio_numerator"] == 10.0
    assert result["ratio_denominator"] == 2.0


def test_face_value_increase_is_not_misclassified_as_split():
    result = normalise_nse_rss_event(
        _item("FACE VALUE SPLIT - FROM RS 2/- PER SHARE TO RS 10/- PER SHARE")
    )
    assert result["event_type"] == "share_consolidation"
    assert result["value"] == pytest.approx(0.2)


def test_bonus_ratio_is_distinct_from_stock_split():
    result = normalise_nse_rss_event(_item("BONUS 2:1"))
    assert result["event_type"] == "bonus_issue"
    assert result["value"] == 2.0
    assert result["value_unit"] == "BONUS_SHARES_PER_EXISTING_SHARE"


def test_rights_are_classified_but_not_assigned_economics():
    result = normalise_nse_rss_event(_item("RIGHTS ISSUE 1:4"))
    assert result["event_type"] == "rights_issue"
    assert result["normalization_status"] == "classified_unquantified"
    assert result["value"] is None


def test_ambiguous_purpose_stays_in_manual_review():
    result = normalise_nse_rss_event(_item("CORPORATE ACTION AS PER SCHEME"))
    assert result["event_type"] == "unknown"
    assert result["normalization_status"] == "manual_review"


def test_identity_is_never_inferred_from_company_name():
    result = normalise_nse_rss_event(_item("BONUS 2:1"))
    assert result["identity_status"] == "pending_exact_security_identity"
    assert "isin" not in result
    assert "symbol" not in result
