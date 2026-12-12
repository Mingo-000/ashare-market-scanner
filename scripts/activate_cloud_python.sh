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
  echo "::error::Provision the persistent CPython 3.11 environment for this Runner before starting business workflows."
  exit 20
fi

# setup-python is not necessarily run in every job. A venv created from its
# interpreter still links against libpython in that Runner's tool-cache.
CFG="${PYTHON_ENV}/pyvenv.cfg"
if [[ ! -r "$CFG" ]]; then
  echo "::error::Python venv configuration is missing: $CFG"
  exit 22
fi
BASE_PYTHON_HOME="$(awk -F= '/^[[:space:]]*home[[:space:]]*=/ {sub(/^[[:space:]]*/, "", $2); sub(/[[:space:]]*$/, "", $2); print $2; exit}' "$CFG")"
if [[ -z "$BASE_PYTHON_HOME" || ! -d "$BASE_PYTHON_HOME" ]]; then
  echo "::error::Cannot resolve base Python home from $CFG (home=$BASE_PYTHON_HOME)"
  exit 23
fi
PYTHON_LIB_DIR="$(cd "$BASE_PYTHON_HOME/../lib" 2>/dev/null && pwd -P)" || {
  echo "::error::Cannot resolve Python shared-library directory from base home: $BASE_PYTHON_HOME"
  exit 24
}
if [[ ! -f "$PYTHON_LIB_DIR/libpython3.11.so.1.0" ]]; then
  echo "::error::Required libpython3.11.so.1.0 not found in $PYTHON_LIB_DIR"
  echo "::error::Runner=$RUNNER_NAME base_python_home=$BASE_PYTHON_HOME venv=$PYTHON_ENV"
  exit 25
fi

export LD_LIBRARY_PATH="$PYTHON_LIB_DIR${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export ASHARE_PYTHON_ENV="$PYTHON_ENV"
export PATH="$PYTHON_ENV/bin:$PATH"
echo "$PYTHON_ENV/bin" >> "$GITHUB_PATH"
{
  echo "ASHARE_PYTHON_ENV=$PYTHON_ENV"
  echo "LD_LIBRARY_PATH=$LD_LIBRARY_PATH"
} >> "$GITHUB_ENV"

"$PYTHON_BIN" - <<'PY'
import importlib.metadata as metadata
import os, sys
if sys.version_info[:2] != (3, 11):
    raise SystemExit(f"Expected Python 3.11, got {sys.version}")
print("ASHARE_PYTHON_RUNTIME=READY")
print("RUNNER_NAME=" + os.environ["RUNNER_NAME"])
print("PYTHON_VERSION=" + sys.version.split()[0])
print("LD_LIBRARY_PATH=" + os.environ["LD_LIBRARY_PATH"])
for distribution in ("requests", "pandas", "matplotlib", "baostock", "akshare"):
    print(f"{distribution}={metadata.version(distribution)}")
PY

echo "Persistent cloud Python activated: $PYTHON_ENV"
echo "Persistent cloud Python library path: $PYTHON_LIB_DIR"
