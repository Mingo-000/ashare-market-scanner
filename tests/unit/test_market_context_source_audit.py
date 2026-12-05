"""Offline tests for the read-only market-context source audit."""
import unittest
from urllib.parse import parse_qs, urlparse

from ashare.diagnostics.market_context_sources import (
    clist_url,
    history_url,
    parse_history,
    parse_members,
    parse_sector_list,
    run_source_audit,
)


class MarketContextSourceAuditTests(unittest.TestCase):
    def test_url_contracts(self):
        raw_query = urlparse(clist_url("m:90+t:2+f:!50", "f12,f14")).query
        query = parse_qs(raw_query)
        self.assertIn("fs=m:90+t:2+f:!50", raw_query)
        self.assertEqual(query["fields"], ["f12,f14"])
        history = parse_qs(urlparse(history_url("1.000001", "20260901", "20261201")).query)
        self.assertEqual(history["secid"], ["1.000001"])
        self.assertEqual(history["beg"], ["20260901"])

    def test_parsers_keep_source_contract(self):
        sectors = parse_sector_list({"data": {"total": 1, "diff": [{"f12": "BK001", "f14": "行业", "f3": "1.2"}]}})
        self.assertEqual(sectors["sample_codes"], ["BK001"])
        members = parse_members({"data": {"total": 1, "diff": [{"f12": "600000", "f14": "示例股"}]}})
        self.assertEqual(members["rows_returned"], 1)
        history = parse_history({"data": {"code": "000001", "name": "指数", "klines": ["2026-12-01,..."]}})
        self.assertEqual(history["first_row"], "2026-12-01,...")

    def test_audit_uses_injected_transport_and_is_read_only(self):
        calls = []
        def fake_fetch(url):
            calls.append(url)
            query = parse_qs(urlparse(url).query)
            if "clist" in url:
                fs = query.get("fs", [""])[0]
                if fs.startswith("m:90"):
                    return {"data": {"total": 1, "diff": [{"f12": "BK001", "f14": "行业"}]}}
                return {"data": {"total": 0, "diff": []}}
            return {"data": {"code": query.get("secid", [""])[0], "name": "样本", "klines": ["row"]}}

        audit = run_source_audit(
            "20260901", "20261201", "2026-12-05", "2026-12-05T00:00:00Z",
            fetch_json=fake_fetch,
        )
        self.assertEqual(audit["verdict"], "PASS_ENDPOINT_FEASIBILITY")
        self.assertEqual(audit["failed_checks"], 0)
        self.assertEqual(audit["purpose"], "read_only_source_feasibility_audit_not_production_collection")
        self.assertEqual(len(calls), audit["successful_checks"])
        self.assertGreaterEqual(audit["successful_checks"], 11)

    def test_empty_sector_list_is_a_review_failure(self):
        audit = run_source_audit(
            "20260901", "20261201", "2026-12-05", "now",
            fetch_json=lambda _url: {"data": {"total": 0, "diff": []}},
        )
        self.assertEqual(audit["verdict"], "NEEDS_REVIEW")
        self.assertGreater(audit["failed_checks"], 0)


if __name__ == "__main__":
    unittest.main()
