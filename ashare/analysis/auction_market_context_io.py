"""Read point-in-time market-context inputs from canonical cloud data files."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from collections import defaultdict

from ashare.storage.paths import data_root
from ashare.analysis.auction_market_context import build_auction_market_context


def _read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def _valid_decision(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("decision_at must be timezone-aware")
    return parsed


def _read_snapshot_candidate(path: Path, decision: datetime):
    rows = _read_csv(path)
    if not rows:
        return None
    stamps = []
    for row in rows:
        try:
            stamp = datetime.fromisoformat(str(row.get("collected_at", "")).replace("Z", "+00:00"))
        except ValueError:
            return None
        if stamp.tzinfo is None or stamp > decision:
            return None
        stamps.append(stamp)
    return max(stamps), rows


def _latest_snapshot_pair(sector_root: Path, signal_date: str, decision: datetime):
    master_folder = sector_root
    member_folder = sector_root / "members"
    master_prefix = f"sector_master_snapshot_{signal_date}_"
    member_prefix = f"current_{signal_date}_"
    master_files = list(master_folder.glob(master_prefix + "*.csv"))
    member_files = {
        path.name[len(member_prefix):-4]: path
        for path in member_folder.glob(member_prefix + "*.csv")
    }
    candidates = []
    for master_path in master_files:
        token = master_path.name[len(master_prefix):-4]
        master_data = _read_snapshot_candidate(master_path, decision)
        if master_data is None:
            continue
        member_path = member_files.get(token)
        if member_path is None:
            continue
        member_data = _read_snapshot_candidate(member_path, decision)
        if member_data is None or not member_data[1]:
            continue
        member_rows = member_data[1]
        candidates.append((max(master_data[0], member_data[0]), token, master_data[1], member_rows))
    if not candidates:
        return [], []
    candidates.sort(key=lambda item: (item[0], item[1]))
    _stamp, _token, master_rows, member_rows = candidates[-1]
    return master_rows, member_rows


def _authoritative_trade_dates(root: Path, signal_date: str, decision: datetime, count: int = 6) -> list[str]:
    """Load matching BaoStock calendar snapshots; never infer sessions from bar files."""
    selected = {}
    for board in ("main_sh", "main_sz", "chinext", "star"):
        folder = root / "boards" / board / "calendar"
        candidates = []
        if folder.is_dir():
            for path in folder.glob("collection_*.csv"):
                rows = _read_csv(path)
                if not rows:
                    continue
                stamps = []
                dates = []
                valid = True
                for row in rows:
                    if row.get("board") != board or row.get("source") != "baostock_trade_calendar":
                        valid = False
                        break
                    try:
                        stamp = datetime.fromisoformat(str(row.get("available_at", "")).replace("Z", "+00:00"))
                    except ValueError:
                        valid = False
                        break
                    if stamp.tzinfo is None or stamp > decision:
                        valid = False
                        break
                    day = str(row.get("trade_date", "")).strip()
                    try:
                        datetime.strptime(day, "%Y-%m-%d")
                    except ValueError:
                        valid = False
                        break
                    stamps.append(stamp)
                    dates.append(day)
                if not valid or not dates or dates != sorted(set(dates)) or len(set(stamps)) != 1:
                    continue
                candidates.append((stamps[0], path.name, dates))
        if not candidates:
            raise ValueError(f"Missing valid point-in-time BaoStock calendar manifest for {board}")
        candidates.sort(key=lambda item: (item[0], item[1]))
        selected[board] = candidates[-1][2]

    calendars = {tuple(value) for value in selected.values()}
    if len(calendars) != 1:
        raise ValueError("Four-board BaoStock calendar manifests do not match")
    dates = [day for day in next(iter(calendars)) if day <= signal_date]
    if not dates or dates[-1] != signal_date:
        raise ValueError("signal_date is absent from the authoritative BaoStock trading calendar")
    return dates[-count:]


def _latest_sector_rows(folder: Path, trade_date: str, decision: datetime) -> list[dict]:
    candidates = []
    canonical = folder / f"{trade_date}.csv"
    if canonical.is_file():
        candidates.append(canonical)
    candidates.extend(folder.glob(f"{trade_date}_partial_*.csv"))
    latest = {}
    for path in candidates:
        for row in _read_csv(path):
            if str(row.get("trade_date", "")) != trade_date:
                continue
            try:
                stamp = datetime.fromisoformat(str(row.get("collected_at", "")).replace("Z", "+00:00"))
            except ValueError:
                continue
            if stamp.tzinfo is None or stamp > decision:
                continue
            key = (str(row.get("sector_type", "")), str(row.get("sector_code", "")))
            if not all(key):
                continue
            previous = latest.get(key)
            if previous is None or (stamp, path.name) > (previous[0], previous[1]):
                latest[key] = (stamp, path.name, row)
    return [item[2] for item in sorted(latest.values(), key=lambda item: (item[2].get("sector_type", ""), item[2].get("sector_code", "")))]


def _last_date_files(folder: Path, signal_date: str, count: int = 6) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(
        (path for path in folder.glob("*.csv")
         if len(path.stem) == 10 and path.stem <= signal_date),
        key=lambda path: path.stem,
    )[-count:]


def load_auction_market_context(
    signal_date: str,
    stock_codes,
    *,
    decision_at: str,
    data_dir: Path | str | None = None,
) -> list[dict]:
    """Load only rows whose recorded availability is no later than the decision.

    Stock bars without a matching append-only availability manifest are excluded.
    Historical backfills therefore cannot be misrepresented as data available at
    an earlier simulated auction decision.
    """
    stock_codes = list(stock_codes)
    decision = _valid_decision(decision_at)
    if decision.strftime("%H:%M") < "09:26" or decision.date().isoformat() <= signal_date:
        raise ValueError("decision_at must be after the signal date and not before 09:26")

    root = Path(data_dir) if data_dir is not None else data_root()
    expected_trade_dates = _authoritative_trade_dates(root, signal_date, decision)
    if not expected_trade_dates or expected_trade_dates[-1] != signal_date:
        raise ValueError(
            "signal_date must exist in the common four-board daily calendar; "
            "refusing non-consecutive market-context calculations"
        )
    sector_root = root / "market_context" / "eastmoney_sectors"
    sector_daily_rows = []
    for day in expected_trade_dates:
        sector_daily_rows.extend(
            _latest_sector_rows(sector_root / "daily", day, decision)
        )
    flow_rows = _latest_sector_rows(
        sector_root / "capital_flow", signal_date, decision,
    )
    sector_master_rows, membership_rows = _latest_snapshot_pair(
        sector_root, signal_date, decision,
    )


    wanted = {str(code).strip().split(".")[0].zfill(6) for code in stock_codes}
    member_codes = {
        str(row.get("stock_code", "")).strip().split(".")[0].zfill(6)
        for row in membership_rows
        if row.get("stock_code") is not None
        and str(row.get("stock_code", "")).strip()
        and str(row.get("stock_code", "")).strip().lower() not in {"none", "nan"}
    }
    all_codes = wanted | member_codes
    stock_daily_context = {}
    board_for_code = {
        code: (
            "main_sh" if code.startswith("60") else
            "main_sz" if code.startswith("00") else
            "star" if code.startswith("68") else
            "chinext" if code.startswith("30") else None
        )
        for code in all_codes
    }
    for board in ("main_sh", "main_sz", "star", "chinext"):
        codes = {code for code, item_board in board_for_code.items() if item_board == board}
        if not codes:
            continue
        daily_folder = root / "boards" / board / "daily"
        daily_files = [
            daily_folder / f"{day}.csv" for day in expected_trade_dates
            if (daily_folder / f"{day}.csv").is_file()
        ]
        dates = set(expected_trade_dates)
        bars_by_code = defaultdict(list)
        for path in daily_files:
            for row in _read_csv(path):
                code = str(row.get("code", "")).strip().split(".")[0].zfill(6)
                if code in codes and row.get("date") == path.stem:
                    bars_by_code[code].append(row)

        availability_by_key = defaultdict(list)
        availability_folder = root / "boards" / board / "availability"
        if availability_folder.is_dir():
            for path in availability_folder.glob("*.csv"):
                for row in _read_csv(path):
                    code = str(row.get("code", "")).strip().split(".")[0].zfill(6)
                    trade_date = str(row.get("trade_date", "")).strip()
                    if code not in codes or trade_date not in dates:
                        continue
                    try:
                        available = datetime.fromisoformat(
                            str(row.get("available_at", "")).replace("Z", "+00:00")
                        )
                    except ValueError:
                        continue
                    if available.tzinfo is None or available > decision:
                        continue
                    availability_by_key[(code, trade_date)].append(available)

        for code in codes:
            valid_rows = []
            valid_times = []
            for row in bars_by_code.get(code, []):
                key = (code, str(row.get("date", "")))
                times = availability_by_key.get(key, [])
                if not times:
                    continue
                valid_rows.append(row)
                valid_times.append(max(times))
            if valid_rows and valid_times:
                stock_daily_context[code] = {
                    "rows": sorted(valid_rows, key=lambda row: row["date"]),
                    "available_at": max(valid_times).isoformat(),
                }

    return build_auction_market_context(
        signal_date=signal_date,
        stock_codes=stock_codes,
        sector_daily_rows=sector_daily_rows,
        membership_rows=membership_rows,
        sector_flow_rows=flow_rows,
        stock_daily_context=stock_daily_context,
        sector_master_rows=sector_master_rows,
        expected_trade_dates=expected_trade_dates,
        decision_at=decision_at,
    )
