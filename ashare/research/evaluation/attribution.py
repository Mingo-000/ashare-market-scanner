"""Evidence-based descriptive attribution; no causal labels are invented."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable, Mapping


def attribute_performance(events: Iterable[Mapping[str, Any]], *,
                          dimensions: tuple[str, ...] = (
                              "market_regime", "board", "industry", "concept",
                              "liquidity_band", "signal_family", "recommendation_type",
                              "score_band", "horizon",
                          ), return_field: str = "net_return_pct") -> dict[str, Any]:
    rows = [dict(x) for x in events]
    output: dict[str, Any] = {"event_count": len(rows), "dimensions": {}}
    for dimension in dimensions:
        buckets: dict[str, list[float]] = defaultdict(list)
        counts: dict[str, int] = defaultdict(int)
        for row in rows:
            label = row.get(dimension)
            label = "MISSING_OR_UNVERIFIED" if label in (None, "") else str(label)
            counts[label] += 1
            try:
                value = float(row.get(return_field))
            except (TypeError, ValueError):
                continue
            if value == value and abs(value) != float("inf"):
                buckets[label].append(value)
        output["dimensions"][dimension] = {
            label: {"event_count": counts[label], "valid_return_count": len(buckets[label]),
                    "mean_return_pct": sum(buckets[label])/len(buckets[label]) if buckets[label] else None}
            for label in sorted(counts)
        }
    output["interpretation"] = "descriptive_association_only; no causal failure attribution"
    return output



def compare_with_benchmarks(events: Iterable[Mapping[str, Any]], *,
                            benchmark_by_date: Mapping[str, float],
                            sector_by_date: Mapping[tuple[str, str], float] | None = None,
                            return_field: str = "net_return_pct") -> dict[str, Any]:
    """Matched-date relative-return context; benchmark data must be point-in-time valid."""
    strategy, market, sector = [], [], []
    missing_market = missing_sector = 0
    for row in events:
        date = str(row.get("signal_date") or row.get("date") or "")
        board = str(row.get("board") or "")
        try:
            value = float(row[return_field])
            market_value = float(benchmark_by_date[date])
        except (KeyError, TypeError, ValueError):
            missing_market += 1
            continue
        if not all(map(lambda x: x == x and abs(x) != float("inf"), (value, market_value))):
            missing_market += 1
            continue
        strategy.append(value)
        market.append(market_value)
        if sector_by_date is not None:
            try:
                sector_value = float(sector_by_date[(date, str(row.get("industry") or row.get("concept") or ""))])
                if sector_value == sector_value and abs(sector_value) != float("inf"):
                    sector.append(value - sector_value)
                else:
                    missing_sector += 1
            except (KeyError, TypeError, ValueError):
                missing_sector += 1
    return {
        "matched_market_count": len(strategy),
        "missing_market_count": missing_market,
        "strategy_mean_pct": sum(strategy)/len(strategy) if strategy else None,
        "market_mean_pct": sum(market)/len(market) if market else None,
        "mean_market_relative_pct": sum((a-b) for a,b in zip(strategy,market))/len(strategy) if strategy else None,
        "matched_sector_relative_count": len(sector),
        "missing_sector_count": missing_sector,
        "mean_sector_relative_pct": sum(sector)/len(sector) if sector else None,
        "scope": "matched_date_descriptive_relative_performance_not_causal",
        "point_in_time_benchmark_required": True,
    }
