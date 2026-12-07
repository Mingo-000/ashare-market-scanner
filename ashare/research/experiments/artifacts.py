"""Write-once SHA256 inventory for experiment outputs."""
from __future__ import annotations
import hashlib, json
from pathlib import Path
from typing import Any, Iterable

def build_artifact_manifest(experiment_id: str, root: str | Path, relative_paths: Iterable[str]) -> dict[str, Any]:
    base = Path(root).resolve(); items = []
    for relative in sorted(set(map(str, relative_paths))):
        path = (base / relative).resolve()
        if base not in path.parents: raise ValueError(f"Artifact path escapes experiment directory: {relative}")
        if not path.is_file(): raise FileNotFoundError(path)
        items.append({"path": relative, "size_bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return {"schema_version": 1, "experiment_id": experiment_id, "artifact_count": len(items), "artifacts": items}
def write_artifact_manifest(experiment_id: str, root: str | Path, relative_paths: Iterable[str]) -> str:
    base = Path(root); payload = build_artifact_manifest(experiment_id, base, relative_paths)
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    with (base / "artifacts.manifest.json").open("xb") as stream: stream.write(data); stream.flush()
    return hashlib.sha256(data).hexdigest()
