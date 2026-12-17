"""Read-only Tencent Cloud Runner and code-snapshot inode audit."""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ashare.storage.paths import cloud_asset_root, diagnostics_root

BJ = timezone(timedelta(hours=8))
SNAPSHOT_ENTRY = Path("ashare/orchestration/runner.py")


def _stat_record(path: Path) -> dict[str, int | str | bool]:
    try:
        st = path.stat(follow_symlinks=False)
        return {
            "st_dev": int(st.st_dev), "st_ino": int(st.st_ino),
            "st_nlink": int(st.st_nlink), "st_size": int(st.st_size),
            "st_blocks": int(getattr(st, "st_blocks", 0)),
            "allocated_bytes": int(getattr(st, "st_blocks", 0)) * 512,
            "is_symlink": path.is_symlink(),
        }
    except OSError as exc:
        return {"stat_error": str(exc)[:300]}


def directory_usage(path: Path) -> dict[str, int | str | bool]:
    path = Path(path)
    if not path.exists():
        return {"path": str(path), "exists": False, "files": 0, "bytes": 0,
                "allocated_bytes": 0}
    files = size = allocated = 0
    for base, dirs, names in os.walk(path, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(base) / name).is_symlink()]
        for name in names:
            item = Path(base) / name
            try:
                st = item.stat(follow_symlinks=False)
                if not item.is_symlink() and item.is_file():
                    files += 1
                    size += st.st_size
                    allocated += int(getattr(st, "st_blocks", 0)) * 512
            except OSError:
                continue
    return {"path": str(path), "exists": True, "files": files, "bytes": size,
            "allocated_bytes": allocated}


def _run(command: list[str], timeout: int = 12) -> dict[str, object]:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        )
        return {"returncode": result.returncode, "stdout": result.stdout.strip(),
                "stderr": result.stderr.strip()[:1000]}
    except Exception as exc:
        return {"returncode": -1, "stdout": "", "stderr": str(exc)[:1000]}


def _runner_registration(root: Path) -> dict[str, object]:
    details: dict[str, object] = {}
    config = root / ".runner"
    if config.is_file():
        try:
            raw = json.loads(config.read_text(encoding="utf-8-sig"))
            details = {key: raw.get(key) for key in ("agentName", "workFolder", "labels")
                       if raw.get(key) is not None}
        except Exception as exc:
            details = {"config_read_error": str(exc)[:300]}
    labels_file = root / "labels"
    if labels_file.is_file():
        try:
            details["labels"] = [line.strip() for line in
                                 labels_file.read_text(encoding="utf-8-sig").splitlines()
                                 if line.strip()]
        except Exception as exc:
            details["labels_read_error"] = str(exc)[:300]
    return details


def _inspect_snapshot(item: Path) -> dict[str, object]:
    usage = directory_usage(item)
    git_roots = []
    if (item / ".git").is_dir():
        git_roots.append(item)
    if (item / "repo" / ".git").is_dir():
        git_roots.append(item / "repo")
    git_details = []
    root_candidate_bytes = 0
    for git_root in git_roots:
        head = _run(["git", "-C", str(git_root), "rev-parse", "HEAD"], timeout=8)
        status = _run(["git", "-C", str(git_root), "status", "--porcelain",
                       "--untracked-files=no"], timeout=12)
        head_sha = str(head.get("stdout", "")).strip()
        changes = len([line for line in str(status.get("stdout", "")).splitlines()
                       if line.strip()])
        git_usage = directory_usage(git_root / ".git")
        has_entry = (git_root / SNAPSHOT_ENTRY).is_file()
        candidate = (
            git_root == item and head.get("returncode") == 0 and head_sha == item.name
            and status.get("returncode") == 0 and changes == 0 and has_entry
        )
        if candidate:
            root_candidate_bytes += int(git_usage["bytes"])
        git_details.append({
            "repo_path": str(git_root.relative_to(item)) or ".",
            "head_sha": head_sha, "head_matches_snapshot_name": head_sha == item.name,
            "tracked_changes": changes, "status_check_returncode": status.get("returncode"),
            "contains_runner_entrypoint": has_entry,
            "git_metadata_bytes": git_usage["bytes"],
            "git_metadata_allocated_bytes": git_usage["allocated_bytes"],
            "verified_root_metadata_candidate": candidate,
        })
    marker = item / ".source_sha"
    try:
        source_sha = marker.read_text(encoding="utf-8-sig").strip() if marker.is_file() else ""
    except OSError:
        source_sha = ""
    return {
        "name": item.name, "path": str(item), "bytes": usage["bytes"],
        "allocated_bytes": usage["allocated_bytes"], "files": usage["files"],
        "directory_stat": _stat_record(item),
        "has_git_metadata": bool(git_roots),
        "git_repositories": git_details, "source_sha": source_sha,
        "verified_root_git_metadata_candidate_bytes": root_candidate_bytes,
    }


