"""Read-only, one-request connectivity check for the Miaoxiang query API.

Run with MX_APIKEY set:
    python -m ashare.diagnostics.miaoxiang_api_smoke
Optionally set MIAOXIANG_SMOKE_QUERY to change the small test query.
"""
from __future__ import annotations

import json
import os

from ashare.providers.miaoxiang import MiaoxiangClient


def run_smoke(query: str | None = None, *, client: MiaoxiangClient | None = None) -> dict:
    """Issue exactly one query and return a credential-free response summary."""
    query_text = query or os.getenv("MIAOXIANG_SMOKE_QUERY", "贵州茅台最新价")
    api = client if client is not None else MiaoxiangClient()
    payload = api.query(query_text)
    tables = api.extract_data_tables(payload)

    outer_data = payload.get("data")
    inner_data = outer_data.get("data") if isinstance(outer_data, dict) else {}
    search_result = (
        inner_data.get("searchDataResultDTO")
        if isinstance(inner_data, dict)
        else {}
    )
    if not isinstance(search_result, dict):
        search_result = {}

    return {
        "status": "PASS" if tables else "PASS_EMPTY_RESULT",
        "api_status": payload.get("status"),
        "question_id": search_result.get("questionId"),
        "table_count": len(tables),
        "table_titles": [
            str(item.get("title") or item.get("inputTitle") or item.get("entityName") or "")
            for item in tables
        ],
    }


def main() -> int:
    result = run_smoke()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
