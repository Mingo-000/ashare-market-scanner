"""Research adapter to the formal daily_replay Strategy API."""
from __future__ import annotations
from typing import Any, Mapping
from ashare.analysis.contracts import DataVersion, HistoricalReplayInput
from ashare.analysis.daily_replay import analyze_daily_replay
from ashare.strategies.engine import execute_strategy
from ashare.strategies.outputs import to_report_payload
from ashare.strategies.parameters import load_parameters

def build_daily_replay_features(feature: Mapping[str,Any], board_data: Mapping[str,Any], dates: list[str]) -> dict[str,Any] | None:
    board,code,day=str(feature["board"]),str(feature["code"]),str(feature["date"])
    by_day=board_data[board][code]; index=int(feature["day_index"])
    prior=[by_day.get(dates[j]) for j in range(index-5,index)]
    signal=by_day.get(day)
    if signal is None or any(row is None for row in prior): return None
    request=HistoricalReplayInput(version=DataVersion(trade_date=day,decision_time="15:00",snapshot_version="daily",source="research_daily_v3_adapter",completeness_status="AVAILABLE"),board=board,decision_date=day,daily_history_visible_at_decision=prior+[signal])
    features,status=analyze_daily_replay(request)
    return features if status=="features_ready" else None

def candidate_strategy_params(config: Mapping[str,Any]) -> dict[str,Any]:
    if config.get("pattern") not in {"either","A","B"}: raise ValueError("optimizer candidates must require formal A/B qualification")
    params=load_parameters("daily_replay")
    params.update({"today_vs_prevday_min":float(config["vol_min"]),"today_vs_prevday_max":float(config["vol_max"]),"previous_volume_shrink_max":float(config["shrink_max"]),"ma5_deviation_min":0.0,"ma5_deviation_max":float(config["dev_max"]),"upper_shadow_ratio_max":float(config["upper_max"])})
    return params

def qualify_daily_replay_candidate(features: Mapping[str,Any] | None, config: Mapping[str,Any], *, params: Mapping[str,Any] | None = None) -> dict[str,Any] | None:
    if features is None: return None
    effective_params=dict(params) if params is not None else candidate_strategy_params(config)
    result=execute_strategy("daily_replay",dict(features),params=effective_params,allow_disabled=True)
    return to_report_payload(result)
