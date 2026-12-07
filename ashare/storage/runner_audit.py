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
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
        return {"returncode": result.returncode, "stdout": result.stdout.strip(),
                "stderr": result.stderr.strip()[:1000]}
    except Exception as exc:
        return {"returncode": -1, "stdout": "", "stderr": str(exc)[:1000]}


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
            runners.append({"root": str(path), "total": directory_usage(path),
                "components": {n: directory_usage(path / n) for n in ("_work", "_tool", "externals", "bin")}})
    assets = {rel: directory_usage(root / rel) for rel in (
        "current", "runtime/code", "runtime/results", "runtime/research",
        "runtime/diagnostics", "runtime/simulations", "runtime/cache", "runtime/tmp")}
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
        "runner_processes": processes, "runner_installations": runners,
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
        "asset_directories": asset_summary,
        "deletions_performed": 0,
        "services_changed": 0,
    }
    print("RUNNER_STORAGE_AUDIT=" + json.dumps(summary, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
