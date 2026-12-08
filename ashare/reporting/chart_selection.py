"""Capacity-only chart selection for the intraday report."""
from __future__ import annotations
import json
import os

DEFAULT_BOARD_QUOTAS = {"main_sh": 12, "main_sz": 12, "chinext": 8, "star": 8}
MAX_CHARTS = 40

def _quotas():
    raw = os.getenv("ASHARE_1440_CHART_QUOTAS", "").strip()
    if not raw:
        return dict(DEFAULT_BOARD_QUOTAS)
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("ASHARE_1440_CHART_QUOTAS must be a JSON object")
    quotas = dict(DEFAULT_BOARD_QUOTAS)
    for board, count in value.items():
        if board not in quotas or not isinstance(count, int) or count < 0:
            raise ValueError(f"Invalid chart quota for {board!r}")
        quotas[board] = count
    return quotas

def _rank(candidate):
    return (-(float(candidate.get("score_total") or 0)),
            -(float(candidate.get("today_vs_previous_day_volume_multiple") or 0)),
            str(candidate.get("code") or ""))

def select_chart_candidates(boards, selected_boards):
    quotas = _quotas()
    selected = tuple(selected_boards)
    selected_quota_total = sum(quotas[board] for board in selected)
    if selected_quota_total > MAX_CHARTS:
        raise ValueError(
            f"Selected board chart quotas total {selected_quota_total}, exceeding hard maximum {MAX_CHARTS}"
        )
    capacity = selected_quota_total
    by_board = {board: [] for board in selected}
    for board_result in boards:
        board = board_result.get("board")
        if board not in by_board:
            continue
        candidates = [item for item in board_result.get("candidates", []) if item.get("final_candidate")]
        candidates.sort(key=_rank)
        by_board[board] = candidates
        for candidate in candidates:
            candidate["chart_selected"] = False
    chosen = []
    for board in selected:
        own = by_board[board][:quotas[board]]
        for candidate in own:
            candidate["chart_selected"] = True
            chosen.append(candidate)
    remaining = [candidate for board in selected for candidate in by_board[board] if not candidate.get("chart_selected")]
    remaining.sort(key=_rank)
    for candidate in remaining[:max(0, capacity-len(chosen))]:
        candidate["chart_selected"] = True
        chosen.append(candidate)
    summary = {
        "maximum_images": MAX_CHARTS,
        "selected_capacity": capacity,
        "initial_board_quotas": {board: quotas[board] for board in selected},
        "selected_candidate_count": len(chosen),
        "generated_image_count": 0,
        "score_threshold": None,
        "unselected_board_quotas_released": False,
    }
    return {"candidates": chosen, "summary": summary}
