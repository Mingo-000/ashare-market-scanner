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


def bootstrap_payload():
    market = market_payload()
    members = membership_payload()
    return {
        "status": 0,
        "data": {"dataTableDTOList":
            market["data"]["dataTableDTOList"] + members["data"]["dataTableDTOList"]},
    }


def membership_payload_for_boards(boards):
    rows = [
        ["行业", board["board_code"], board["board_name"], "600000", "浦发银行"]
        for board in boards
    ]
    return {
        "status": 0,
        "data": {"dataTableDTOList": [{
            "title": "行业板块成分股",
            "table": {
                "headName": ["板块类型", "板块代码", "板块名称", "证券代码", "证券简称"],
                "data": rows,
            },
        }]},
    }


def bootstrap_partial_payload():
    return {
        "status": 0,
        "data": {"dataTableDTOList": [
            {
                "title": "行业板块目录",
                "table": {
                    "headName": ["板块类型", "板块代码", "板块名称"],
                    "data": [["行业", "BK001", "银行"], ["行业", "BK002", "证券"]],
                },
            },
            membership_payload()["data"]["dataTableDTOList"][0],
        ]},
    }


def second_board_membership_payload():
    return {
        "status": 0,
        "data": {"dataTableDTOList": [{
            "title": "证券",
            "table": {
                "headName": ["证券代码", "证券简称"],
                "data": [["600030", "中信证券"]],
            },
        }]},
    }


