import unittest

from ashare.providers.miaoxiang_batch import (
    MIAOXIANG_MAX_STOCKS_PER_REQUEST,
    build_board_constituent_queries,
    build_stock_quote_queries,
    chunk_stock_codes,
    estimate_request_count,
    normalize_stock_codes,
)


class MiaoxiangBatchPlannerTests(unittest.TestCase):
    def test_normalizes_and_deduplicates_codes_preserving_order(self):
        self.assertEqual(
            normalize_stock_codes(["600000.SH", "000001.SZ", "600000", "BJ.430001"]),
            ["600000", "000001", "430001"],
        )

    def test_quote_queries_use_at_most_500_unique_symbols(self):
        codes = [f"{i:06d}" for i in range(1, 502)]
        queries = build_stock_quote_queries(codes + [codes[0]])
        self.assertEqual(len(queries), 2)
        first_batch = queries[0].split("股票代码：", 1)[1].split("。", 1)[0].split("、")
        self.assertEqual(len(first_batch), MIAOXIANG_MAX_STOCKS_PER_REQUEST)
        self.assertIn(codes[-1], queries[-1])

    def test_empty_quote_universe_makes_no_request(self):
        self.assertEqual(build_stock_quote_queries([]), [])

    def test_rejects_invalid_codes_and_batch_size(self):
        with self.assertRaises(ValueError):
            chunk_stock_codes(["600000", "bad"])
        with self.assertRaises(ValueError):
            chunk_stock_codes(["600000"], 501)

    def test_board_queries_are_deduplicated_and_cached_boards_skipped(self):
        boards = [
            {"sector_type": "industry", "sector_code": "I1", "sector_name": "银行"},
            {"sector_type": "industry", "sector_code": "I1", "sector_name": "银行"},
            {"sector_type": "concept", "sector_code": "C1", "sector_name": "人工智能"},
        ]
        planned = build_board_constituent_queries(
            boards, known_membership_keys={("industry", "I1")}
        )
        self.assertEqual(len(planned), 1)
        self.assertEqual(planned[0]["board_type"], "concept")
        self.assertIn("人工智能", planned[0]["query"])

    def test_estimate_counts_board_refresh_and_deduplicated_quote_batches(self):
        boards = [{"board_code": "1"}, {"board_code": "2"}]
        codes = [f"{i:06d}" for i in range(1, 502)] + ["000001"]
        estimate = estimate_request_count(
            boards_to_refresh=boards, stock_codes=codes
        )
        self.assertEqual(estimate, {
            "board_constituent_calls": 2,
            "quote_calls": 2,
            "unique_stock_count": 501,
            "estimated_total_calls": 4,
        })


if __name__ == "__main__":
    unittest.main()