def _candidate_metadata_files(rows: list[dict[str, object]]) -> tuple[dict[tuple[int, int], dict], dict[str, list]]:
    inode_records: dict[tuple[int, int], dict] = {}
    candidate_paths: dict[str, list] = defaultdict(list)
    for row in rows:
        if int(row.get("verified_root_git_metadata_candidate_bytes", 0)) <= 0:
            continue
        root = Path(str(row["path"])) / ".git"
        for base, dirs, names in os.walk(root, followlinks=False):
            dirs[:] = [n for n in dirs if not (Path(base) / n).is_symlink()]
            for name in names:
                path = Path(base) / name
                try:
                    st = path.stat(follow_symlinks=False)
                    if path.is_symlink() or not path.is_file():
                        continue
                    key = (int(st.st_dev), int(st.st_ino))
                    rec = inode_records.setdefault(key, {
                        "st_dev": key[0], "st_ino": key[1], "st_nlink": int(st.st_nlink),
                        "st_size": int(st.st_size),
                        "allocated_bytes": int(getattr(st, "st_blocks", 0)) * 512,
                        "candidate_paths": [],
                    })
                    rec["candidate_paths"].append(str(path))
                    candidate_paths[row["name"]].append(key)
                except OSError:
                    continue
    return inode_records, candidate_paths


def _locate_inode_links(asset_root: Path, inode_records: dict[tuple[int, int], dict]) -> None:
    wanted = set(inode_records)
    if not wanted:
        return
    for base, dirs, names in os.walk(asset_root, followlinks=False):
        dirs[:] = [n for n in dirs if not (Path(base) / n).is_symlink()]
        for name in names:
            path = Path(base) / name
            try:
                if path.is_symlink():
                    continue
                st = path.stat(follow_symlinks=False)
                key = (int(st.st_dev), int(st.st_ino))
                if key in wanted:
                    inode_records[key].setdefault("all_asset_root_links", []).append(str(path))
            except OSError:
                continue


def _active_process_references(snapshot_paths: list[str]) -> dict[str, list[dict[str, str]]]:
    refs: dict[str, list[dict[str, str]]] = {path: [] for path in snapshot_paths}
    proc = Path("/proc")
    if not proc.is_dir():
        return refs
    for pid_dir in proc.iterdir():
        if not pid_dir.name.isdigit():
            continue
        pid = pid_dir.name
        try:
            cmdline = (pid_dir / "cmdline").read_bytes().replace(b"\0", b" ").decode(
                "utf-8", "replace"
            ).strip()[:500]
        except OSError:
            cmdline = ""
        for kind, target in [("cwd", pid_dir / "cwd"), ("exe", pid_dir / "exe")]:
            try:
                value = os.readlink(target)
            except OSError:
                continue
            _record_process_ref(refs, snapshot_paths, pid, cmdline, kind, value)
        fd_dir = pid_dir / "fd"
        try:
            fds = list(fd_dir.iterdir())
        except OSError:
            fds = []
        for fd in fds:
            try:
                value = os.readlink(fd)
            except OSError:
                continue
            if value.startswith("/"):
                _record_process_ref(refs, snapshot_paths, pid, cmdline,
                                    "fd:" + fd.name, value)
    return refs


