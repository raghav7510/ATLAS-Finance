import pytest

from atlas.alerts import AlertEvaluationError, evaluate_price_alert


def observation(price=125.0, change=2.5):
    return {
        "price": price,
        "daily_change_pct": change,
        "as_of": "2026-12-22T10:00:00+05:30",
        "provider": "yfinance",
        "data_status": "third_party_delayed_or_eod",
        "exchange_authorised": False,
    }


@pytest.mark.parametrize(
    "kind,config,obs,expected",
    [
        ("price_above", {"symbol": "INFY", "threshold": 120}, observation(), True),
        ("price_below", {"symbol": "INFY", "threshold": 130}, observation(), True),
        ("daily_change_pct_above", {"symbol": "INFY", "threshold": 2}, observation(), True),
        ("daily_change_pct_below", {"symbol": "INFY", "threshold": 3}, observation(), True),
        ("price_above", {"symbol": "INFY", "threshold": 130}, observation(), False),
    ],
)
def test_price_alert_evaluation(kind, config, obs, expected):
    result = evaluate_price_alert(kind, config, obs)
    assert result["triggered"] is expected
    assert result["symbol"] == "INFY"
    assert result["provider"] == "yfinance"
    assert result["exchange_authorised"] is False


def test_alert_requires_supported_type_and_symbol():
    with pytest.raises(AlertEvaluationError, match="Unsupported"):
        evaluate_price_alert("insider_trade", {"symbol": "INFY", "threshold": 1}, observation())
    with pytest.raises(AlertEvaluationError, match="symbol"):
        evaluate_price_alert("price_above", {"threshold": 1}, observation())


def test_alert_requires_timestamped_finite_observation():
    with pytest.raises(AlertEvaluationError, match="as-of"):
        evaluate_price_alert(
            "price_above", {"symbol": "INFY", "threshold": 1},
            {"price": 10, "as_of": None},
        )
    with pytest.raises(AlertEvaluationError, match="finite"):
        evaluate_price_alert(
            "price_above", {"symbol": "INFY", "threshold": float("inf")},
            observation(),
        )
