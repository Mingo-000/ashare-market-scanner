from ashare.research.strategy_lab.daily_close_models import (
    DAILY_CLOSE_MODEL_MATRIX, evaluate_daily_entry, model_matrix,
)


def test_daily_close_models_remove_intraday_entry_requirements():
    assert [item.model_id for item in DAILY_CLOSE_MODEL_MATRIX] == [
        "A_CLOSE", "B_CLOSE", "C_CLOSE"
    ]
    assert all("same_day_close_proxy" in item["entry_benchmarks"] for item in model_matrix())
    assert all("next_session_open" in item["entry_benchmarks"] for item in model_matrix())


def test_close_proxy_and_next_open_are_separated_and_costed():
    result = evaluate_daily_entry(
        {"date": "2026-01-01", "close": 10.0},
        [
            {"open": 10.2, "high": 10.8, "low": 10.1, "close": 10.5},
            {"open": 10.4, "high": 11.0, "low": 10.3, "close": 10.8},
        ],
    )
    assert result["same_day_close_entry"] == 10.0
    assert result["same_day_close_is_executable"] is False
    assert result["next_session_open_entry"] == 10.2
    assert result["horizons"]["1"]["close_proxy_gross_return_pct"] == 5.0
    assert result["horizons"]["1"]["next_open_gross_return_pct"] > 0
    assert result["horizons"]["1"]["close_proxy_net_return_pct"] < 5.0


def test_next_open_locked_limit_up_is_not_assumed_filled():
    result = evaluate_daily_entry(
        {"date": "2026-01-01", "close": 10.0},
        [{"open": 11.0, "high": 11.0, "low": 11.0, "close": 11.0, "is_limit_up": True}],
    )
    assert result["next_session_open_fill_status"] == "UNFILLABLE_ONE_PRICE_LIMIT_UP"
    assert result["next_session_open_entry"] is None
    assert "next_open_gross_return_pct" not in result["horizons"]["1"]
