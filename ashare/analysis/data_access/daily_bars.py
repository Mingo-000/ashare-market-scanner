"""Read-only loaders for persisted daily bars and stock universes."""
from pathlib import Path
import pandas as pd
from ashare.storage.paths import data_root, universe_path

BOARD_IDS = ("main_sh", "main_sz", "chinext", "star")
REQUIRED = ("date", "code", "open", "high", "low", "close", "volume")

def _root(root):
    return Path(root) if root is not None else data_root()

def load_board_daily_bars(board, *, root=None, start_date=None, end_date=None):
    if board not in BOARD_IDS:
        raise ValueError(f"Unsupported board: {board!r}")
    folder = _root(root) / "boards" / board / "daily"
    files = sorted(folder.glob("*.csv")) if folder.is_dir() else []
    if not files:
        raise FileNotFoundError(f"No daily CSV files for {board}: {folder}")
    frames = []
    for path in files:
        frame = pd.read_csv(path, dtype={"code": str}, encoding="utf-8-sig")
        missing = set(REQUIRED) - set(frame.columns)
        if missing:
            raise ValueError(f"{path}: missing required columns {sorted(missing)}")
        frames.append(frame)
    data = pd.concat(frames, ignore_index=True)
    data["date"] = pd.to_datetime(data["date"], errors="coerce")
    for column in ("open", "high", "low", "close", "volume"):
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data["code"] = data["code"].astype(str).str.strip()
    data = data.dropna(subset=list(REQUIRED))
    data = data[data["code"] != ""]
    if start_date:
        data = data[data["date"] >= pd.Timestamp(start_date)]
    if end_date:
        data = data[data["date"] <= pd.Timestamp(end_date)]
    return data.sort_values(["code", "date"]).drop_duplicates(
        ["code", "date"], keep="last"
    ).reset_index(drop=True)

def load_daily_history_by_code(board, *, root=None, start_date=None, end_date=None):
    frame = load_board_daily_bars(
        board, root=root, start_date=start_date, end_date=end_date
    )
    return {
        str(code): rows.reset_index(drop=True)
        for code, rows in frame.groupby("code", sort=False)
    }

def load_board_universe(board, *, root=None):
    if board not in BOARD_IDS:
        raise ValueError(f"Unsupported board: {board!r}")
    path = universe_path(board) if root is None else Path(root) / "boards" / board / "universe.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Missing {board} universe: {path}")
    frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
    if not {"board", "code", "name"}.issubset(frame.columns):
        raise ValueError(f"{path}: universe schema missing board/code/name")
    return frame[frame["board"].eq(board)].drop_duplicates(
        "code", keep="last"
    ).reset_index(drop=True)

def load_four_board_daily_bars(*, root=None, start_date=None, end_date=None):
    return {
        board: load_board_daily_bars(
            board, root=root, start_date=start_date, end_date=end_date
        )
        for board in BOARD_IDS
    }


def list_board_daily_files(board, *, root=None) -> dict[str, Path]:
    """Return the existing per-session daily CSV files without reading or writing them."""
    if board not in BOARD_IDS:
        raise ValueError(f"Unsupported board: {board!r}")
    folder = _root(root) / "boards" / board / "daily"
    if not folder.is_dir():
        raise FileNotFoundError(f"Missing daily data folder for {board}: {folder}")
    files = sorted(folder.glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"No daily CSV files for {board}: {folder}")
    return {path.stem: path for path in files}
