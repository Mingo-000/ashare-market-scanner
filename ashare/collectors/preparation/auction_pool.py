"""Prepare immutable prior-session main-board limit-up pool snapshots."""
from datetime import datetime, timedelta
import pandas as pd
from ashare.storage.paths import data_root
DATA_ROOT = data_root()
OUT_DIR = DATA_ROOT / "auction_daily"
BOARDS = ("main_sh", "main_sz")
def _is_one(value):
    if isinstance(value, bool): return value
    try: return float(str(value).strip()) == 1.0
    except (TypeError, ValueError): return str(value).strip().lower() in {"true", "yes", "y"}

def _main_board_code(code, board):
    """Return six-digit code only when its exchange prefix matches the board."""
    raw = str(code or "").strip().upper()
    if raw.startswith(("SH.", "SZ.")):
        market, digits = raw.split(".", 1)
    elif raw.endswith((".SH", ".SZ")):
        digits, market = raw.split(".", 1)
    else:
        market, digits = "", raw
    if len(digits) != 6 or not digits.isdigit():
        return None
    expected = {"main_sh": ("SH", ("60",)), "main_sz": ("SZ", ("00",))}
    if board not in expected:
        return None
    market_expected, prefixes = expected[board]
    if not digits.startswith(prefixes):
        return None
    if market and market != market_expected:
        return None
    return digits


def load_prior_limit_up_pool(trade_date):
    """Build the previous-session closing-limit-up pool from main-board daily bars.

    The existing ordinary-main-board 10% limit rule is retained. Records with
    insufficient listing history, zero-volume bars, ST/delisting names, or
    board/code mismatches are not collected. No separate trading-status lookup is used.
    """
    pool = []
    board_dates = {}
    for board in BOARDS:
        base = DATA_ROOT / "boards" / board
        files = sorted((base / "daily").glob("*.csv"))
        if not files:
            raise RuntimeError(f"No daily history files for {board}")
        hist = pd.concat(
            [pd.read_csv(p, dtype={"code": str}, encoding="utf-8-sig") for p in files],
            ignore_index=True,
        )
        hist["date"] = pd.to_datetime(hist["date"], errors="coerce")
        for col in ("open", "high", "low", "close", "volume"):
            if col in hist.columns:
                hist[col] = pd.to_numeric(hist[col], errors="coerce")
        hist = hist.dropna(subset=["date", "code", "close"]).sort_values(["code", "date"])
        hist = hist.drop_duplicates(["code", "date"], keep="last")
        hist = hist[hist["date"] < pd.Timestamp(trade_date)]
        if hist.empty:
            raise RuntimeError(f"No prior-session bars for {board} before {trade_date}")
        latest = hist["date"].max()
        board_dates[board] = latest.strftime("%Y-%m-%d")
        for raw_code, all_rows in hist.groupby("code"):
            code = _main_board_code(raw_code, board)
            if code is None:
                continue
            rows = all_rows.sort_values("date")
            # Main-board IPOs have no daily price limit during their first five
            # trading sessions; require at least six historical sessions before
            # applying the ordinary 10% limit-price formula.
            if len(rows) < 6:
                continue
            today, prev = rows.iloc[-1], rows.iloc[-2]
            if today["date"] != latest or pd.isna(prev["close"]) or float(prev["close"]) <= 0:
                continue
            name = str(today.get("name", "")).strip()
            # ST risk labels are prefixes in Chinese stock names. A broad
            # substring check incorrectly rejects ordinary names containing
            # "ST" elsewhere (for example, "数值型非ST标记").
            normalized_name = name.upper()
            is_st_name = normalized_name.startswith(("ST", "*ST", "SST", "S*ST"))
            if is_st_name or "退" in name:
                continue
            if "isST" in rows.columns:
                if _is_one(today.get("isST", "")):
                    continue
            if "volume" not in rows.columns or pd.isna(today.get("volume")) or float(today["volume"]) <= 0:
                continue
            limit_price = round(float(prev["close"]) * 1.10 + 1e-9, 2)
            if abs(float(today["close"]) - limit_price) <= 0.011:
                pool.append({
                    "trade_date": trade_date,
                    "signal_date": latest.strftime("%Y-%m-%d"),
                    "board": board,
                    "code": code,
                    "full_code": str(raw_code),
                    "name": name,
                    "previous_close": float(prev["close"]),
                    # BaoStock daily volume is shares; AKShare auction volume is lots.
                    "previous_volume_shares": float(prev["volume"]),
                    "signal_close": float(today["close"]),
                    "limit_price": limit_price,
                })
    if len(set(board_dates.values())) != 1:
        raise RuntimeError(f"Main-board latest daily dates differ: {board_dates}")
    return pool, board_dates




def latest_prior_main_board_daily_dates(trade_date: str) -> dict[str, str]:
    """Read only date columns to identify the prior session; never rebuild its pool."""
    board_dates = {}
    for board in BOARDS:
        daily_dir = DATA_ROOT / "boards" / board / "daily"
        files = sorted(daily_dir.glob("*.csv"))
        if not files:
            raise RuntimeError(f"No daily history files for {board}")
        frames = []
        for path in files:
            frame = pd.read_csv(path, usecols=["date"])
            frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
            frames.append(frame)
        history = pd.concat(frames, ignore_index=True).dropna(subset=["date"])
        history = history[history["date"] < pd.Timestamp(trade_date)]
        if history.empty:
            raise RuntimeError(f"No prior-session daily date for {board} before {trade_date}")
        board_dates[board] = history["date"].max().strftime("%Y-%m-%d")
    if len(set(board_dates.values())) != 1:
        raise RuntimeError(f"Main-board latest daily dates differ: {board_dates}")
    return board_dates



def build_prior_limit_up_pool_snapshot(signal_date: str):
    """Freeze the main-board closing-limit-up pool after the 15:30 daily collection."""
    signal_day = datetime.strptime(signal_date, "%Y-%m-%d").date()
    next_calendar_day = (signal_day + timedelta(days=1)).isoformat()
    pool, board_dates = load_prior_limit_up_pool(next_calendar_day)
    if set(board_dates.values()) != {signal_date}:
        raise RuntimeError(
            f"15:30 pool build requires both main boards' latest daily bars to be "
            f"{signal_date}; got {board_dates}"
        )
    for row in pool:
        row["trade_date"] = signal_date
        row["signal_date"] = signal_date
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pool_path = OUT_DIR / f"{signal_date}_pool.csv"
    columns = [
        "trade_date", "signal_date", "board", "code", "full_code", "name",
        "previous_close", "previous_volume_shares", "signal_close", "limit_price",
    ]
    new_pool = pd.DataFrame(pool, columns=columns).sort_values(
        ["board", "code"], kind="stable"
    ).reset_index(drop=True)
    if pool_path.exists():
        existing_pool = pd.read_csv(
            pool_path, dtype={"code": str}, encoding="utf-8-sig"
        ).sort_values(["board", "code"], kind="stable").reset_index(drop=True)
        if not existing_pool.equals(new_pool):
            raise FileExistsError(
                f"Immutable 15:30 auction pool already exists with different content: {pool_path}"
            )
        status = "ALREADY_EXISTS"
    else:
        new_pool.to_csv(pool_path, index=False, encoding="utf-8-sig")
        status = "PASS"
    return {
        "signal_date": signal_date,
        "pool_count": len(pool),
        "main_board_daily_dates": board_dates,
        "pool_file": str(pool_path.relative_to(DATA_ROOT)),
        "status": status,
    }



