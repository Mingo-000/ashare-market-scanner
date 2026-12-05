"""Read point-in-time market context and pass it into auction batch analysis."""
from __future__ import annotations

from ashare.analysis.auction_market_context_io import load_auction_market_context
from ashare.strategies.auction import evaluate_auction_batch


def evaluate_auction_batch_with_market_context(
    auction_records,
    *,
    prior_limit_up_pool,
    ab_pattern_candidates,
    decision_at: str,
    data_dir=None,
    auction_change_reference_pct: float = 3.0,
    min_auction_change_exclusive_pct: float = 0.0,
) -> dict:
    """Join persisted 09:26 auction rows with point-in-time market context.

    This is an offline-callable analysis entry, not a scheduled task. It does not
    bypass the strategy's PENDING_RULES state or create BUY decisions.
    """
    records = list(auction_records)
    signal_dates = {str(row.get("signal_date", "")) for row in records}
    if len(signal_dates) != 1 or not next(iter(signal_dates), ""):
        raise ValueError("auction_records must share one non-empty signal_date")
    signal_date = next(iter(signal_dates))
    codes = [str(row.get("code", "")).split(".")[0].zfill(6) for row in records]
    context_rows = load_auction_market_context(
        signal_date, codes, decision_at=decision_at, data_dir=data_dir,
    )
    results = evaluate_auction_batch(
        records,
        prior_limit_up_pool=prior_limit_up_pool,
        ab_pattern_candidates=ab_pattern_candidates,
        auction_change_reference_pct=auction_change_reference_pct,
        min_auction_change_exclusive_pct=min_auction_change_exclusive_pct,
        market_context_rows=context_rows,
    )
    return {
        "signal_date": signal_date,
        "decision_at": decision_at,
        "market_context_rows": context_rows,
        "results": results,
        "buy_decisions_enabled": False,
        "strategy_rules_status": "PENDING_RULES",
    }
