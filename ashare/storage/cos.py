"""Tencent COS object-storage adapter. Opt-in; no delete operation."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path


class CosConfigurationError(RuntimeError):
    pass


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise CosConfigurationError(f"Required COS setting is missing: {name}")
    return value


def _credential_env(primary: str, legacy: str) -> str:
    """Read the repository's established COS_* secret names, with legacy fallback."""
    value = os.getenv(primary, "").strip() or os.getenv(legacy, "").strip()
    if not value:
        raise CosConfigurationError(
            f"Required COS credential is missing: {primary} (legacy alias: {legacy})"
        )
    return value


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class TencentCosStore:
    """Upload, download, inspect and list only. Deliberately no delete API."""

    def __init__(self, *, client=None, bucket: str | None = None):
        self.bucket = bucket or _required_env("ASHARE_COS_BUCKET")
        if client is not None:
            self.client = client
            return
        region = _required_env("ASHARE_COS_REGION")
        secret_id = _credential_env("COS_SECRET_ID", "TENCENT_CLOUD_SECRET_ID")
        secret_key = _credential_env("COS_SECRET_KEY", "TENCENT_CLOUD_SECRET_KEY")
        try:
            from qcloud_cos import CosConfig, CosS3Client
        except ImportError as exc:
            raise CosConfigurationError(
                "Tencent COS SDK is not installed; install requirements-cloud.txt"
            ) from exc
        config = CosConfig(
            Region=region,
            SecretId=secret_id,
            SecretKey=secret_key,
            Token=os.getenv("TENCENT_CLOUD_SESSION_TOKEN") or None,
            Scheme="https",
        )
        self.client = CosS3Client(config)

    @staticmethod
    def _metadata_sha(head: dict) -> str | None:
        metadata = head.get("Metadata") or {}
        return (
            metadata.get("sha256")
            or metadata.get("x-cos-meta-sha256")
            or head.get("x-cos-meta-sha256")
        )

    @staticmethod
    def _key(key: str) -> str:
        normalized = str(key).replace("\\", "/").lstrip("/")
        parts = normalized.split("/")
        if not normalized or any(part in {"", ".", ".."} for part in parts):
            raise ValueError(f"Invalid COS object key: {key!r}")
        return normalized

    def upload_file(self, local_path: str | Path, key: str) -> dict[str, str | int]:
        path = Path(local_path)
        if not path.is_file():
            raise FileNotFoundError(path)
        object_key = self._key(key)
        digest = sha256_file(path)
        self.client.upload_file(
            Bucket=self.bucket,
            Key=object_key,
            LocalFilePath=str(path),
            EnableMD5=True,
            ForbidOverwrite="true",
            Metadata={"x-cos-meta-sha256": digest},
        )
        head = self.head_object(object_key)
        remote_digest = self._metadata_sha(head)
        if remote_digest and remote_digest != digest:
            raise IOError(f"COS SHA-256 metadata mismatch for {object_key}")
        result = {"key": object_key, "size": path.stat().st_size, "sha256": digest}
        from .audit import record_audit_event
        record_audit_event("cos.object.uploaded", details=result)
        return result

    def download_file(self, key: str, destination: str | Path) -> dict[str, str | int]:
        object_key = self._key(key)
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        response = self.client.get_object(Bucket=self.bucket, Key=object_key)
        temporary = target.with_name(target.name + ".cos-part")
        try:
            response["Body"].get_stream_to_file(str(temporary))
            digest = sha256_file(temporary)
            expected = self._metadata_sha(self.head_object(object_key))
            if expected and expected != digest:
                raise IOError(f"Downloaded COS object failed SHA-256 verification: {object_key}")
            temporary.replace(target)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        result = {"key": object_key, "size": target.stat().st_size, "sha256": digest}
        from .audit import record_audit_event
        record_audit_event("cos.object.downloaded_verified", details=result)
        return result

    def head_object(self, key: str) -> dict:
        return self.client.head_object(Bucket=self.bucket, Key=self._key(key))

    def list_objects(self, prefix: str = "") -> list[dict]:
        safe_prefix = str(prefix).replace("\\", "/").lstrip("/")
        if ".." in safe_prefix.split("/"):
            raise ValueError(f"Invalid COS prefix: {prefix!r}")
        items, marker = [], ""
        while True:
            response = self.client.list_objects(
                Bucket=self.bucket, Prefix=safe_prefix, Marker=marker, MaxKeys=1000
            )
            items.extend(response.get("Contents", []))
            if not response.get("IsTruncated"):
                break
            next_marker = response.get("NextMarker") or (items[-1].get("Key") if items else "")
            if not next_marker or next_marker == marker:
                raise IOError("COS listing pagination did not advance")
            marker = next_marker
        return items

    def put_bytes(
        self, body: bytes, key: str, *, content_type: str = "application/octet-stream"
    ) -> dict[str, str | int]:
        object_key = self._key(key)
        digest = hashlib.sha256(body).hexdigest()
        self.client.put_object(
            Bucket=self.bucket,
            Key=object_key,
            Body=body,
            ContentType=content_type,
            ForbidOverwrite="true",
            Metadata={"x-cos-meta-sha256": digest},
        )
        remote_digest = self._metadata_sha(self.head_object(object_key))
        if remote_digest and remote_digest != digest:
            raise IOError(f"COS SHA-256 metadata mismatch for {object_key}")
        return {"key": object_key, "size": len(body), "sha256": digest}
