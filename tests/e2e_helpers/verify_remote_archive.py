"""Read-only verification of report archive bytes against the local immutable manifest."""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


REPOSITORY = "Mingo-000/ashare-market-scanner"


def _checkout_archive_path(archive_path: str, token: str):
    """Sparse-fetch only the reports-branch archive directory via Git's pack protocol."""
    import os
    import subprocess
    import tempfile

    temporary = tempfile.TemporaryDirectory(prefix="ashare-archive-readback-")
    root = Path(temporary.name)
    subprocess.run(["git", "init", "--quiet", str(root)], check=True, capture_output=True, text=True)
    subprocess.run(
        ["git", "-C", str(root), "remote", "add", "origin", f"https://github.com/{REPOSITORY}.git"],
        check=True, capture_output=True, text=True,
    )
    subprocess.run(
        ["git", "-C", str(root), "sparse-checkout", "init", "--cone"],
        check=True, capture_output=True, text=True,
    )
    subprocess.run(
        ["git", "-C", str(root), "sparse-checkout", "set", archive_path],
        check=True, capture_output=True, text=True,
    )
    auth = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
    env["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {auth}"
    for command in (
        ["git", "-C", str(root), "fetch", "--quiet", "--depth=1", "--filter=blob:none",
         "--no-tags", "origin", "refs/heads/reports"],
        ["git", "-C", str(root), "checkout", "--quiet", "--detach", "FETCH_HEAD"],
    ):
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        if result.returncode:
            temporary.cleanup()
            raise RuntimeError(
                "sparse reports-branch fetch failed: "
                + (result.stderr or result.stdout or f"exit={result.returncode}")[-2000:]
            )
    remote_root = root / archive_path
    if not remote_root.is_dir():
        temporary.cleanup()
        raise FileNotFoundError(f"reports archive directory missing after sparse checkout: {archive_path}")
    return temporary, remote_root


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def verify(report_dir: Path, archive_path: str, token: str) -> dict:
    report_dir = Path(report_dir)
    manifest_path = report_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"local manifest missing: {manifest_path}")
    local_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if local_manifest.get("quality", {}).get("status") != "PASS":
        raise RuntimeError("local report quality gate is not PASS")

    temporary, remote_root = _checkout_archive_path(archive_path, token)
    try:
        remote_manifest_path = remote_root / "manifest.json"
        if not remote_manifest_path.is_file():
            raise FileNotFoundError(f"remote manifest missing: {remote_manifest_path}")
        remote_manifest = json.loads(remote_manifest_path.read_text(encoding="utf-8"))
        remote_archive = remote_manifest.get("archive") or {}
        if remote_manifest.get("run_id") != local_manifest.get("run_id"):
            raise AssertionError("remote manifest run_id does not match local manifest")
        if local_manifest.get("status") == "TEST" and remote_manifest.get("status") != "TEST":
            raise AssertionError("remote test archive manifest is not marked TEST")
        if remote_manifest.get("code_sha") != local_manifest.get("code_sha"):
            raise AssertionError("remote manifest code_sha does not match local manifest")
        if remote_archive.get("status") != "ARCHIVED":
            raise AssertionError(f"remote archive status is not ARCHIVED: {remote_archive.get('status')}")
        if remote_archive.get("path") != archive_path:
            raise AssertionError("remote archive path does not match expected path")

        local_files = {item["path"]: item for item in local_manifest.get("files", [])}
        remote_files = {item["path"]: item for item in remote_manifest.get("files", [])}

        # Intraday archives intentionally omit chart images. Validate that the
        # remote manifest declares exactly those local chart artifacts as excluded;
        # never allow arbitrary omissions to pass.
        report_type = local_manifest.get("report_type")
        image_suffixes = {".png", ".jpg", ".jpeg", ".webp"}
        expected_excluded = {
            path for path in local_files
            if report_type in {"intraday", "daily_1440", "auction", "daily_close"}
            and (path.startswith("charts/") or Path(path).suffix.lower() in image_suffixes)
        }
        declared_excluded = set(remote_archive.get("excluded_chart_files", []))
        if declared_excluded != expected_excluded:
            raise AssertionError(
                "remote manifest chart exclusions differ from local manifest: "
                f"declared={sorted(declared_excluded)} expected={sorted(expected_excluded)}"
            )

        # Verify every local artifact against its immutable local manifest,
        # including chart files that are intentionally not uploaded.
        for relative, item in local_files.items():
            local_path = report_dir / relative
            if not local_path.is_file():
                raise FileNotFoundError(f"local archive artifact missing: {local_path}")
            local_bytes = local_path.read_bytes()
            if (len(local_bytes) != int(item.get("size_bytes", -1))
                    or _sha256(local_bytes) != item.get("sha256")):
                raise AssertionError(f"local artifact differs from local manifest: {relative}")

        expected_remote_files = {
            path: item for path, item in local_files.items()
            if path not in expected_excluded
        }
        if expected_remote_files.keys() != remote_files.keys():
            missing = sorted(expected_remote_files.keys() - remote_files.keys())
            unexpected = sorted(remote_files.keys() - expected_remote_files.keys())
            raise AssertionError(
                "remote manifest artifact list differs from expected archive files: "
                f"missing={missing} unexpected={unexpected}"
            )
        for relative, item in expected_remote_files.items():
            remote_item = remote_files[relative]
            if (remote_item.get("sha256") != item.get("sha256")
                    or int(remote_item.get("size_bytes", -1)) != int(item.get("size_bytes", -2))):
                raise AssertionError(f"remote manifest artifact metadata mismatch: {relative}")

        compressed = {
            item["original_path"]: item
            for item in remote_archive.get("compressed_files", [])
        }
        verified = []
        for relative, item in sorted(expected_remote_files.items()):
            local_path = report_dir / relative
            local_bytes = local_path.read_bytes()
            local_sha = _sha256(local_bytes)

            compression = compressed.get(relative)
            archived_relative = compression["archived_path"] if compression else relative
            remote_path = remote_root / archived_relative
            if not remote_path.is_file():
                raise FileNotFoundError(f"remote archive artifact missing: {archived_relative}")
            remote_bytes = remote_path.read_bytes()
            remote_sha = _sha256(remote_bytes)
            if compression:
                if len(remote_bytes) != int(compression["compressed_size_bytes"]):
                    raise AssertionError(f"compressed size mismatch: {relative}")
                if remote_sha != compression["compressed_sha256"]:
                    raise AssertionError(f"compressed SHA256 mismatch: {relative}")
                original_bytes = gzip.decompress(remote_bytes)
                if len(original_bytes) != int(compression["original_size_bytes"]):
                    raise AssertionError(f"decompressed size mismatch: {relative}")
                if _sha256(original_bytes) != compression["original_sha256"] or original_bytes != local_bytes:
                    raise AssertionError(f"decompressed original content mismatch: {relative}")
            elif remote_bytes != local_bytes or remote_sha != local_sha:
                raise AssertionError(f"remote SHA256/content mismatch: {relative}")
            verified.append(relative)

        if not verified:
            raise RuntimeError("no archived artifacts were verified")
        return {
            "status": "PASS",
            "archive_path": archive_path,
            "archive_commit_sha": remote_archive.get("commit_sha"),
            "verified_file_count": len(verified),
            "verified_files": verified,
        }
    finally:
        if temporary is not None:
            temporary.cleanup()

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report-dir", required=True)
    parser.add_argument("--archive-path", required=True)
    args = parser.parse_args()
    import os

    token = os.getenv("ASHARE_GITHUB_ARCHIVE_TOKEN") or os.getenv("GITHUB_TOKEN")
    if not token:
        raise SystemExit("ASHARE_GITHUB_ARCHIVE_TOKEN is required")
    result = verify(Path(args.report_dir), args.archive_path, token)
    print("ARCHIVE_REMOTE_READBACK=" + json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
