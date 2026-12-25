"""Deterministic evaluation of user-defined EOD price alerts."""
from __future__ import annotations

import math
from typing import Any


SUPPORTED_ALERTS = {
    "price_above",
    "price_below",
    "daily_change_pct_above",
    "daily_change_pct_below",
}


class AlertEvaluationError(ValueError):
    """Raised when an alert definition or observation is incomplete."""


def evaluate_price_alert(
    alert_type: str,
    configuration: dict[str, Any],
    observation: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate one alert using a timestamped provider observation.

    Supported alert types compare the latest close or one-session percentage
    move. The returned result preserves provider, as-of and data-status fields.
    """
    kind = str(alert_type or "").strip().lower()
    if kind not in SUPPORTED_ALERTS:
        raise AlertEvaluationError(f"Unsupported alert type: {kind!r}.")
    symbol = str(configuration.get("symbol") or "").strip().upper()
    if not symbol:
        raise AlertEvaluationError("Alert configuration requires a symbol.")
    field = "price" if kind in {"price_above", "price_below"} else "daily_change_pct"
    try:
        threshold = float(configuration["threshold"])
        observed = float(observation[field])
    except (KeyError, TypeError, ValueError) as exc:
        raise AlertEvaluationError(f"Alert requires a finite {field} and threshold.") from exc
    if not math.isfinite(threshold) or not math.isfinite(observed):
        raise AlertEvaluationError("Alert threshold and observation must be finite.")
    if not observation.get("as_of"):
        raise AlertEvaluationError("Alert observation requires an as-of timestamp.")
    if kind.endswith("_above"):
        triggered = observed > threshold
    else:
        triggered = observed < threshold
    return {
        "symbol": symbol,
        "alert_type": kind,
        "field": field,
        "observed_value": observed,
        "threshold": threshold,
        "triggered": triggered,
        "as_of": str(observation["as_of"]),
        "provider": str(observation.get("provider") or "unknown"),
        "data_status": str(observation.get("data_status") or "unknown"),
        "exchange_authorised": bool(observation.get("exchange_authorised", False)),
    }
