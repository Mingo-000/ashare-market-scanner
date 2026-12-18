import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from ashare.collectors.miaoxiang_market import (
    MiaoxiangMarketStore,
    normalize_board_rows,
    normalize_constituents,
    run_miaoxiang_market,
)
from ashare.providers.miaoxiang import MiaoxiangClient


def market_payload():
    return {
        "status": 0,
        "data": {"dataTableDTOList": [{
            "title": "行业板块行情",
            "table": {
                "headName": ["板块类型", "板块代码", "板块名称"],
                "data": [["行业", "BK001", "银行"]],
            },
        }]},
    }


def membership_payload():
    return {
        "status": 0,
        "data": {"dataTableDTOList": [{
            "title": "银行",
            "table": {
                "headName": ["证券代码", "证券简称"],
                "data": [["600000", "浦发银行"], ["601 bank", "测试银行"]],
            },
        }]},
    }


class MiaoxiangMarketCollectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = MiaoxiangMarketStore(Path(self.temp.name))

    def tearDown(self):
        self.temp.cleanup()

    def fake_client(self, *payloads):
        client = MagicMock()
        client.query.side_effect = list(payloads)
        client.extract_data_tables.side_effect = MiaoxiangClient.extract_data_tables
        return client

    def test_normalizes_board_and_constituent_tables(self):
        tables = MiaoxiangClient.extract_data_tables(market_payload())
        boards = normalize_board_rows(tables)
        self.assertEqual(boards, [{
            "board_type": "industry", "board_code": "BK001", "board_name": "银行"
        }])
        members = normalize_constituents(
            MiaoxiangClient.extract_data_tables(membership_payload()), boards
        )
        self.assertEqual(members[("industry", "BK001")][0]["stock_code"], "600000")

    def test_daily_mode_collects_market_and_constituents_when_budget_fits(self):
        client = self.fake_client(market_payload(), membership_payload())
        result = run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=2,
            client=client, store=self.store,
        )
        self.assertEqual(result["status"], "complete")
        self.assertEqual(client.query.call_count, 2)
        self.assertTrue(self.store.market_exists("2026-12-18"))
        self.assertIn(("industry", "BK001"), self.store.membership_current_keys())
        self.assertEqual(self.store.ledger("2026-12-18")["reserved_calls"], 2)

    def test_market_has_priority_and_constituents_defer_when_quota_is_one(self):
        client = self.fake_client(market_payload())
        result = run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=1,
            client=client, store=self.store,
        )
        self.assertEqual(result["membership_schedule"], "weekend")
        self.assertEqual(client.query.call_count, 1)
        self.assertEqual(self.store.ledger("2026-12-18")["reserved_calls"], 1)

    def test_weekend_mode_collects_membership_only(self):
        self.store.save_boards([{
            "board_type": "industry", "board_code": "BK001", "board_name": "银行"
        }])
        client = self.fake_client(membership_payload())
        result = run_miaoxiang_market(
            "weekend", trade_date="2026-12-19", daily_call_limit=1,
            client=client, store=self.store,
        )
        self.assertEqual(result["status"], "complete")
        self.assertEqual(client.query.call_count, 1)
        self.assertEqual(self.store.ledger("2026-12-19")["reserved_calls"], 1)

    def test_daily_snapshot_is_idempotent_on_same_date(self):
        client = self.fake_client(market_payload(), membership_payload())
        run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=2,
            client=client, store=self.store,
        )
        second_client = self.fake_client()
        result = run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=2,
            client=second_client, store=self.store,
        )
        self.assertEqual(second_client.query.call_count, 0)
        self.assertEqual(result["market_status"], "already_collected")


if __name__ == "__main__":
    unittest.main()
