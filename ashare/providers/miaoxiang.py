"""Client for the 东方财富妙想 Skills financial-data query API.

Transport-only adapter: returns the vendor payload and exposes its documented
data-table envelope without writing project data or changing production jobs.
"""
from __future__ import annotations

import os
from typing import Any, Mapping

import requests


MIAOXIANG_QUERY_URL = "https://mkapi2.dfcfs.com/finskillshub/api/claw/query"
DEFAULT_TIMEOUT = 30


class MiaoxiangConfigurationError(RuntimeError):
    """Raised when the API client cannot be configured safely."""


class MiaoxiangAPIError(RuntimeError):
    """Raised for HTTP, JSON, or vendor-level API failures."""

    def __init__(
        self,
        message: str,
        *,
        status: Any = None,
        payload: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.payload = dict(payload) if isinstance(payload, Mapping) else None


class MiaoxiangClient:
    """Small, bounded client for natural-language financial-data queries.

    The API key is read from MX_APIKEY by default. No key is logged, persisted,
    or included in exception messages. Requests are not automatically retried:
    vendor quotas may be charged per request.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        session: Any | None = None,
        timeout: int | float = DEFAULT_TIMEOUT,
        base_url: str = MIAOXIANG_QUERY_URL,
    ) -> None:
        resolved_key = api_key if api_key is not None else os.getenv("MX_APIKEY")
        if not isinstance(resolved_key, str) or not resolved_key.strip():
            raise MiaoxiangConfigurationError(
                "妙想 API 未配置：请在运行环境设置 MX_APIKEY。"
            )
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("timeout must be a positive number")
        if not isinstance(base_url, str) or not base_url.startswith("https://"):
            raise ValueError("base_url must use HTTPS")

        self._api_key = resolved_key.strip()
        self._session = session if session is not None else requests.Session()
        self._timeout = timeout
        self._base_url = base_url

    def query(self, tool_query: str) -> dict[str, Any]:
        """Submit one natural-language query and return the untouched JSON."""
        if not isinstance(tool_query, str) or not tool_query.strip():
            raise ValueError("tool_query must be a non-empty string")

        try:
            response = self._session.post(
                self._base_url,
                headers={
                    "Content-Type": "application/json",
                    "apikey": self._api_key,
                },
                json={"toolQuery": tool_query.strip()},
                timeout=self._timeout,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            # Do not include request headers or the API key in error text.
            raise MiaoxiangAPIError(
                f"妙想 API HTTP 请求失败：{exc.__class__.__name__}"
            ) from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise MiaoxiangAPIError("妙想 API 返回内容不是有效 JSON。") from exc

        if not isinstance(payload, dict):
            raise MiaoxiangAPIError("妙想 API 返回结构异常：顶层必须为 JSON 对象。")

        status = payload.get("status")
        if status is not None and str(status) != "0":
            message = str(payload.get("message") or "未提供错误说明")
            raise MiaoxiangAPIError(
                f"妙想 API 业务请求失败：status={status}; message={message}",
                status=status,
                payload=payload,
            )
        return payload

    def query_stock_batches(
        self,
        stock_codes: list[str],
        *,
        batch_size: int = 500,
        fields: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query deduplicated A-share quotes in <=500-symbol requests.

        Each returned item contains the exact batch codes and untouched vendor
        payload. No automatic retries are performed because every POST may
        consume one quota unit.
        """
        from ashare.providers.miaoxiang_batch import (
            DEFAULT_QUOTE_FIELDS,
            build_stock_quote_queries,
            chunk_stock_codes,
        )

        batches = chunk_stock_codes(stock_codes, batch_size)
        queries = build_stock_quote_queries(
            stock_codes, batch_size=batch_size,
            fields=fields or DEFAULT_QUOTE_FIELDS,
        )
        results = []
        for codes, query_text in zip(batches, queries):
            results.append({"stock_codes": codes, "payload": self.query(query_text)})
        return results

    @staticmethod
    def extract_data_tables(payload: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Return DTOs from data.data.searchDataResultDTO.dataTableDTOList."""
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")

        outer_data = payload.get("data")
        if not isinstance(outer_data, Mapping):
            return []
        inner_data = outer_data.get("data")
        if not isinstance(inner_data, Mapping):
            return []
        search_result = inner_data.get("searchDataResultDTO")
        if not isinstance(search_result, Mapping):
            return []
        tables = search_result.get("dataTableDTOList")
        if not isinstance(tables, list):
            return []
        return [item for item in tables if isinstance(item, dict)]
