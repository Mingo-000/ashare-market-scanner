from ashare.constants import INTRADAY_TARGET_END, INTRADAY_TARGET_START, PRE_LISTING
from ashare.validation.coverage import CoverageResult
from ashare.validation.listing import build_pre_listing_placeholder, is_pre_listing, usable_market_value


def test_pre_listing_sentinel_is_not_usable():
    assert PRE_LISTING == -1
    assert is_pre_listing(-1)
    assert is_pre_listing("-1")
    assert not usable_market_value(-1)
    assert usable_market_value(0)
    assert usable_market_value(12.5)


def test_intraday_target_window_is_fixed():
    assert (INTRADAY_TARGET_START, INTRADAY_TARGET_END) == ("14:35", "14:40")


def test_coverage_gate_is_strictly_below_one_percent():
    assert CoverageResult(expected=1000, received=991).passes()
    assert not CoverageResult(expected=1000, received=990).passes()


def test_coverage_rejects_invalid_denominator():
    try:
        CoverageResult(expected=0, received=0).passes()
    except ValueError:
        pass
    else:
        raise AssertionError("zero expected rows must be rejected")

    
def test_pre_listing_placeholder_marks_every_market_field_minus_one():
    row = build_pre_listing_placeholder("2026-06-01", "sh.688001", "sample")
    assert row["row_status"] == "pre_listing"
    assert all(row[field] == -1 for field in ("open", "high", "low", "close", "volume", "amount", "tradestatus"))
    assert not usable_market_value(row["close"])
    assert not usable_market_value(None)
