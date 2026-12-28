import unittest

from ashare.providers.miaoxiang_batch import (
    DEFAULT_DAILY_CALL_LIMIT,
    MIAOXIANG_MAX_BOARDS_PER_REQUEST,
    build_all_board_constituent_query,
    build_all_board_market_query,
    build_board_market_queries,
    build_constituent_queries,
    plan_miaoxiang_daily_budget,
)


def board(kind, code, name):
    return {"sector_type": kind, "sector_code": code, "sector_name": name}


class MiaoxiangBoardPlannerTests(unittest.TestCase):
    def test_default_daily_limit_is_500_and_bootstrap_requests_full_market_catalog(self):
        self.assertEqual(DEFAULT_DAILY_CALL_LIMIT, 500)
        query = build_all_board_constituent_query()
        self.assertIn("全市场板块目录", query["query"])
        self.assertIn("全部行业板块目录", query["query"])
        self.assertIn("全部概念板块目录", query["query"])
        self.assertIn("不要查询任何证券所属", query["query"])
        self.assertNotIn("东方财富", query["query"])
        self.assertEqual(query["board_type"], "mixed")

    def test_all_board_market_snapshot_is_one_request(self):
        query = build_all_board_market_query()
        self.assertIn("全部行业板块", query["query"])
        self.assertIn("全部概念板块", query["query"])
        self.assertEqual(query["board_type"], "mixed")

    def test_market_queries_batch_each_board_type_and_deduplicate(self):
        boards = [board("industry", "I1", "银行"), board("industry", "I1", "银行"), board("concept", "C1", "人工智能")]
        queries = build_board_market_queries(boards)
        self.assertEqual(len(queries), 1)
        self.assertEqual(queries[0]["board_type"], "mixed")
        self.assertEqual(queries[0]["board_count"], 2)

    def test_market_queries_split_at_entity_resolution_safe_default_of_five(self):
        boards = [board("industry", f"I{i}", f"行业{i}") for i in range(11)]
        queries = build_board_market_queries(boards)
        self.assertEqual([q["board_count"] for q in queries], [5, 5, 1])
        self.assertIn("行业0行业1行业2行业3行业4", queries[0]["query"])
        self.assertNotIn("I0", queries[0]["query"])
        self.assertIn("最新行情", queries[0]["query"])

    def test_hard_request_ceiling_remains_500(self):
        boards = [board("industry", f"I{i}", f"行业{i}") for i in range(501)]
        queries = build_board_market_queries(boards, batch_size=500)
        self.assertEqual([q["board_count"] for q in queries], [500, 1])
        self.assertTrue(all(q["board_count"] <= MIAOXIANG_MAX_BOARDS_PER_REQUEST for q in queries))

    def test_constituent_queries_skip_cached_boards_and_batch_by_type(self):
        boards = [board("industry", "I1", "银行"), board("industry", "I2", "证券"), board("concept", "C1", "人工智能")]
        queries = build_constituent_queries(boards, known_membership_keys={("industry", "I1")})
        self.assertEqual(len(queries), 1)
        self.assertEqual(sum(q["board_count"] for q in queries), 2)
        self.assertIn("银行人工智能", queries[0]["query"])
        self.assertIn("成分详情", queries[0]["query"])
        self.assertNotIn("I1", str(queries))

    def test_daily_constituents_only_when_total_fits_quota(self):
        boards = [board("industry", "I1", "银行"), board("concept", "C1", "人工智能")]
        plan = plan_miaoxiang_daily_budget(boards=boards, daily_call_limit=1)
        self.assertEqual(plan["daily_market_calls"], 1)
        self.assertEqual(plan["constituent_refresh_calls"], 1)
        self.assertEqual(plan["constituent_schedule"], "market_deferred")
        plan = plan_miaoxiang_daily_budget(boards=boards, daily_call_limit=2)
        self.assertEqual(plan["constituent_schedule"], "daily")

    def test_large_weekend_membership_refresh_is_spread_over_days(self):
        boards = ([board("industry", f"I{i}", f"行业{i}") for i in range(501)] + [board("concept", "C1", "人工智能")])
        plan = plan_miaoxiang_daily_budget(boards=boards, daily_call_limit=1, batch_size=500)
        self.assertEqual(plan["constituent_schedule"], "weekend")
        self.assertEqual(plan["weekend_constituent_days_required"], 2)

    def test_daily_limit_cannot_exceed_500(self):
        with self.assertRaises(ValueError):
            plan_miaoxiang_daily_budget(boards=[], daily_call_limit=501)

    def test_invalid_board_is_rejected(self):
        with self.assertRaises(ValueError):
            build_board_market_queries([{"sector_type": "industry", "sector_code": "I1"}])


if __name__ == "__main__":
    unittest.main()