def _record_process_ref(refs: dict, snapshot_paths: list[str], pid: str,
                        cmdline: str, kind: str, value: str) -> None:
    clean = value.removesuffix(" (deleted)")
    for root in snapshot_paths:
        if clean == root or clean.startswith(root + os.sep):
            item = {"pid": pid, "kind": kind, "path": clean, "command": cmdline}
            if item not in refs[root]:
                refs[root].append(item)


def _snapshot_inode_audit(code_root: Path, asset_root: Path,
                          rows: list[dict[str, object]]) -> dict[str, object]:
    candidates = [row for row in rows
                  if int(row["verified_root_git_metadata_candidate_bytes"]) > 0]
    paths = [str(row["path"]) for row in candidates]
    inode_records, by_candidate = _candidate_metadata_files(candidates)
    _locate_inode_links(asset_root, inode_records)
    active_refs = _active_process_references(paths)
    for row in rows:
        path = str(row["path"])
        if path not in active_refs:
            row["active_process_references"] = []
            row["active_process_reference_count"] = 0
            row["active_reference_status"] = "NOT_A_CANDIDATE"
            continue
        row["active_process_references"] = active_refs[path]
        row["active_process_reference_count"] = len(active_refs[path])
        row["active_reference_status"] = "ACTIVE_REFERENCE" if active_refs[path] else "NO_REFERENCE_OBSERVED"

    candidate_roots = [str(Path(path) / ".git") for path in paths]
    reclaimable_inode_keys = []
    linked_shared = 0
    external_unknown = 0
    active_blocked = 0
    for key, rec in inode_records.items():
        all_links = rec.get("all_asset_root_links", [])
        nlink = int(rec["st_nlink"])
        in_candidate = [p for p in all_links
                        if any(p == root or p.startswith(root + os.sep)
                               for root in candidate_roots)]
        outside_candidate = [p for p in all_links if p not in in_candidate]
        rec["observed_asset_root_link_count"] = len(all_links)
        rec["candidate_metadata_link_count"] = len(in_candidate)
        rec["outside_candidate_link_paths"] = outside_candidate
        rec["link_count_matches_asset_root_observation"] = len(all_links) == nlink
        rec["external_links_unresolved"] = len(all_links) < nlink
        if outside_candidate:
            linked_shared += 1
        if len(all_links) < nlink:
            external_unknown += 1
        owners = {next((p for p in paths if p == link or link.startswith(p + os.sep)), "")
                  for link in in_candidate}
        owners.discard("")
        has_active_owner = any(active_refs.get(owner) for owner in owners)
        rec["active_process_reference_blocks_reclaim"] = has_active_owner
        if has_active_owner:
            active_blocked += 1
        if (len(all_links) == nlink and len(in_candidate) == nlink
                and not outside_candidate and not has_active_owner):
            reclaimable_inode_keys.append(key)

    reclaimable_bytes = sum(int(inode_records[k]["allocated_bytes"])
                             for k in reclaimable_inode_keys)
    logical_candidate_bytes = sum(int(r["verified_root_git_metadata_candidate_bytes"])
                                  for r in candidates)
    candidate_physical_path_bytes = sum(
        int(rec["allocated_bytes"]) * int(rec["candidate_metadata_link_count"])
        for rec in inode_records.values()
    )
    per_candidate = {}
    for row in candidates:
        keys = set(by_candidate.get(row["name"], []))
        row_reclaim = sum(
            int(inode_records[k]["allocated_bytes"]) for k in keys
            if k in reclaimable_inode_keys
            and all(any(link == str(Path(row["path"]) / ".git")
                            or link.startswith(str(Path(row["path"]) / ".git") + os.sep)
                            for link in inode_records[k].get("all_asset_root_links", []))
                    for _ in [0])
            and len(inode_records[k].get("candidate_paths", [])) == 1
        )
        row["candidate_git_metadata_inode_count"] = len(keys)
        row["candidate_git_metadata_allocated_path_bytes"] = sum(
            int(inode_records[k]["allocated_bytes"]) for k in keys
        )
        row["individually_attributable_reclaimable_bytes"] = row_reclaim
        row["inode_hardlink_risk_count"] = sum(
            1 for k in keys if int(inode_records[k]["st_nlink"]) > 1
        )
        row["inode_external_or_shared_link_count"] = sum(
            1 for k in keys if inode_records[k].get("outside_candidate_link_paths")
            or inode_records[k].get("external_links_unresolved")
        )
        per_candidate[row["name"]] = {
            "path": row["path"],
            "logical_git_metadata_bytes": row["verified_root_git_metadata_candidate_bytes"],
            "git_metadata_allocated_path_bytes": row["candidate_git_metadata_allocated_path_bytes"],
            "active_process_reference_count": row["active_process_reference_count"],
            "hardlink_risk_inode_count": row["inode_hardlink_risk_count"],
            "external_or_shared_link_inode_count": row["inode_external_or_shared_link_count"],
            "risk": (
                "ACTIVE_PROCESS_REFERENCE" if row["active_process_reference_count"] else
                "HARDLINK_OR_EXTERNAL_LINK_REVIEW" if row["inode_external_or_shared_link_count"] else
                "NO_ACTIVE_OR_EXTERNAL_LINK_OBSERVED_REVIEW_REQUIRED"
            ),
        }
    return {
        "candidate_count": len(candidates),
        "candidate_logical_git_metadata_bytes": logical_candidate_bytes,
        "candidate_metadata_allocated_path_bytes": candidate_physical_path_bytes,
        "candidate_inode_count": len(inode_records),
        "hardlinked_inode_count": sum(1 for x in inode_records.values()
                                      if int(x["st_nlink"]) > 1),
        "shared_outside_candidate_inode_count": linked_shared,
        "unresolved_external_link_inode_count": external_unknown,
        "active_reference_blocked_inode_count": active_blocked,
        "reclaimable_unique_inode_count": len(reclaimable_inode_keys),
        "estimated_reclaimable_physical_bytes_if_all_58_candidates_were_removed": reclaimable_bytes,
        "reclaimable_estimate_status": "CONSERVATIVE_CONFIRMED_WITHIN_ASSET_ROOT"
        if not external_unknown else "LOWER_BOUND_ONLY_EXTERNAL_LINKS_UNRESOLVED",
        "inode_records": list(inode_records.values()),
        "per_candidate": per_candidate,
        "active_process_references": active_refs,
        "method": (
            "st_blocks*512 per unique (st_dev,st_ino); count links across the full cloud asset "
            "root; reclaim only when observed links equal st_nlink, all links are inside "
            "candidate root .git directories, and no process cwd/exe/fd references that snapshot. "
            "Links outside asset root remain unresolved and are excluded."
        ),
    }


