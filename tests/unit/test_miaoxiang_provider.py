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
        result = client.query("  银行板块最新行情  ")

        self.assertIs(result, payload)
        session.post.assert_called_once_with(
            MIAOXIANG_QUERY_URL,
            headers={
                "Content-Type": "application/json",
                "apikey": "test-secret",
            },
            json={"toolQuery": "银行板块最新行情"},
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

    def test_query_board_batches_executes_only_planned_calls(self):
        client = MiaoxiangClient(api_key="test-secret", session=MagicMock())
        client.query = MagicMock(side_effect=[{"status": 0}, {"status": 0}])
        planned = [
            {"board_type": "mixed", "board_codes": ["I1", "C1"], "query": "板块行情"},
            {"board_type": "mixed", "board_codes": ["I2"], "query": "板块成分股"},
        ]

        results = client.query_board_batches(planned)

        self.assertEqual(client.query.call_count, 2)
        self.assertEqual([row["board_codes"] for row in results], [["I1", "C1"], ["I2"]])

    def test_extracts_documented_data_table_envelope(self):
        table = {"title": "银行板块", "table": {"headName": []}}
        payload = {
            "data": {
                "dataTableDTOList": [table, None, "invalid"],
            }
        }

        self.assertEqual(
            MiaoxiangClient.extract_data_tables(payload),
            [table],
        )

    def test_extracts_legacy_nested_data_table_envelope(self):
        table = {"title": "概念板块", "table": {"headName": []}}
        payload = {
            "data": {
                "data": {
                    "searchDataResultDTO": {
                        "dataTableDTOList": [table],
                    }
                }
            }
        }
        self.assertEqual(MiaoxiangClient.extract_data_tables(payload), [table])

    def test_missing_or_unexpected_table_envelope_returns_empty_list(self):
        self.assertEqual(MiaoxiangClient.extract_data_tables({}), [])
        self.assertEqual(
            MiaoxiangClient.extract_data_tables({"data": {"data": {}}}),
            [],
        )


if __name__ == "__main__":
    unittest.main()
