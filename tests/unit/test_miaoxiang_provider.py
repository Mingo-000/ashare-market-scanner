import os
import unittest
from unittest.mock import MagicMock, patch

import requests

from ashare.providers.miaoxiang import (
    MIAOXIANG_QUERY_URL,
    MiaoxiangAPIError,
    MiaoxiangClient,
    MiaoxiangConfigurationError,
)


class MiaoxiangClientTests(unittest.TestCase):
    def test_requires_api_key_from_environment_or_argument(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(MiaoxiangConfigurationError):
                MiaoxiangClient()

    def test_posts_documented_payload_and_returns_raw_json(self):
        session = MagicMock()
        response = MagicMock()
        payload = {"status": 0, "data": {"data": {"searchDataResultDTO": {}}}}
        response.json.return_value = payload
        session.post.return_value = response

        client = MiaoxiangClient(api_key="test-secret", session=session)
        result = client.query("  贵州茅台最新价  ")

        self.assertIs(result, payload)
        session.post.assert_called_once_with(
            MIAOXIANG_QUERY_URL,
            headers={
                "Content-Type": "application/json",
                "apikey": "test-secret",
            },
            json={"toolQuery": "贵州茅台最新价"},
            timeout=30,
        )
        response.raise_for_status.assert_called_once_with()

    def test_rejects_empty_query_without_network_call(self):
        session = MagicMock()
        client = MiaoxiangClient(api_key="test-secret", session=session)

        with self.assertRaises(ValueError):
            client.query("  ")

        session.post.assert_not_called()

    def test_vendor_error_is_exposed_without_retry(self):
        session = MagicMock()
        response = MagicMock()
        response.json.return_value = {
            "status": 113,
            "message": "今日调用次数已达上限",
        }
        session.post.return_value = response
        client = MiaoxiangClient(api_key="test-secret", session=session)

        with self.assertRaises(MiaoxiangAPIError) as caught:
            client.query("测试查询")

        self.assertEqual(caught.exception.status, 113)
        self.assertIn("113", str(caught.exception))
        session.post.assert_called_once()

    def test_http_error_does_not_leak_api_key(self):
        session = MagicMock()
        session.post.side_effect = requests.ConnectionError("test-secret leaked upstream")
        client = MiaoxiangClient(api_key="test-secret", session=session)

        with self.assertRaises(MiaoxiangAPIError) as caught:
            client.query("测试查询")

        self.assertNotIn("test-secret", str(caught.exception))

    def test_invalid_json_is_reported(self):
        session = MagicMock()
        response = MagicMock()
        response.json.side_effect = ValueError("not json")
        session.post.return_value = response
        client = MiaoxiangClient(api_key="test-secret", session=session)

        with self.assertRaisesRegex(MiaoxiangAPIError, "不是有效 JSON"):
            client.query("测试查询")

    def test_query_stock_batches_deduplicates_and_uses_two_requests_for_501_codes(self):
        client = MiaoxiangClient(api_key="test-secret", session=MagicMock())
        client.query = MagicMock(side_effect=[{"status": 0}, {"status": 0}])
        codes = [f"{number:06d}" for number in range(1, 502)]
        results = client.query_stock_batches(codes + [codes[0], "000001.SZ"])

        self.assertEqual(client.query.call_count, 2)
        self.assertEqual(len(results), 2)
        self.assertEqual(len(results[0]["stock_codes"]), 500)
        self.assertEqual(results[1]["stock_codes"], ["000501"])
        self.assertEqual(results[0]["payload"], {"status": 0})

    def test_query_stock_batches_empty_input_makes_no_request(self):
        client = MiaoxiangClient(api_key="test-secret", session=MagicMock())
        client.query = MagicMock()

        self.assertEqual(client.query_stock_batches([]), [])
        client.query.assert_not_called()

    def test_extracts_documented_data_table_envelope(self):
        table = {"title": "贵州茅台", "table": {"headName": []}}
        payload = {
            "data": {
                "data": {
                    "searchDataResultDTO": {
                        "dataTableDTOList": [table, None, "invalid"],
                    }
                }
            }
        }

        self.assertEqual(
            MiaoxiangClient.extract_data_tables(payload),
            [table],
        )

    def test_missing_or_unexpected_table_envelope_returns_empty_list(self):
        self.assertEqual(MiaoxiangClient.extract_data_tables({}), [])
        self.assertEqual(
            MiaoxiangClient.extract_data_tables({"data": {"data": {}}}),
            [],
        )


if __name__ == "__main__":
    unittest.main()