def market_payload_for_boards(boards):
    rows = [
        ["行业", board["board_code"], board["board_name"]]
        for board in boards
    ]
    return {
        "status": 0,
        "data": {"dataTableDTOList": [{
            "title": "行业板块行情",
            "table": {
                "headName": ["板块类型", "板块代码", "板块名称"],
                "data": rows,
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

    def test_empty_successful_skills_response_exposes_entity_resolution_failure(self):
        boards = [{
            "board_type": "concept", "board_code": f"C{i}", "board_name": f"概念{i}"
        } for i in range(6)]
        self.store.save_boards(boards)
        empty_success = {
            "success": True, "status": 0, "code": 0, "message": "ok",
            "data": {
                "status": 0, "code": 0, "message": "OK",
                "data": {
                    "protocolType": "SEARCH_DATA",
                    "searchDataResultDTO": {
                        "questionId": "offline-fixture",
                        "dataTableDTOList": [],
                        "condition": {},
                        "entityTagDTOList": [],
                    },
                },
            },
        }
        client = self.fake_client(empty_success)
        result = run_miaoxiang_market(
            "weekend", stage="constituents", trade_date="2026-12-28",
            daily_call_limit=1, client=client, store=self.store,
        )
        self.assertEqual(result["status"], "membership_batch_incomplete")
        self.assertEqual(result["requested_boards"], 5)
        self.assertEqual(result["matched_boards"], 0)
        self.assertEqual(result["table_count"], 0)
        self.assertEqual(result["response_diagnostics"]["resolved_task_count"], 0)
        self.assertEqual(result["response_diagnostics"]["resolved_entity_count"], 0)
        self.assertEqual(result["response_diagnostics"]["returned_table_count"], 0)
        self.assertEqual(self.store.ledger("2026-12-28")["reserved_calls"], 1)
        cursor = self.store.membership_cursor()
        cursor["query_plan_version"] = 2
        cursor["cycle"] = "2026-12-28"
        cursor["incomplete_batches"] = [{"batch_index": 0, "matched_boards": 0}]
        self.store.save_membership_cursor(cursor)
        retry_client = self.fake_client(membership_payload_for_boards(boards))
        retried = run_miaoxiang_market(
            "weekend", stage="constituents", trade_date="2026-12-28",
            daily_call_limit=2, client=retry_client, store=self.store,
        )
        self.assertEqual(retry_client.query.call_count, 1)
        self.assertEqual(retried["status"], "membership_batch_incomplete")
        self.assertEqual(retried["cycle"], "2026-12-28-v3")
        self.assertEqual(self.store.membership_cursor()["cycle"], "2026-12-28-v3")
        self.assertEqual(self.store.ledger("2026-12-28")["reserved_calls"], 2)



    def test_ignores_single_stock_concept_affiliation_table_as_market_catalog(self):
        affiliation = {
            "entityName": "板块代码", "code": "300059.SZ",
            "inputTitle": "东方财富(300059.SZ)所属概念板块",
            "field": {"returnCode": "RPT_CONCEPT_INDEX", "returnName": "所属概念板块"},
            "table": {"headName": ["板块名称"], "0": ["HS300"]},
            "nameMap": {"0": "861009.EI"},
        }
        self.assertEqual(normalize_board_rows([affiliation]), [])

    def test_legacy_unscoped_concept_only_catalog_is_not_trusted(self):
        import json
        catalog = self.store.root / "catalog" / "boards.json"
        catalog.parent.mkdir(parents=True, exist_ok=True)
        catalog.write_text(json.dumps({
            "board_count": 33,
            "boards": [{
                "board_type": "concept", "board_code": f"861{i:03d}.EI",
                "board_name": f"概念{i}",
            } for i in range(33)],
        }, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self.store.boards(), [])

    def test_normalizes_real_miaoxiang_numeric_key_name_map_response(self):
        directory = {
            "entityName": "板块代码", "code": "300059.SZ",
            "field": {"returnCode": "RPT_CONCEPT_INDEX"},
            "table": {"headName": ["板块名称"], "0": ["HS300"], "1": ["参股期货"]},
            "nameMap": {"0": "861009.EI", "1": "861029.EI"},
        }
        component = {
            "entityName": "证券代码", "code": "861009.EI",
            "inputTitle": "HS300(861009.EI)(指数)成分详情",
            "field": {"returnCode": "RPT_INDEX_BS_COMPONENT"},
            "table": {"headName": ["证券简称", "收盘价"], "0": ["农业银行", "7.38"],
                      "1": ["工商银行", "6.50"]},
            "nameMap": {"0": "601288.SH", "1": "601398.SH"},
        }
        tables = [directory, dict(directory), component]
        boards = normalize_board_rows(tables)
        self.assertEqual(len(boards), 2)
        self.assertEqual(boards[0]["board_type"], "concept")
        self.assertEqual(boards[0]["board_code"], "861009.EI")
        members = normalize_constituents(tables, boards)
        self.assertEqual(len(members[("concept", "861009.EI")]), 2)
        self.assertEqual(members[("concept", "861009.EI")][0], {
            "stock_code": "601288.SH", "stock_name": "农业银行"
        })

    def test_replays_failed_bootstrap_archive_without_spending_another_call(self):
        archive = self.store.root / "membership" / "raw" / "2026-12-20-bootstrap" / "batch-00000.json"
        archive.parent.mkdir(parents=True, exist_ok=True)
        directory = {
            "entityName": "板块代码", "code": "300059.SZ",
            "field": {"returnCode": "RPT_CONCEPT_INDEX"},
            "table": {"headName": ["板块名称"], "0": ["HS300"]},
            "nameMap": {"0": "861009.EI"},
        }
        industry_directory = {
            "entityName": "板块代码", "code": "300059.SZ",
            "field": {"returnCode": "RPT_INDUSTRY_INDEX", "returnName": "行业板块目录"},
            "table": {"headName": ["板块名称"], "0": ["银行"]},
            "nameMap": {"0": "BK001"},
        }
        component = {
            "entityName": "证券代码", "code": "861009.EI",
            "inputTitle": "HS300(861009.EI)(指数)成分详情",
            "field": {"returnCode": "RPT_INDEX_BS_COMPONENT"},
            "table": {"headName": ["证券简称"], "0": ["农业银行"]},
            "nameMap": {"0": "601288.SH"},
        }
        industry_component = {
            "entityName": "证券代码", "code": "BK001",
            "inputTitle": "银行(BK001)(行业)成分详情",
            "field": {"returnCode": "RPT_INDEX_BS_COMPONENT"},
            "table": {"headName": ["证券简称"], "0": ["浦发银行"]},
            "nameMap": {"0": "600000.SH"},
        }
        import json
        archive.write_text(json.dumps({
            "cycle": "2026-12-20-bootstrap", "batch_index": 0,
            "requested_boards": [], "tables": [directory, industry_directory, component, industry_component],
            "raw_payload": {"status": 0},
        }, ensure_ascii=False), encoding="utf-8")
        self.store.reserve_call("2026-12-20", 500, "board_catalog_and_constituents",
                                "membership-bootstrap:2026-12-20")
        self.store.finish_call("2026-12-20", "membership-bootstrap:2026-12-20",
                               state="succeeded")
        client = self.fake_client()
        result = run_miaoxiang_market(
            "weekend", stage="constituents", trade_date="2026-12-20",
            daily_call_limit=500, client=client, store=self.store,
        )
        self.assertEqual(client.query.call_count, 0)
        self.assertEqual(result["status"], "constituents_complete_market_skipped")
        self.assertEqual(self.store.ledger("2026-12-20")["reserved_calls"], 1)
        self.assertIn(("concept", "861009.EI"), self.store.membership_current_keys())
        self.assertIn(("industry", "BK001"), self.store.membership_current_keys())

    def test_normalizes_board_and_constituent_tables(self):
        tables = MiaoxiangClient.extract_data_tables(market_payload())
        boards = normalize_board_rows(tables)
        self.assertEqual(len(boards), 1)
        self.assertEqual(
            {key: boards[0][key] for key in ("board_type", "board_code", "board_name")},
            {"board_type": "industry", "board_code": "BK001", "board_name": "银行"},
        )
        self.assertIn("source_fields", boards[0])
        members = normalize_constituents(
            MiaoxiangClient.extract_data_tables(membership_payload()), boards
        )
        self.assertEqual(members[("industry", "BK001")][0]["stock_code"], "600000")

    def test_constituent_and_market_stages_run_as_separate_invocations(self):
        constituents_client = self.fake_client(bootstrap_payload())
        constituents = run_miaoxiang_market(
            "daily", stage="constituents", trade_date="2026-12-18",
            daily_call_limit=500, client=constituents_client, store=self.store,
        )
        self.assertEqual(constituents["status"], "constituents_complete_market_skipped")
        self.assertEqual(constituents_client.query.call_count, 1)
        self.assertFalse(self.store.market_exists("2026-12-18"))

        market_client = self.fake_client(market_payload())
        market = run_miaoxiang_market(
            "daily", stage="market", trade_date="2026-12-18",
            daily_call_limit=500, client=market_client, store=self.store,
        )
        self.assertEqual(market["status"], "complete")
        self.assertEqual(market_client.query.call_count, 1)
        self.assertEqual(self.store.ledger("2026-12-18")["reserved_calls"], 2)

    def test_market_stage_skips_weekend_even_after_constituents_complete(self):
        constituents_client = self.fake_client(bootstrap_payload())
        run_miaoxiang_market(
            "weekend", stage="constituents", trade_date="2026-12-19",
            daily_call_limit=500, client=constituents_client, store=self.store,
        )
        market_client = self.fake_client(market_payload())
        result = run_miaoxiang_market(
            "daily", stage="market", trade_date="2026-12-19",
            daily_call_limit=500, client=market_client, store=self.store,
        )
        self.assertEqual(result["status"], "market_skipped_weekend")
        self.assertEqual(market_client.query.call_count, 0)
        self.assertEqual(self.store.ledger("2026-12-19")["reserved_calls"], 1)

    def test_market_stage_skips_when_constituents_are_not_complete(self):
        self.store.save_boards([{
            "board_type": "industry", "board_code": "BK001", "board_name": "银行"
        }])
        client = self.fake_client(market_payload())
        result = run_miaoxiang_market(
            "daily", stage="market", trade_date="2026-12-18",
            daily_call_limit=500, client=client, store=self.store,
        )
        self.assertEqual(result["status"], "membership_not_complete_market_skipped")
        self.assertEqual(client.query.call_count, 0)
        self.assertEqual(self.store.ledger("2026-12-18")["reserved_calls"], 0)

    def test_daily_mode_collects_market_and_constituents_when_budget_fits(self):
        client = self.fake_client(bootstrap_payload(), market_payload())
        result = run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=2,
            client=client, store=self.store,
        )
        self.assertEqual(result["status"], "complete")
        self.assertEqual(client.query.call_count, 2)
        self.assertIn("全市场板块目录", client.query.call_args_list[0].args[0])
        self.assertIn("最新行情", client.query.call_args_list[1].args[0])
        self.assertTrue(self.store.market_exists("2026-12-18"))
        self.assertIn(("industry", "BK001"), self.store.membership_current_keys())
        self.assertEqual(self.store.ledger("2026-12-18")["reserved_calls"], 2)

    def test_constituents_have_priority_and_market_defers_when_quota_is_one(self):
        client = self.fake_client(bootstrap_payload())
        result = run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=1,
            client=client, store=self.store,
        )
        self.assertEqual(result["status"], "memberships_complete_market_deferred")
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
        self.assertEqual(result["status"], "constituents_complete_market_skipped")
        self.assertEqual(client.query.call_count, 1)
        self.assertEqual(self.store.ledger("2026-12-19")["reserved_calls"], 1)

    def test_market_batches_merge_without_losing_the_board_catalog(self):
        boards = [{
            "board_type": "industry", "board_code": f"I{i:04d}",
            "board_name": f"行业{i:04d}",
        } for i in range(6)]
        self.store.save_boards(boards)
        client = self.fake_client(membership_payload_for_boards(boards), membership_payload_for_boards(boards), market_payload_for_boards(boards), market_payload_for_boards(boards))
        result = run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=4,
            client=client, store=self.store,
        )
        self.assertEqual(client.query.call_count, 4)
        self.assertEqual(result["status"], "complete")
        snapshot = self.store.root / "market" / "2026-12-18.json"
        import json
        data = json.loads(snapshot.read_text(encoding="utf-8"))
        self.assertTrue(data["collection_complete"])
        self.assertEqual(data["completed_batches"], 2)
        self.assertGreaterEqual(data["board_count"], 6)

    def test_weekend_refresh_resumes_next_batch_on_the_following_day(self):
        boards = [{
            "board_type": "industry", "board_code": f"I{i:04d}",
            "board_name": f"行业{i:04d}",
        } for i in range(6)]
        self.store.save_boards(boards)
        first = self.fake_client(membership_payload_for_boards(boards))
        saturday = run_miaoxiang_market(
            "weekend", trade_date="2026-12-19", daily_call_limit=1,
            client=first, store=self.store,
        )
        self.assertEqual(saturday["status"], "membership_partial_market_deferred")
        self.assertEqual(self.store.membership_cursor()["next_batch"], 1)
        second = self.fake_client(membership_payload_for_boards(boards))
        sunday = run_miaoxiang_market(
            "weekend", trade_date="2026-12-20", daily_call_limit=1,
            client=second, store=self.store,
        )
        self.assertEqual(sunday["status"], "constituents_complete_market_skipped")
        self.assertEqual(second.query.call_count, 1)
        self.assertEqual(self.store.membership_cursor()["next_batch"], 0)
        self.assertEqual(len(self.store.membership_current_keys()), 6)


    def test_existing_same_day_market_is_refreshed_only_after_membership(self):
        boards = [{
            "board_type": "industry", "board_code": "BK001", "board_name": "银行"
        }]
        self.store.save_boards(boards)
        self.store.save_market(
            "2026-12-18", market_payload(),
            MiaoxiangClient.extract_data_tables(market_payload()), boards,
            batch_index=0, expected_batches=1,
        )
        client = self.fake_client(membership_payload(), market_payload())
        result = run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=2,
            client=client, store=self.store,
        )
        self.assertEqual(result["status"], "complete")
        self.assertEqual(client.query.call_count, 2)
        self.assertEqual(self.store.membership_cursor()["market_refresh_pending"], False)
        import json
        snapshot = json.loads((self.store.root / "market" / "2026-12-18.json").read_text(encoding="utf-8"))
        self.assertEqual(len(snapshot["raw_batches"]), 2)



    def test_bootstrap_coverage_is_preserved_when_first_day_quota_is_used(self):
        first = self.fake_client(bootstrap_partial_payload())
        initial = run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=1,
            client=first, store=self.store,
        )
        self.assertEqual(initial["status"], "membership_partial_market_deferred")
        self.assertIn(("industry", "BK001"), self.store.membership_current_keys())
        second = self.fake_client(second_board_membership_payload(), market_payload_for_boards(self.store.boards()))
        resumed = run_miaoxiang_market(
            "daily", trade_date="2026-12-19", daily_call_limit=2,
            client=second, store=self.store,
        )
        self.assertEqual(resumed["status"], "complete")
        self.assertIn("证券", second.query.call_args_list[0].args[0])
        self.assertNotIn("银行", second.query.call_args_list[0].args[0])
        self.assertEqual(len(self.store.membership_current_keys()), 2)

    def test_constituents_are_refreshed_again_on_the_next_collection_day(self):
        self.store.save_boards([{
            "board_type": "industry", "board_code": "BK001", "board_name": "银行"
        }])
        first = self.fake_client(membership_payload(), market_payload())
        run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=2,
            client=first, store=self.store,
        )
        second = self.fake_client(membership_payload(), market_payload())
        result = run_miaoxiang_market(
            "daily", trade_date="2026-12-19", daily_call_limit=2,
            client=second, store=self.store,
        )
        self.assertEqual(result["status"], "complete")
        self.assertEqual(second.query.call_count, 2)

    def test_collector_rejects_daily_quota_above_500(self):
        with self.assertRaises(ValueError):
            run_miaoxiang_market(
                "daily", trade_date="2026-12-18", daily_call_limit=501,
                client=self.fake_client(), store=self.store,
            )

    def test_daily_snapshot_is_idempotent_on_same_date(self):
        client = self.fake_client(bootstrap_payload(), market_payload())
        run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=2,
            client=client, store=self.store,
        )
        second_client = self.fake_client()
        result = run_miaoxiang_market(
            "daily", trade_date="2026-12-18", daily_call_limit=50,
            client=second_client, store=self.store,
        )
        self.assertEqual(second_client.query.call_count, 0)
        self.assertEqual(result["status"], "complete")


if __name__ == "__main__":
    unittest.main()
