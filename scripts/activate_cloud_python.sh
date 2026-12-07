#!/usr/bin/env bash
set -euo pipefail
ASSET_ROOT="${ASHARE_CLOUD_ASSET_ROOT:-/var/lib/ashare-cloud-assets}"
PYTHON_ENV="${ASHARE_PYTHON_ENV:-${ASSET_ROOT}/runtime/python/py311-cloud-v1}"
PYTHON_BIN="${PYTHON_ENV}/bin/python"
if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "::error::Persistent cloud Python environment is missing: $PYTHON_ENV"
  echo "::error::Run the manual workflow 'Cloud Python Runtime Provision and Verify' first."
  exit 20
fi
"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info[:2] != (3, 11):
    raise SystemExit(f"Expected Python 3.11, got {sys.version}")
import requests, pandas, matplotlib, baostock, akshare
print("ASHARE_PYTHON_RUNTIME=READY")
print("PYTHON_VERSION=" + sys.version.split()[0])
for module in (requests, pandas, matplotlib, baostock, akshare):
    print(f"{module.__name__}={getattr(module, '__version__', 'installed')}")
PY
echo "$PYTHON_ENV/bin" >> "$GITHUB_PATH"
echo "ASHARE_PYTHON_ENV=$PYTHON_ENV" >> "$GITHUB_ENV"
echo "Persistent cloud Python activated: $PYTHON_ENV"
