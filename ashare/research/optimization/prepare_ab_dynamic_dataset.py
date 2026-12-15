"""Memory-bounded, board-at-a-time preparation for R001 dynamic A/B/AB research."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import resource
import time
from pathlib import Path

import pandas as pd

from ashare.analysis.data_access.daily_bars import list_board_daily_files
from ashare.research.optimization.ab_dynamic_v1 import BOARDS, _iter_events
from ashare.research.runtime import fingerprint_source_files
from ashare.storage.paths import research_root

SCHEMA_VERSION = 1
WARMUP_SESSIONS = 22
FORWARD_SESSIONS = 10
TRAIN_RATIO = 0.60
VALIDATION_RATIO = 0.20


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rss_peak_mb() -> float:
    # Linux reports ru_maxrss in KiB; macOS reports bytes.
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(value / (1024 if os.name == "posix" else 1024 * 1024), 2)


def _memory_budget_mb() -> float:
    configured = os.getenv("ASHARE_PREPARE_MAX_RSS_MB")
    if configured:
        budget = float(configured)
        if budget <= 0:
            raise ValueError("ASHARE_PREPARE_MAX_RSS_MB must be positive")
        return budget
    for path in (Path("/sys/fs/cgroup/memory.max"),
                 Path("/sys/fs/cgroup/memory/memory.limit_in_bytes")):
        if path.is_file():
            raw = path.read_text(encoding="ascii").strip()
            if raw.isdigit():
                limit = int(raw)
                if limit < 2**60:
                    return round(limit / (1024 * 1024) * 0.80, 2)
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        if line.startswith("MemTotal:"):
            return round(int(line.split()[1]) / 1024 * 0.70, 2)
    raise RuntimeError("Cannot determine a safe memory budget; refusing preparation")


def _guard_resources(started: float, memory_budget_mb: float) -> None:
    elapsed = time.time() - started
    max_seconds = int(os.getenv("ASHARE_PREPARE_MAX_SECONDS", "10800"))
    if elapsed > max_seconds:
        raise TimeoutError("Preparation exceeded hard runtime limit of %d seconds" % max_seconds)
    peak = _rss_peak_mb()
    if peak > memory_budget_mb:
        raise MemoryError("Preparation peak RSS %.2f MB exceeded budget %.2f MB" %
                          (peak, memory_budget_mb))


def _json_event(event: dict) -> tuple[dict, dict]:
    feature = dict(event)
    labels = feature.pop("forward")
    states = feature.get("b_states", {})
    feature["b_states"] = {
        "%d:%d" % key: value for key, value in states.items()
    }
    return feature, {"date": event["date"], "board": event["board"],
                     "code": event["code"], "forward": labels}


def _load_board_stock_rows(files: dict[str, Path], dates: list[str]) -> tuple[dict, int, int]:
    """Read one session CSV at a time; never concatenate a whole board into a DataFrame."""
    required = {"date", "code", "open", "high", "low", "close", "volume"}
    wanted = set(dates)
    stocks: dict[str, dict[str, dict]] = {}
    source_rows = 0
    for session, path in sorted(files.items()):
        day_from_name = pd.Timestamp(session).strftime("%Y-%m-%d")
        if day_from_name not in wanted:
            continue
        frame = pd.read_csv(path, dtype={"code": str}, encoding="utf-8-sig")
        missing = required - set(frame.columns)
        if missing:
            raise RuntimeError("%s missing columns: %s" % (path, sorted(missing)))
        frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
        for column in ("open", "high", "low", "close", "volume"):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        frame["code"] = frame["code"].astype(str).str.strip()
        frame = frame.dropna(subset=list(required))
        frame = frame[frame["code"] != ""]
        frame = frame.sort_values(["code", "date"]).drop_duplicates(
            ["code", "date"], keep="last"
        )
        source_rows += len(frame)
        for values in frame.itertuples(index=False, name=None):
            row = dict(zip(frame.columns, values))
            code = row["code"]
            day = pd.Timestamp(row["date"]).strftime("%Y-%m-%d")
            stocks.setdefault(code, {})[day] = row
        del frame
    return stocks, source_rows, len(stocks)


def _write_board(board: str, dates: list[str], files: dict[str, Path],
                 output: Path, started: float, memory_budget_mb: float) -> dict:
    stocks, rows, stock_count = _load_board_stock_rows(files, dates)
    if not stocks:
        raise RuntimeError("No daily rows for " + board)

    feature_path = output / (board + ".features.jsonl.gz")
    label_path = output / (board + ".labels.jsonl.gz")
    feature_tmp = feature_path.with_suffix(feature_path.suffix + ".tmp")
    label_tmp = label_path.with_suffix(label_path.suffix + ".tmp")
    count = 0
    try:
        with gzip.open(feature_tmp, "wt", encoding="utf-8", newline="\n") as features, \
             gzip.open(label_tmp, "wt", encoding="utf-8", newline="\n") as labels:
            for event in _iter_events({board: stocks}, dates, boards=(board,)):
                feature, label = _json_event(event)
                features.write(json.dumps(feature, ensure_ascii=False, separators=(",", ":")) + "\n")
                labels.write(json.dumps(label, ensure_ascii=False, separators=(",", ":")) + "\n")
                count += 1
                if count % 10000 == 0:
                    _guard_resources(started, memory_budget_mb)
                    print("心跳 board=%s events=%d peak_rss_mb=%.2f" %
                          (board, count, _rss_peak_mb()), flush=True)
        feature_tmp.replace(feature_path)
        label_tmp.replace(label_path)
    except BaseException:
        feature_tmp.unlink(missing_ok=True)
        label_tmp.unlink(missing_ok=True)
        raise
    del stocks
    return {
        "board": board, "source_rows": int(rows), "stock_count": int(stock_count),
        "event_count": count,
        "features": {"path": feature_path.name, "sha256": _sha256(feature_path),
                     "bytes": feature_path.stat().st_size},
        "labels": {"path": label_path.name, "sha256": _sha256(label_path),
                   "bytes": label_path.stat().st_size},
        "peak_rss_mb_after_board": _rss_peak_mb(),
    }

def prepare(output_dir: str | Path | None = None) -> dict:
    started = time.time()
    start_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started))
    configured_root = os.getenv("ASHARE_RESEARCH_ROOT")
    run_root = Path(configured_root) if configured_root else research_root()
    output = Path(output_dir) if output_dir else run_root / "prepared_dataset"
    memory_budget_mb = _memory_budget_mb()
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / "manifest.json"

    files_by_board = {board: list_board_daily_files(board) for board in BOARDS}
    normalized_sessions = {
        board: {pd.Timestamp(session).strftime("%Y-%m-%d") for session in files}
        for board, files in files_by_board.items()
    }
    date_sets = [set(sessions) for sessions in normalized_sessions.values()]
    dates = sorted(set.intersection(*date_sets))
    if len(dates) < 100:
        raise RuntimeError("Need at least 100 common daily sessions; found %d" % len(dates))
    signal_dates = dates[WARMUP_SESSIONS:-FORWARD_SESSIONS]
    if len(signal_dates) < 60:
        raise RuntimeError("Insufficient matured signal sessions for train/validation/OOS")
    train_end = int(len(signal_dates) * TRAIN_RATIO)
    validation_end = int(len(signal_dates) * (TRAIN_RATIO + VALIDATION_RATIO))
    splits = {
        "train": signal_dates[:train_end],
        "validation": signal_dates[train_end:validation_end],
        "oos": signal_dates[validation_end:],
    }
    source_fingerprints = fingerprint_source_files(files_by_board)
    code_sha = os.getenv("ASHARE_CODE_SHA") or os.getenv("GITHUB_SHA") or "unknown"
    identity = {
        "schema_version": SCHEMA_VERSION, "code_sha": code_sha,
        "source_fingerprints": source_fingerprints,
        "date_range": [dates[0], dates[-1]],
        "common_sessions": len(dates), "signal_sessions": len(signal_dates),
        "splits": {key: [value[0], value[-1], len(value)] for key, value in splits.items()},
    }
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
        if existing.get("identity") != identity:
            raise RuntimeError("Existing prepared cache identity differs; refusing overwrite")
        for board_info in existing.get("boards", []):
            for kind in ("features", "labels"):
                item = board_info[kind]
                path = output / item["path"]
                if not path.is_file() or _sha256(path) != item["sha256"]:
                    raise RuntimeError("Existing cache integrity failure: " + str(path))
        return existing

    identity_sha = hashlib.sha256(
        json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    board_results = []
    for index, board in enumerate(BOARDS, 1):
        print("准备进度 board=%s (%d/%d) peak_rss_mb=%.2f" %
              (board, index, len(BOARDS), _rss_peak_mb()), flush=True)
        checkpoint_path = output / (board + ".checkpoint.json")
        if checkpoint_path.is_file():
            checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
            if checkpoint.get("identity_sha256") != identity_sha:
                raise RuntimeError("Board checkpoint identity mismatch: " + board)
            board_result = checkpoint["board"]
            for kind in ("features", "labels"):
                item = board_result[kind]
                path = output / item["path"]
                if not path.is_file() or _sha256(path) != item["sha256"]:
                    raise RuntimeError("Board checkpoint cache integrity failure: " + str(path))
            board_results.append(board_result)
            print("恢复已完成板块 board=%s events=%d" %
                  (board, board_result["event_count"]), flush=True)
            continue

        _guard_resources(started, memory_budget_mb)
        board_result = _write_board(board, dates, files_by_board[board], output, started, memory_budget_mb)
        _guard_resources(started, memory_budget_mb)
        checkpoint = {"identity_sha256": identity_sha, "board": board_result}
        temporary_checkpoint = checkpoint_path.with_suffix(".json.tmp")
        temporary_checkpoint.write_text(
            json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        temporary_checkpoint.replace(checkpoint_path)
        board_results.append(board_result)
        print("板块完成 board=%s events=%d peak_rss_mb=%.2f" %
              (board, board_result["event_count"], _rss_peak_mb()), flush=True)

    finished = time.time()
    manifest = {
        "identity": identity, "boards": board_results,
        "cache_format": "gzip-jsonl; features and forward labels are separate files",
        "feature_schema_version": SCHEMA_VERSION,
        "entry_convention": "signal-day-close",
        "forward_label_horizons": [1, 3, 5, 10],
        "runtime": {
            "started_at_utc": start_iso,
            "finished_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(finished)),
            "elapsed_seconds": round(finished - started, 3),
            "peak_rss_mb": _rss_peak_mb(), "memory_budget_mb": memory_budget_mb,
            "max_runtime_seconds": int(os.getenv("ASHARE_PREPARE_MAX_SECONDS", "10800")), "exit_code": 0,
        },
    }
    temporary = manifest_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(manifest_path)
    print("数据准备完成 elapsed_seconds=%.2f peak_rss_mb=%.2f manifest=%s" %
          (finished - started, _rss_peak_mb(), manifest_path), flush=True)
    return manifest


if __name__ == "__main__":
    prepare()
