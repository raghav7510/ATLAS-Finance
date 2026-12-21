"""Conservative event classification for NSE corporate-action RSS observations.

Only explicit, unambiguous source wording is converted into numeric economics.
This module never resolves a security identity from company-name text.
"""
from __future__ import annotations

import math
import re
from typing import Any


_DIVIDEND = re.compile(
    r"\bDIVIDEND\b.*?\bRS\.?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:/-)?\s*PER\s+SHARE\b",
    re.IGNORECASE,
)
_FACE_VALUE_SUBDIVISION = re.compile(
    r"\bFACE\s+VALUE\s+SPLIT\b.*?\bFROM\s+RS\.?\s*"
    r"([0-9]+(?:\.[0-9]+)?)\s*(?:/-)?\s*PER\s+SHARE\s+"
    r"TO\s+RS\.?\s*([0-9]+(?:\.[0-9]+)?)\s*(?:/-)?\s*PER\s+SHARE\b",
    re.IGNORECASE,
)
_BONUS = re.compile(
    r"\bBONUS\s+([0-9]+(?:\.[0-9]+)?)\s*:\s*([0-9]+(?:\.[0-9]+)?)\b",
    re.IGNORECASE,
)


def _base_result(item: dict[str, Any]) -> dict[str, Any]:
    fields = item.get("source_fields") or {}
    purpose = str(fields.get("purpose") or "").strip()
    return {
        "company_name": item.get("company_name"),
        "ex_date": item.get("ex_date"),
        "series": fields.get("series"),
        "event_type": "unknown",
        "normalization_status": "manual_review",
        "value": None,
        "value_unit": None,
        "ratio_numerator": None,
        "ratio_denominator": None,
        "raw_purpose": purpose,
        "normalization_rule": None,
        "identity_status": "pending_exact_security_identity",
    }


def normalise_nse_rss_event(item: dict[str, Any]) -> dict[str, Any]:
    """Classify an RSS item without guessing issuer identity or event terms."""
    result = _base_result(item)
    purpose = result["raw_purpose"]
    if not purpose:
        return result

    dividend = _DIVIDEND.search(purpose)
    if dividend:
        amount = float(dividend.group(1))
        if math.isfinite(amount) and amount > 0:
            result.update(
                event_type="dividend",
                normalization_status="normalized",
                value=amount,
                value_unit="INR_PER_SHARE",
                normalization_rule="explicit_rupees_per_share",
            )
            return result

    split = _FACE_VALUE_SUBDIVISION.search(purpose)
    if split:
        old_face, new_face = float(split.group(1)), float(split.group(2))
        if math.isfinite(old_face) and math.isfinite(new_face) and old_face > 0 and new_face > 0:
            if old_face > new_face:
                result.update(
                    event_type="stock_split",
                    normalization_status="normalized",
                    value=old_face / new_face,
                    value_unit="NEW_SHARES_PER_OLD_SHARE",
                    ratio_numerator=old_face,
                    ratio_denominator=new_face,
                    normalization_rule="explicit_face_value_subdivision_old_divided_by_new",
                )
                return result
            if old_face < new_face:
                result.update(
                    event_type="share_consolidation",
                    normalization_status="normalized",
                    value=old_face / new_face,
                    value_unit="NEW_SHARES_PER_OLD_SHARE",
                    ratio_numerator=old_face,
                    ratio_denominator=new_face,
                    normalization_rule="explicit_face_value_consolidation_old_divided_by_new",
                )
                return result

    bonus = _BONUS.search(purpose)
    if bonus:
        numerator, denominator = float(bonus.group(1)), float(bonus.group(2))
        if (
            math.isfinite(numerator) and math.isfinite(denominator)
            and numerator > 0 and denominator > 0
        ):
            result.update(
                event_type="bonus_issue",
                normalization_status="normalized",
                value=numerator / denominator,
                value_unit="BONUS_SHARES_PER_EXISTING_SHARE",
                ratio_numerator=numerator,
                ratio_denominator=denominator,
                normalization_rule="explicit_bonus_ratio_numerator_divided_by_denominator",
            )
            return result

    upper = purpose.upper()
    if "RIGHTS" in upper:
        result.update(event_type="rights_issue", normalization_status="classified_unquantified")
    elif "BUYBACK" in upper or "BUY BACK" in upper:
        result.update(event_type="buyback", normalization_status="classified_unquantified")
    elif any(token in upper for token in ("DIVIDEND", "SPLIT", "BONUS")):
        result.update(event_type="other_corporate_action", normalization_status="manual_review")
    return result
