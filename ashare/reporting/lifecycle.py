"""Report quality, provenance manifest and append-only GitHub archive support."""
from __future__ import annotations
import base64, csv, gzip, hashlib, json, os, re, urllib.error, urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence
from zoneinfo import ZoneInfo
BJ = ZoneInfo("Asia/Shanghai")
API = "https://api.github.com"

def save_email_draft(draft: Mapping[str, Any], output_dir: Path) -> dict[str, Any]:
    """Persist email body snapshots without recipients or credentials."""
    root = Path(output_dir)
    (root / "email_body.html").write_text(str(draft["html_text"]), encoding="utf-8")
    (root / "email_body.txt").write_text(str(draft["plain_text"]), encoding="utf-8")
    return dict(draft)

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""): digest.update(chunk)
    return digest.hexdigest()

def _csv_data_rows(path: Path) -> int:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    return 0 if len(rows) == 1 and ("message" in rows[0] or not any(rows[0].values())) else len(rows)

def validate_report(report_type: str, report: Mapping[str, Any], output_dir: Path,
                    required_files: Sequence[str]) -> dict[str, Any]:
    root, errors = Path(output_dir), []
    for name in required_files:
        path = root / name
        if not path.is_file():
            errors.append(f"missing_required_file:{name}")
            continue
        try:
            data = path.read_bytes()
            if path.suffix.lower() == ".json": json.loads(data.decode("utf-8"))
            elif path.suffix.lower() in {".md", ".html"}: data.decode("utf-8")
        except Exception as exc:
            errors.append(f"unreadable_or_invalid_file:{name}:{exc}")
    date = str(report.get("trade_date", ""))
    if report_type in {"intraday", "daily_1440", "daily_close", "auction", "opening_collection"} and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        errors.append("invalid_or_missing_trade_date")
    if report_type in {"replay", "optimization"} and not (
        isinstance(report.get("data_window"), list) and len(report["data_window"]) == 2
    ):
        errors.append("invalid_or_missing_data_window")

    if report_type in {"intraday", "daily_1440"}:
        if report.get("overall_status") not in {"PASS", "PARTIAL"}:
            errors.append(f"upstream_report_status_not_deliverable:{report.get('overall_status')}")
        market_status = (report.get("market_context") or {}).get("status")
        if market_status not in {"PASS", "AVAILABLE", "PARTIAL", "MISSING", "FAILED", "NOT_REQUESTED"}:
            errors.append(f"invalid_market_context_status:{market_status}")
        selected = report.get("selected_boards") or [b.get("board") for b in report.get("boards", [])]
        actual_boards = [b.get("board") for b in report.get("boards", [])]
        if set(actual_boards) != set(selected):
            errors.append("selected_board_manifest_mismatch")
        if not any(int(board.get("valid_target_bars", 0)) > 0 for board in report.get("boards", [])):
            errors.append("no_selected_board_has_valid_data")
        for board in report.get("boards", []):
            if board.get("status") not in {"PASS", "PARTIAL", "FAILED"}:
                errors.append(f"invalid_board_status:{board.get('board')}:{board.get('status')}")
        candidate_path = root / "候选股票名单.csv"
        all_path = root / "全市场逐股筛选结果.csv"
        if candidate_path.is_file():
            actual = _csv_data_rows(candidate_path)
            expected = sum(len(b.get("candidates", [])) for b in report.get("boards", []))
            if actual != expected: errors.append(f"candidate_csv_count_mismatch:{actual}!={expected}")
        if all_path.is_file():
            actual = _csv_data_rows(all_path)
            expected = int(report.get("csv_universe_rows", -1))
            if actual != expected: errors.append(f"all_market_csv_count_mismatch:{actual}!={expected}")
            expected_universe = sum(int(board.get("universe_count", 0)) for board in report.get("boards", []))
            if actual != expected_universe:
                errors.append(f"all_market_universe_count_mismatch:{actual}!={expected_universe}")
        chart_count = 0
        for board in report.get("boards", []):
            for candidate in board.get("candidates", []):
                chart = candidate.get("chart_file")
                if chart:
                    chart_count += 1
                    if not (root / chart).is_file():
                        errors.append(f"missing_candidate_chart:{board.get('board')}:{candidate.get('code')}:{chart}")
        if chart_count > 40:
            errors.append(f"chart_capacity_exceeded:{chart_count}>40")
        declared = int((report.get("chart_selection") or {}).get("generated_image_count", chart_count))
        if chart_count != declared:
            errors.append(f"chart_selection_count_mismatch:{chart_count}!={declared}")

    elif report_type == "daily_close":
        # Data collection quality is reported in the business report and must
        # not suppress a deliverable diagnostic email. This gate validates only
        # that status values are recognized; missing/partial inputs remain FAIL
        # in data_quality_status and failure_types.
        allowed_board_statuses = {"OK", "PARTIAL", "FAILED", "NOT_REQUESTED"}
        for board, item in report.get("board_status", {}).items():
            if item.get("status") not in allowed_board_statuses:
                errors.append(f"invalid_board_status:{board}:{item.get('status')}")
        allowed_market_statuses = {"PASS", "AVAILABLE", "PARTIAL", "MISSING", "FAILED", "NOT_REQUESTED"}
        market_status = (report.get("market_context") or {}).get("status")
        if market_status not in allowed_market_statuses:
            errors.append(f"invalid_market_context_status:{market_status}")
        checks = [
            ("沪深主板AB与收盘涨停交集.csv", int(report.get("candidate_count", -1)), "candidate"),
            ("close_candidates.csv", int(report.get("candidate_count", -1)), "close_pool"),
            ("limit_up_candidates.csv", int(report.get("limit_up_pool_count", -1)), "limit_up_pool"),
            ("沪深主板全市场逐股筛选结果.csv", int(report.get("main_board_universe_rows", -1)), "all_market"),
        ]
        for name, expected, label in checks:
            path = root / name
            if path.is_file():
                actual = _csv_data_rows(path)
                if actual != expected: errors.append(f"{label}_csv_count_mismatch:{actual}!={expected}")
        for candidate in report.get("candidates", []):
            chart = root / f"close_{candidate.get('board')}_{candidate.get('code')}.png"
            if not chart.is_file(): errors.append(f"missing_candidate_chart:{chart.name}")

    elif report_type == "auction":
        context = report.get("market_context") or {}
        allowed_context_statuses = {"PASS", "AVAILABLE", "PARTIAL", "MISSING", "FAILED", "NOT_REQUESTED"}
        if context.get("status") not in allowed_context_statuses:
            errors.append(f"invalid_market_context_status:{context.get('status')}")
        if context.get("input_completeness_status") not in {"AVAILABLE", "PARTIAL", "MISSING"}:
            errors.append(f"invalid_auction_input_status:{context.get('input_completeness_status')}")
        path = root / "auction_full_pool_analysis.csv"
        if path.is_file():
            actual = _csv_data_rows(path)
            expected = int(report.get("pool_count", -1))
            if actual != expected: errors.append(f"auction_pool_csv_count_mismatch:{actual}!={expected}")

    elif report_type == "opening_collection":
        if report.get("overall_status") not in {"PASS", "PARTIAL", "FAILED"}:
            errors.append("invalid_opening_collection_status")
        bars_path = root / "opening_bars.csv"
        failures_path = root / "failed_codes.csv"
        if bars_path.is_file() and _csv_data_rows(bars_path) != int(report.get("saved_bar_count", -1)):
            errors.append("opening_bars_csv_count_mismatch")
        if failures_path.is_file() and _csv_data_rows(failures_path) != int(report.get("failed_stock_count", -1)):
            errors.append("opening_failures_csv_count_mismatch")
        if int(report.get("complete_stock_count", 0)) + int(report.get("failed_stock_count", 0)) != int(report.get("pool_count", -1)):
            errors.append("opening_pool_accounting_mismatch")
        if int(report.get("saved_bar_count", 0)) != int(report.get("complete_stock_count", 0)) * 3:
            errors.append("opening_saved_bar_count_mismatch")
        analysis_path = root / "opening_0945_analysis.csv"
        if analysis_path.is_file() and _csv_data_rows(analysis_path) != int(report.get("analysis_count", -1)):
            errors.append("opening_analysis_csv_count_mismatch")

    artifacts = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.name != "manifest.json":
            artifacts.append({"path": path.relative_to(root).as_posix(),
                "size_bytes": path.stat().st_size, "sha256": _sha256(path)})
    return {"status": "PASS" if not errors else "FAIL", "report_type": report_type,
        "checked_at_bj": datetime.now(BJ).isoformat(timespec="seconds"), "errors": errors,
        "artifact_count": len(artifacts), "artifacts": artifacts}

