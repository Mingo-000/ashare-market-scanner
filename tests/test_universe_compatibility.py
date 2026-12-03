import pytest

from ashare.collectors.universe import (
    BOARD_MINIMUMS,
    board_for_code,
    build_eligible_universe,
    is_eligible_stock,
    validate_minimum_universe,
)


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("sh.600000", "main_sh"),
        ("sh.688001", "star"),
        ("sz.000001", "main_sz"),
        ("sz.300001", "chinext"),
        ("sh.000001", None),
        ("sz.688001", None),
        ("bj.430001", None),
    ],
)
def test_board_mapping_matches_legacy_regex(code, expected):
    assert board_for_code(code) == expected


def test_eligibility_preserves_legacy_name_and_trade_status_filters():
    assert is_eligible_stock("sh.600000", "浦发银行", "1", "main_sh")
    assert not is_eligible_stock("sh.600000", "ST示例", "1", "main_sh")
    assert not is_eligible_stock("sh.600000", "示例st股", "1", "main_sh")
    assert not is_eligible_stock("sh.600000", "退市示例", "1", "main_sh")
    assert not is_eligible_stock("sh.600000", "浦发银行", "0", "main_sh")
    assert not is_eligible_stock("sh.600000", "浦发银行", "1", "star")


def test_universe_is_deduplicated_by_code_and_sorted_like_legacy():
    rows = [
        {"code": "sh.600002", "code_name": "B", "tradeStatus": "1"},
        {"code": "sh.600001", "code_name": "A-old", "tradeStatus": "1"},
        {"code": "sh.600001", "code_name": "A-new", "tradeStatus": "1"},
        {"code": "sh.600003", "code_name": "ST-ignored", "tradeStatus": "1"},
        {"code": "sh.600004", "code_name": "paused", "tradeStatus": "0"},
    ]
    universe, counts = build_eligible_universe(rows, "main_sh")

    assert universe == [
        {"code": "sh.600001", "name": "A-new", "board": "main_sh"},
        {"code": "sh.600002", "name": "B", "board": "main_sh"},
    ]
    assert counts == {"main_sh": 2, "star": 0, "main_sz": 0, "chinext": 0}


@pytest.mark.parametrize("board", ["main_sh", "main_sz", "star", "chinext"])
def test_minimum_universe_thresholds_match_legacy(board):
    minimum = BOARD_MINIMUMS[board]
    validate_minimum_universe(board, minimum)
    with pytest.raises(RuntimeError) as exc:
        validate_minimum_universe(board, minimum - 1)
    assert str(exc.value) == (
        f"Eligible {board} universe unexpectedly small: {minimum - 1} "
        f"(minimum {minimum})"
    )
