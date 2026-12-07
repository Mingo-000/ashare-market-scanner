#!/usr/bin/env bash
set -euo pipefail

ASSET_ROOT="${ASHARE_CLOUD_ASSET_ROOT:-/var/lib/ashare-cloud-assets}"

case "${RUNNER_NAME:-}" in
  tencent-cloud-runner) RUNNER_KEY="tencent-cloud-runner" ;;
  tencent-cloud-runner-2) RUNNER_KEY="tencent-cloud-runner-2" ;;
  *)
    echo "::error::Unsupported or missing RUNNER_NAME: ${RUNNER_NAME:-<empty>}"
    exit 21
    ;;
esac

PYTHON_ENV="${ASHARE_PYTHON_ENV:-${ASSET_ROOT}/runtime/python/${RUNNER_KEY}/py311-cloud-v1}"
PYTHON_BIN="${PYTHON_ENV}/bin/python"

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "::error::Persistent Python environment for $RUNNER_NAME is missing: $PYTHON_ENV"
  echo "::error::Run the manual workflow 'Cloud Python Runtime Provision and Verify' first."
  exit 20
fi

"$PYTHON_BIN" - <<'PY'
import importlib.metadata as metadata
import os, sys
if sys.version_info[:2] != (3, 11):
    raise SystemExit(f"Expected Python 3.11, got {sys.version}")
print("ASHARE_PYTHON_RUNTIME=READY")
print("RUNNER_NAME=" + os.environ["RUNNER_NAME"])
print("PYTHON_VERSION=" + sys.version.split()[0])
for distribution in ("requests", "pandas", "matplotlib", "baostock", "akshare"):
    print(f"{distribution}={metadata.version(distribution)}")
PY

export ASHARE_PYTHON_ENV="$PYTHON_ENV"
export PATH="$PYTHON_ENV/bin:$PATH"
echo "$PYTHON_ENV/bin" >> "$GITHUB_PATH"
echo "ASHARE_PYTHON_ENV=$PYTHON_ENV" >> "$GITHUB_ENV"
echo "Persistent cloud Python activated: $PYTHON_ENV"
