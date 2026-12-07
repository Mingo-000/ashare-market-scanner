"""Read-only Tencent Cloud Runner and asset-footprint audit."""
from __future__ import annotations
import glob, json, os, shutil, subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from ashare.storage.paths import cloud_asset_root, diagnostics_root

BJ = timezone(timedelta(hours=8))


def directory_usage(path: Path) -> dict[str, int | str | bool]:
    path = Path(path)
    if not path.exists():
        return {"path": str(path), "exists": False, "files": 0, "bytes": 0}
    files = size = 0
    for base, dirs, names in os.walk(path, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(base) / name).is_symlink()]
        for name in names:
            item = Path(base) / name
            try:
                if item.is_file() and not item.is_symlink():
                    files += 1
                    size += item.stat().st_size
            except OSError:
                continue
    return {"path": str(path), "exists": True, "files": files, "bytes": size}


def _run(command: list[str], timeout: int = 12) -> dict[str, object]:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
        return {"returncode": result.returncode, "stdout": result.stdout.strip(),
                "stderr": result.stderr.strip()[:1000]}
    except Exception as exc:
        return {"returncode": -1, "stdout": "", "stderr": str(exc)[:1000]}


def _runner_registration(root: Path) -> dict[str, object]:
    details = {}
    config = root / ".runner"
    if config.is_file():
        try:
            raw = json.loads(config.read_text(encoding="utf-8-sig"))
            details = {key: raw.get(key) for key in ("agentName", "workFolder", "serverUrl", "labels") if raw.get(key) is not None}
        except Exception as exc:
            details = {"config_read_error": str(exc)[:300]}
    labels_file = root / "labels"
    if labels_file.is_file():
        try:
            details["labels"] = [line.strip() for line in labels_file.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        except Exception as exc:
            details["labels_read_error"] = str(exc)[:300]
    return details


def _inspect_snapshot(item: Path) -> dict[str, object]:
    usage = directory_usage(item)
    pack_files = list(item.rglob("*.pack"))
    pack_bytes = 0
    for pack in pack_files:
        try:
            pack_bytes += pack.stat().st_size
        except OSError:
            pass
    git_roots = []
    if (item / ".git").is_dir():
        git_roots.append(item)
    if (item / "repo" / ".git").is_dir():
        git_roots.append(item / "repo")
    git_details = []
    root_candidate_bytes = 0
    for git_root in git_roots:
        head = _run(["git", "-C", str(git_root), "rev-parse", "HEAD"], timeout=8)
        status = _run(["git", "-C", str(git_root), "status", "--porcelain", "--untracked-files=no"], timeout=12)
        head_sha = str(head.get("stdout", "")).strip()
        tracked_changes = len([line for line in str(status.get("stdout", "")).splitlines() if line.strip()])
        git_dir_usage = directory_usage(git_root / ".git")
        has_runner_entry = (git_root / "ashare" / "orchestration" / "runner.py").is_file()
        verified_root_candidate = (
            git_root == item and head.get("returncode") == 0
            and head_sha == item.name and status.get("returncode") == 0
            and tracked_changes == 0 and has_runner_entry
        )
        if verified_root_candidate:
            root_candidate_bytes += int(git_dir_usage["bytes"])
        git_details.append({
            "repo_path": str(git_root.relative_to(item)) or ".",
            "head_sha": head_sha,
            "head_matches_snapshot_name": head_sha == item.name,
            "tracked_changes": tracked_changes,
            "status_check_returncode": status.get("returncode"),
            "contains_runner_entrypoint": has_runner_entry,
            "git_metadata_bytes": git_dir_usage["bytes"],
            "verified_root_metadata_candidate": verified_root_candidate,
        })
    marker = item / ".source_sha"
    source_sha = marker.read_text(encoding="utf-8-sig").strip() if marker.is_file() else ""
    return {
        "name": item.name, "bytes": usage["bytes"], "files": usage["files"],
        "has_git_metadata": bool(git_roots), "pack_file_count": len(pack_files),
        "pack_bytes": pack_bytes, "source_sha": source_sha,
        "git_repositories": git_details,
        "verified_root_git_metadata_candidate_bytes": root_candidate_bytes,
    }


def _code_snapshot_inventory(code_root: Path) -> dict[str, object]:
    if not code_root.is_dir():
        return {"exists": False, "snapshot_directories": 0, "with_git_metadata": 0,
                "pack_file_count": 0, "pack_bytes": 0, "source_sha_markers": 0,
                "verified_root_git_snapshots": 0, "potential_metadata_bytes": 0, "largest": []}
    snapshots = [item for item in code_root.iterdir()
                 if item.is_dir() and not item.name.startswith(".stage-")]
    rows = []
    for item in snapshots:
        rows.append(_inspect_snapshot(item))
    rows.sort(key=lambda row: int(row["bytes"]), reverse=True)
    return {
        "exists": True,
        "snapshot_directories": len(snapshots),
        "with_git_metadata": sum(bool(row["has_git_metadata"]) for row in rows),
        "pack_file_count": sum(int(row["pack_file_count"]) for row in rows),
        "pack_bytes": sum(int(row["pack_bytes"]) for row in rows),
        "source_sha_markers": sum(bool(row["source_sha"]) for row in rows),
        "verified_root_git_snapshots": sum(
            any(bool(repo.get("verified_root_metadata_candidate")) for repo in row["git_repositories"])
            for row in rows
        ),
        "potential_metadata_bytes": sum(int(row["verified_root_git_metadata_candidate_bytes"]) for row in rows),
        "largest": rows[:12],
    }

def collect_audit() -> dict[str, object]:
    root = cloud_asset_root()
    disk = shutil.disk_usage("/")
    services_raw = _run(["systemctl", "list-units", "--all", "--type=service", "--no-legend", "--no-pager"])
    names = []
    if services_raw["returncode"] == 0:
        for line in str(services_raw["stdout"]).splitlines():
            fields = line.split()
            if fields and "actions.runner" in fields[0]:
                names.append(fields[0])
    services = [{"name": name, "details": _run([
        "systemctl", "show", name, "--no-pager", "-p", "ActiveState",
        "-p", "SubState", "-p", "FragmentPath", "-p", "ExecStart"
    ])} for name in names]
    ps = _run(["ps", "-eo", "pid=,args="])
    processes = []
    if ps["returncode"] == 0:
        for line in str(ps["stdout"]).splitlines():
            if "Runner.Listener" in line or "Runner.Worker" in line:
                parts = line.strip().split(None, 1)
                processes.append({"pid": parts[0] if parts else "",
                                  "process": "Listener" if "Runner.Listener" in line else "Worker",
                                  "command": parts[1][:400] if len(parts) > 1 else ""})
    runner_roots = sorted(set(glob.glob("/opt/actions-runner*") + glob.glob("/home/*/actions-runner*")))
    runners = []
    for raw in runner_roots:
        path = Path(raw)
        if path.is_dir():
            runners.append({"root": str(path), "registration": _runner_registration(path),
                "total": directory_usage(path),
                "components": {n: directory_usage(path / n) for n in
                               ("_work", "_work/_tool", "_work/_temp", "_work/_actions", "_tool", "externals", "bin")}})
    assets = {rel: directory_usage(root / rel) for rel in (
        "current", "runtime/code", "runtime/results", "runtime/research",
        "runtime/diagnostics", "runtime/simulations", "runtime/cache", "runtime/tmp")}
    code_snapshots = _code_snapshot_inventory(root / "runtime" / "code")
    archives = []
    for item in root.glob("*.tar.gz"):
        try:
            archives.append({"name": item.name, "bytes": item.stat().st_size})
        except OSError:
            pass
    return {
        "created_at_beijing": datetime.now(BJ).isoformat(), "host": os.uname().nodename,
        "disk_root": {"total_bytes": disk.total, "used_bytes": disk.used, "free_bytes": disk.free,
                      "used_percent": round(disk.used / disk.total * 100, 2) if disk.total else None},
        "asset_root": {"path": str(root), "is_mount": root.is_mount(), "archives": archives, "directories": assets},
        "runner_services": {"systemctl_query": services_raw, "services": services},
        "runner_processes": processes, "runner_installations": runners, "code_snapshots": code_snapshots,
        "read_only": True, "deletions_performed": 0, "services_changed": 0,
    }


def main() -> int:
    report = collect_audit()
    run_id = os.getenv("ASHARE_RUN_ID") or os.getenv("GITHUB_RUN_ID") or "manual"
    out_dir = diagnostics_root(f"runner-storage-audit-{run_id}")
    output = out_dir / "runner-storage-audit.json"
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    service_summary = []
    for item in report["runner_services"]["services"]:
        props = {}
        for line in str(item["details"].get("stdout", "")).splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                if key in {"ActiveState", "SubState", "FragmentPath", "ExecStart"}:
                    props[key] = value
        service_summary.append({"name": item["name"], **props})
    runner_summary = []
    for item in report["runner_installations"]:
        runner_summary.append({
            "root": item["root"],
            "registration": item["registration"],
            "total_bytes": item["total"]["bytes"],
            "total_files": item["total"]["files"],
            "components": {name: {"bytes": value["bytes"], "files": value["files"]}
                           for name, value in item["components"].items()},
        })
    asset_summary = {
        name: {"bytes": value["bytes"], "files": value["files"], "exists": value["exists"]}
        for name, value in report["asset_root"]["directories"].items()
    }
    summary = {
        "report_path": str(output),
        "disk_root": report["disk_root"],
        "asset_root": report["asset_root"]["path"],
        "asset_root_is_mount": report["asset_root"]["is_mount"],
        "archives": report["asset_root"]["archives"],
        "runner_services": service_summary,
        "runner_processes": report["runner_processes"],
        "runner_installations": runner_summary,
        "code_snapshots": report["code_snapshots"],
        "asset_directories": asset_summary,
        "deletions_performed": 0,
        "services_changed": 0,
    }
    print("RUNNER_STORAGE_AUDIT=" + json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