def write_manifest(report_type: str, report: Mapping[str, Any], output_dir: Path,
                   quality: Mapping[str, Any], *, run_id: str | None = None,
                   code_sha: str | None = None, input_versions: Mapping[str, Any] | None = None) -> Path:
    root = Path(output_dir)
    run_id = str(run_id or os.getenv("ASHARE_RUN_ID") or f"local-{datetime.now(BJ).strftime('%Y%m%dT%H%M%S')}")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", run_id): raise ValueError("unsafe run_id")
    trade_date = str(report.get("trade_date") or ((report.get("data_window") or [None, None])[-1]) or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", trade_date): raise ValueError("unsafe trade_date")
    params = report.get("strategy_parameters")
    quality_status = quality.get("status")
    data_quality_failed = report_type in {"daily_close", "auction", "intraday", "opening_collection"} and report.get("data_quality_status") == "FAIL"
    manifest_status = (
        "DIAGNOSTIC_NOT_FORMAL"
        if quality_status != "PASS" or data_quality_failed
        else ("TEST" if report_type == "test" else "FORMAL")
    )
    manifest = {"schema_version": "report_manifest_v1", "report_type": report_type,
        "status": manifest_status,
        "trade_date": report.get("trade_date") or ((report.get("data_window") or [None, None])[-1]), "data_window": report.get("data_window"),
        "decision_time": report.get("decision_time") or report.get("target_bar_end_time") or report.get("target_interval"),
        "notification_status": report.get("email_status") or report.get("notification_status"), "generated_at_bj": datetime.now(BJ).isoformat(timespec="seconds"),
        "run_id": run_id, "code_sha": code_sha or os.getenv("ASHARE_CODE_SHA") or (Path(__file__).resolve().parents[2].name if re.fullmatch(r"[0-9a-f]{40}", Path(__file__).resolve().parents[2].name) else os.getenv("GITHUB_SHA")),
        "input_versions": dict(input_versions or {"data_version": report.get("data_version"),
            "snapshot_version": report.get("snapshot_version") or (report.get("market_context") or {}).get("snapshot_version"), "source": report.get("data_source")}),
        "strategy_version": report.get("strategy_version"), "parameter_version": report.get("parameter_version"),
        "strategy_parameters_sha256": hashlib.sha256(json.dumps(params, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest() if params is not None else None,
        "quality": dict(quality), "files": quality.get("artifacts", []),
        "archive": {"branch": "reports", "commit_sha": None, "path": None, "status": "PENDING"}}
    path = root / "manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path

def record_archive_status(output_dir: Path, status: str, error: str | None = None,
                          details: Mapping[str, Any] | None = None) -> None:
    path = Path(output_dir) / "manifest.json"
    if not path.is_file(): return
    manifest = json.loads(path.read_text(encoding="utf-8"))
    archive = dict(manifest.get("archive") or {})
    archive.update({"branch": "reports", "status": status})
    if details:
        archive.update({key: value for key, value in details.items()
                        if key not in {"status", "error"} and value is not None})
    if error: archive["error"] = str(error)[:1000]
    manifest["archive"] = archive
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def finalize_report(report_type: str, report: Mapping[str, Any], output_dir: Path,
                    required_files: Sequence[str]) -> dict[str, Any]:
    quality = validate_report(report_type, report, output_dir, required_files)
    write_manifest(report_type, report, output_dir, quality)
    return quality

def _api(token: str, method: str, path: str, payload: Mapping[str, Any] | None = None) -> dict[str, Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(API + path, data=body, method=method, headers={
        "Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json", "User-Agent": "ashare-report-archive"})
    try:
        with urllib.request.urlopen(req, timeout=120) as response: raw = response.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"GitHub archive API failed: HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')}") from exc
    return json.loads(raw.decode("utf-8")) if raw else {}


ARCHIVE_COMPRESS_THRESHOLD_BYTES = 8 * 1024 * 1024


def _select_archive_files(report_type: str, root: Path) -> tuple[list[Path], list[str]]:
    all_files = sorted(p for p in Path(root).rglob("*") if p.is_file())
    excluded = [
        p.relative_to(root).as_posix() for p in all_files
        if report_type in {"intraday", "daily_1440"} and p.relative_to(root).parts[0] == "charts"
    ]
    selected = [
        p for p in all_files
        if not (report_type in {"intraday", "daily_1440"} and p.relative_to(root).parts[0] == "charts")
    ]
    return selected, excluded


def _archive_payload(path: Path, relative_path: str) -> tuple[str, bytes, dict[str, Any] | None]:
    """Return an archive-only gzip representation when it materially reduces size."""
    raw = path.read_bytes()
    if path.name == "manifest.json" or len(raw) < ARCHIVE_COMPRESS_THRESHOLD_BYTES:
        return relative_path, raw, None
    compressed = gzip.compress(raw, compresslevel=6, mtime=0)
    if len(compressed) >= int(len(raw) * 0.9):
        return relative_path, raw, None
    archived_path = relative_path + ".gz"
    metadata = {
        "original_path": relative_path,
        "archived_path": archived_path,
        "encoding": "gzip",
        "original_size_bytes": len(raw),
        "compressed_size_bytes": len(compressed),
        "original_sha256": hashlib.sha256(raw).hexdigest(),
        "compressed_sha256": hashlib.sha256(compressed).hexdigest(),
    }
    return archived_path, compressed, metadata

def archive_report(report_type: str, trade_date: str, run_id: str, report_dir: Path, *,
                   experiment_id: str | None = None, token: str | None = None,
                   repository: str = "Mingo-000/ashare-market-scanner") -> dict[str, Any]:
    root = Path(report_dir); manifest_path = root / "manifest.json"
    if not manifest_path.is_file(): raise FileNotFoundError("manifest.json is required")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("quality", {}).get("status") != "PASS":
        manifest["archive"] = {"branch": "reports", "commit_sha": None, "path": None,
                               "status": "BLOCKED_QUALITY_FAILED"}
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"status": "BLOCKED_QUALITY_FAILED"}
    token = token or os.getenv("ASHARE_GITHUB_ARCHIVE_TOKEN") or os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
    if not token:
        manifest["archive"] = {"branch": "reports", "commit_sha": None, "path": None,
                               "status": "BLOCKED_MISSING_WRITE_TOKEN"}
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"status": "BLOCKED_MISSING_WRITE_TOKEN"}
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", run_id): raise ValueError("unsafe run_id")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", trade_date): raise ValueError("unsafe trade_date")
    year = trade_date[:4]
    if report_type == "intraday" and os.getenv("ASHARE_REPORT_ARCHIVE_MODE", "production").strip().lower() == "test": relative = f"test/intraday/{year}/{trade_date}/{run_id}"
    elif report_type == "intraday": relative = f"daily/{year}/{trade_date}/intraday/{run_id}"
    elif report_type == "daily_1440" and os.getenv("ASHARE_REPORT_ARCHIVE_MODE", "production").strip().lower() == "test": relative = f"test/daily_1440/{year}/{trade_date}/{run_id}"
    elif report_type == "daily_1440": relative = f"daily/{year}/{trade_date}/1440/{run_id}"
    elif report_type == "daily_close": relative = f"daily/{year}/{trade_date}/1530/{run_id}"
    elif report_type == "auction": relative = f"auction/{year}/{trade_date}/0926/{run_id}"
    elif report_type == "opening_collection": relative = f"daily/{year}/{trade_date}/0945/{run_id}"
    elif report_type in {"replay", "optimization"}:
        if not experiment_id or not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", experiment_id): raise ValueError("safe experiment_id is required")
        relative = f"research/{report_type}/{experiment_id}/{run_id}"
    else: relative = f"test/{run_id}"
    files, excluded_chart_files = _select_archive_files(report_type, root)
    if not files: raise RuntimeError("empty report directory after archive exclusions")
    archive_manifest = dict(manifest)
    archive_manifest["files"] = [
        item for item in manifest.get("files", [])
        if not (report_type in {"intraday", "daily_1440"} and str(item.get("path", "")).startswith("charts/"))
    ]
    prefix = f"{relative}/"
    try:
        _api(token, "GET", f"/repos/{repository}/contents/{prefix.rstrip('/')}?ref=reports")
    except RuntimeError as exc:
        if "HTTP 404" not in str(exc): raise
    else:
        try:
            remote_manifest_payload = _api(
                token, "GET", f"/repos/{repository}/contents/{prefix}manifest.json?ref=reports")
            remote_manifest = json.loads(base64.b64decode(remote_manifest_payload["content"]).decode("utf-8"))
        except Exception as exc:
            raise FileExistsError(f"archive path already exists but its receipt cannot be verified: {relative}") from exc
        local_hashes = {item.get("path"): item.get("sha256") for item in archive_manifest.get("files", [])}
        remote_hashes = {item.get("path"): item.get("sha256") for item in remote_manifest.get("files", [])}
        remote_archive = remote_manifest.get("archive") or {}
        if (remote_manifest.get("run_id") == run_id
                and remote_archive.get("status") == "ARCHIVED"
                and local_hashes == remote_hashes):
            return {"status": "ARCHIVED", "branch": "reports",
                    "commit_sha": remote_archive.get("commit_sha"), "receipt_commit_sha": None,
                    "path": relative, "idempotent_recovery": True}
        raise FileExistsError(f"archive path already exists with a different or incomplete receipt: {relative}")
    ref = _api(token, "GET", f"/repos/{repository}/git/ref/heads/reports")
    parent = ref["object"]["sha"]
    base = _api(token, "GET", f"/repos/{repository}/git/commits/{parent}")
    entries = []
    compressed_files = []
    for path in files:
        local_relative = path.relative_to(root).as_posix()
        archived_relative, payload, compression = _archive_payload(path, local_relative)
        blob = _api(token, "POST", f"/repos/{repository}/git/blobs", {
            "content": base64.b64encode(payload).decode("ascii"), "encoding": "base64"})
        entries.append({"path": prefix + archived_relative,
                        "mode": "100644", "type": "blob", "sha": blob["sha"]})
        if compression:
            compressed_files.append(compression)
    tree = _api(token, "POST", f"/repos/{repository}/git/trees", {
        "base_tree": base["tree"]["sha"], "tree": entries})
    content_commit = _api(token, "POST", f"/repos/{repository}/git/commits", {
        "message": f"Archive {report_type} report {trade_date} run {run_id}",
        "tree": tree["sha"], "parents": [parent]})
    archive_manifest["archive"] = {"branch": "reports", "commit_sha": content_commit["sha"],
                           "path": relative, "status": "ARCHIVED",
                           "compressed_files": compressed_files,
                           "excluded_chart_files": excluded_chart_files}
    manifest_blob = _api(token, "POST", f"/repos/{repository}/git/blobs", {
        "content": base64.b64encode((json.dumps(archive_manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")).decode("ascii"),
        "encoding": "base64"})
    content_data = _api(token, "GET", f"/repos/{repository}/git/commits/{content_commit['sha']}")
    manifest_tree = _api(token, "POST", f"/repos/{repository}/git/trees", {
        "base_tree": content_data["tree"]["sha"],
        "tree": [{"path": prefix + "manifest.json", "mode": "100644", "type": "blob", "sha": manifest_blob["sha"]}]})
    receipt_commit = _api(token, "POST", f"/repos/{repository}/git/commits", {
        "message": f"Record archive receipt for {report_type} {trade_date} run {run_id}",
        "tree": manifest_tree["sha"], "parents": [content_commit["sha"]]})
    try:
        _api(token, "PATCH", f"/repos/{repository}/git/refs/heads/reports",
             {"sha": receipt_commit["sha"], "force": False})
    except Exception:
        # A timeout may occur after GitHub accepted the ref update. Verify before
        # reporting failure or allowing a duplicate archive attempt.
        latest_ref = _api(token, "GET", f"/repos/{repository}/git/ref/heads/reports")
        if latest_ref.get("object", {}).get("sha") != receipt_commit["sha"]:
            raise
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"status": "ARCHIVED", "branch": "reports", "commit_sha": content_commit["sha"], "receipt_commit_sha": receipt_commit["sha"], "path": relative}