def _code_snapshot_inventory(code_root: Path, asset_root: Path) -> dict[str, object]:
    if not code_root.is_dir():
        return {"exists": False, "snapshot_directories": 0, "with_git_metadata": 0,
                "verified_root_git_snapshots": 0, "all_snapshots": [],
                "inode_audit": {"candidate_count": 0}}
    snapshots = [p for p in code_root.iterdir()
                 if p.is_dir() and not p.name.startswith(".stage-") and not p.is_symlink()]
    rows = [_inspect_snapshot(item) for item in snapshots]
    inode_audit = _snapshot_inode_audit(code_root, asset_root, rows)
    rows.sort(key=lambda r: str(r["name"]))
    return {
        "exists": True, "snapshot_directories": len(snapshots),
        "with_git_metadata": sum(bool(r["has_git_metadata"]) for r in rows),
        "verified_root_git_snapshots": inode_audit["candidate_count"],
        "potential_metadata_bytes": sum(int(r["verified_root_git_metadata_candidate_bytes"])
                                         for r in rows),
        "all_snapshots": rows,
        "inode_audit": inode_audit,
    }


def collect_audit() -> dict[str, object]:
    root = cloud_asset_root()
    disk = shutil.disk_usage("/")
    services_raw = _run(["systemctl", "list-units", "--all", "--type=service",
                         "--no-legend", "--no-pager"])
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
    runner_roots = sorted(set(glob.glob("/opt/actions-runner*")
                              + glob.glob("/home/*/actions-runner*")))
    runners = []
    for raw in runner_roots:
        path = Path(raw)
        if path.is_dir():
            runners.append({
                "root": str(path), "registration": _runner_registration(path),
                "total": directory_usage(path),
                "components": {n: directory_usage(path / n) for n in
                               ("_work", "_work/_tool", "_work/_temp", "_work/_actions",
                                "_tool", "externals", "bin")},
            })
    assets = {rel: directory_usage(root / rel) for rel in (
        "current", "runtime/code", "runtime/results", "runtime/research",
        "runtime/diagnostics", "runtime/simulations", "runtime/cache", "runtime/tmp")}
    code_snapshots = _code_snapshot_inventory(root / "runtime" / "code", root)
    archives = []
    for item in root.glob("*.tar.gz"):
        try:
            archives.append({"name": item.name, "bytes": item.stat().st_size})
        except OSError:
            pass
    return {
        "created_at_beijing": datetime.now(BJ).isoformat(), "host": os.uname().nodename,
        "disk_root": {"total_bytes": disk.total, "used_bytes": disk.used,
                      "free_bytes": disk.free,
                      "used_percent": round(disk.used / disk.total * 100, 2)
                      if disk.total else None},
        "asset_root": {"path": str(root), "is_mount": root.is_mount(),
                       "archives": archives, "directories": assets},
        "runner_services": {"systemctl_query": services_raw, "services": services},
        "runner_processes": processes, "runner_installations": runners,
        "code_snapshots": code_snapshots,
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
    from ashare.storage.audit import record_audit_event
    record_audit_event(
        "runner.storage_audit.completed",
        details={"run_id": run_id, "report_path": str(output),
                 "report_sha256": __import__("hashlib").sha256(output.read_bytes()).hexdigest(),
                 "deletions_performed": 0, "services_changed": 0},
    )
    code = report["code_snapshots"]
    inode = code["inode_audit"]
    summary = {
        "report_path": str(output),
        "created_at_beijing": report["created_at_beijing"],
        "disk_root": report["disk_root"],
        "asset_root": report["asset_root"]["path"],
        "asset_root_is_mount": report["asset_root"]["is_mount"],
        "runner_services": report["runner_services"]["services"],
        "runner_processes": report["runner_processes"],
        "runner_installations": [
            {"root": r["root"], "registration": r["registration"],
             "total_bytes": r["total"]["bytes"], "total_files": r["total"]["files"]}
            for r in report["runner_installations"]
        ],
        "snapshot_directories": code["snapshot_directories"],
        "verified_root_git_snapshots": code["verified_root_git_snapshots"],
        "candidate_logical_git_metadata_bytes": inode["candidate_logical_git_metadata_bytes"],
        "candidate_metadata_allocated_path_bytes": inode["candidate_metadata_allocated_path_bytes"],
        "candidate_inode_count": inode["candidate_inode_count"],
        "hardlinked_inode_count": inode["hardlinked_inode_count"],
        "shared_outside_candidate_inode_count": inode["shared_outside_candidate_inode_count"],
        "unresolved_external_link_inode_count": inode["unresolved_external_link_inode_count"],
        "active_reference_blocked_inode_count": inode["active_reference_blocked_inode_count"],
        "reclaimable_unique_inode_count": inode["reclaimable_unique_inode_count"],
        "estimated_reclaimable_physical_bytes_if_all_58_candidates_were_removed":
            inode["estimated_reclaimable_physical_bytes_if_all_58_candidates_were_removed"],
        "reclaimable_estimate_status": inode["reclaimable_estimate_status"],
        "per_candidate": inode["per_candidate"],
        "asset_directories": {
            name: {"bytes": value["bytes"], "allocated_bytes": value["allocated_bytes"],
                   "files": value["files"], "exists": value["exists"]}
            for name, value in report["asset_root"]["directories"].items()
        },
        "deletions_performed": 0, "services_changed": 0,
    }
    print("RUNNER_STORAGE_AUDIT=" + json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
