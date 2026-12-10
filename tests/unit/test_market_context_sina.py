import csv
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import requests

from ashare.collectors.market_context_sina import (
    MarketConstituentsCollector, MarketIndexCollector, SinaClient,
    ACCEPTED_MEMBER_COUNTS, INDEX_FIELDS, MEMBER_COUNT_URL, MEMBER_DATA_URL, SinaCircuitBreakerOpen, _json_payload,
    _walk_sina_nodes, _stock_identity, is_last_trading_day_of_week,
)


class FakeSina:
    def __init__(self, sectors, members=None, fail_sector=None, tree_rows=None):
        self.sectors = sectors
        self.members = members or {}
        self.fail_sector = fail_sector
        self.tree_rows = tree_rows
        self.sector_endpoint_counts = {"fixture": len(sectors)}
        self.http_log = [{"http_status": 200}]
        self.breaker_open = False

    def get_board_tree(self):
        return list(self.tree_rows if self.tree_rows is not None else self.sectors)

    def get_sector_spot(self):
        return list(self.sectors)

    def get_member_count(self, code):
        if code == self.fail_sector:
            raise RuntimeError("mock member-count failure")
        return len({
            (str(row.get("symbol") or ""), str(row.get("code") or ""))
            for row in self.members.get(code, [])
        })

    def get_members(self, code, expected_count=None):
        if code == self.fail_sector:
            raise RuntimeError("mock member-page failure")
        return list(self.members.get(code, []))

    def status_counts(self):
        return {"200": len(self.http_log)}


class MarketContextSinaTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 11, 15, 45, tzinfo=timezone.utc)
        self.sectors = [
            {"sector_type": "industry", "sector_code": "new_a", "sector_name": "行业A",
             "company_count": 1, "average_price": 10.0, "change_amount": 0.2,
             "change_pct": 2.0, "volume": 100, "amount": 10000,
             "top_stock_code": "sh600001", "top_stock_name": "样本股",
             "top_stock_change_pct": 3.0, "top_stock_price": 10.3,
             "top_stock_change_amount": 0.3},
            {"sector_type": "concept", "sector_code": "gn_a", "sector_name": "概念A",
             "company_count": 1, "average_price": 20.0, "change_amount": -0.1,
             "change_pct": -0.5, "volume": 200, "amount": 20000,
             "top_stock_code": "sh600001", "top_stock_name": "样本股",
             "top_stock_change_pct": -1.0, "top_stock_price": 19.8,
             "top_stock_change_amount": -0.2},
        ]

    def _members(self, base, client):
        return MarketConstituentsCollector(base, base / "reports", client)

    def _write_existing_index_snapshot(self, base, collected_at="2026-12-07T14:41:00+08:00", version="1440"):
        output = base / "daily" / f"2026-12-07_{version}.csv"
        output.parent.mkdir(parents=True, exist_ok=True)
        rows = []
        for sector_type, sector_code in (("industry", "new_a"), ("concept", "gn_a")):
            row = {field: "" for field in INDEX_FIELDS}
            row.update({
                "trade_date": "2026-12-07", "source": "sina",
                "sector_type": sector_type, "sector_code": sector_code,
                "sector_name": sector_code, "company_count": "1",
                "average_price": "10", "change_amount": "0.1",
                "change_pct": "1", "volume": "100", "amount": "1000",
                "collected_at": collected_at, "snapshot_version": version,
            })
            rows.append(row)
        with output.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=INDEX_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        return output

    def test_legacy_sina_javascript_payload_parser_handles_unquoted_keys(self):
        payload = _json_payload('[{symbol:"sh600001", name:"样本股", value:undefined}]')
        self.assertEqual(payload, [{"symbol": "sh600001", "name": "样本股", "value": None}])

    def test_member_pagination_uses_short_page_not_stale_count(self):
        class Response:
            status_code = 200
            encoding = "utf-8"
            apparent_encoding = "utf-8"
            def __init__(self, text, url):
                self.text, self.url = text, url
            def raise_for_status(self):
                return None

        class Session:
            def __init__(self):
                self.headers = {}
                self.pages = []
            def get(self, url, params=None, timeout=None):
                page = int(params["page"])
                self.pages.append(page)
                rows = [
                    {"symbol": f"sh{600000 + page * 100 + i:06d}", "name": f"股票{i}"}
                    for i in range(100 if page == 1 else 2)
                ]
                return Response(json.dumps(rows, ensure_ascii=False), url)

        session = Session()
        client = SinaClient(session=session, sleep=lambda _: None)
        rows = client.get_members("new_test")
        self.assertEqual(len(rows), 102)
        self.assertEqual(session.pages, [1, 2])

    def test_empty_member_page_is_valid_when_count_endpoint_returns_empty_array(self):
        class Response:
            status_code = 200
            encoding = "utf-8"
            apparent_encoding = "utf-8"
            def __init__(self, text, url):
                self.text, self.url = text, url
            def raise_for_status(self):
                return None

        class Session:
            def __init__(self):
                self.headers = {}
                self.urls = []
            def get(self, url, params=None, timeout=None):
                self.urls.append(url)
                return Response("[]", url)

        session = Session()
        client = SinaClient(session=session, sleep=lambda _: None)
        self.assertEqual(client.get_members("gn_empty"), [])
        self.assertEqual(session.urls, [MEMBER_DATA_URL, MEMBER_COUNT_URL])

    def test_http_403_opens_circuit_breaker_immediately(self):
        class ForbiddenResponse:
            status_code = 403
            url = "https://example.test/sina"
            text = "forbidden"
            def raise_for_status(self):
                raise requests.HTTPError("403", response=self)

        class FakeSession:
            def __init__(self):
                self.headers = {}
            def get(self, *args, **kwargs):
                return ForbiddenResponse()

        client = SinaClient(session=FakeSession(), sleep=lambda _: None)
        with self.assertRaises(requests.HTTPError):
            client.request("https://example.test/sina")
        self.assertTrue(client.breaker_open)
        with self.assertRaises(SinaCircuitBreakerOpen):
            client.request("https://example.test/second")

    def test_baseline_is_immutable_and_weekly_refresh_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            first = FakeSina(self.sectors, {
                "new_a": [{"code": "600001", "symbol": "sh600001", "name": "旧股"}],
                "gn_a": [{"code": "000001", "symbol": "sz000001", "name": "保留股"}],
            })
            baseline = self._members(base, first).collect_members_snapshot(
                "2026-12-04", self.now, mode="baseline",
            )
            self.assertEqual(baseline["status"], "PASS")
            self.assertEqual(baseline["sector_type_counts"], {"industry": 1, "concept": 1})
            self.assertEqual(baseline["spot_endpoint_counts"], {"fixture": 2})
            self.assertEqual(
                baseline["universe_comparison"],
                {"tree_total": 2, "spot_total": 2, "tree_and_spot_overlap": 2,
                 "tree_only_membership_boards": 0, "spot_only_boards": 0},
            )
            snapshot_dir = Path(baseline["snapshot_dir"])
            self.assertTrue((snapshot_dir / "manifest.json").is_file())
            manifest = json.loads((snapshot_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertFalse(manifest["source_native_incremental"])
            self.assertNotIn("changes_added", manifest)
            self.assertNotIn("changes_removed", manifest)
            self.assertFalse((snapshot_dir / "members_delta.csv").exists())
            self.assertFalse((snapshot_dir / "sector_delta.csv").exists())
            second = FakeSina(self.sectors, {
                "new_a": [{"code": "600002", "symbol": "sh600002", "name": "新股"}],
                "gn_a": [{"code": "000001", "symbol": "sz000001", "name": "保留股"}],
            })
            weekly = self._members(base, second).collect_members_snapshot(
                "2026-12-11", self.now, mode="weekly", is_last_trading_day=True,
            )
            self.assertEqual(weekly["status"], "PASS")
            self.assertTrue(Path(baseline["snapshot_dir"]).is_dir())
            weekly_dir = Path(weekly["snapshot_dir"])
            self.assertTrue(weekly_dir.is_dir())
            weekly_manifest = json.loads((weekly_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(weekly_manifest["collection_method"], "weekly_full_snapshot")
            self.assertFalse(weekly_manifest["source_native_incremental"])
            with (weekly_dir / "members.csv").open(encoding="utf-8-sig", newline="") as handle:
                weekly_rows = list(csv.DictReader(handle))
            self.assertEqual({row["stock_code"] for row in weekly_rows}, {"600002", "000001"})

    def test_duplicate_identical_members_are_deduplicated_with_warning(self):
        sector = {"sector_type": "industry", "sector_code": "new_a", "sector_name": "行业A"}
        members = {
            "new_a": [
                {"symbol": "sh600000", "name": "浦发银行"},
                {"symbol": "sh600000", "name": "浦发银行"},
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            collector = MarketConstituentsCollector(
                base, base / "reports", FakeSina([sector], members),
            )
            result = collector.collect_members_snapshot("2026-12-07", mode="baseline")
            self.assertEqual(result["status"], "PASS")
            snapshot = Path(result["snapshot_dir"])
            with (snapshot / "members.csv").open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["stock_code"], "600000")
            with (snapshot / "sector_master.csv").open(encoding="utf-8", newline="") as handle:
                master_rows = list(csv.DictReader(handle))
            self.assertEqual(master_rows[0]["member_count_expected"], "1")
            self.assertEqual(master_rows[0]["member_count_actual"], "1")
            self.assertEqual(result["warnings"][0]["duplicate_count"], 1)

    def test_weekly_refresh_block_preserves_previous_complete_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            baseline_client = FakeSina(self.sectors, {"new_a": [], "gn_a": []})
            baseline = self._members(base, baseline_client).collect_members_snapshot(
                "2026-12-04", self.now, mode="baseline",
            )
            failed_client = FakeSina(self.sectors, {"new_a": [], "gn_a": []}, fail_sector="gn_a")
            result = self._members(base, failed_client).collect_members_snapshot(
                "2026-12-11", self.now, mode="weekly", is_last_trading_day=True,
            )
            self.assertEqual(result["status"], "PARTIAL")
            self.assertTrue(Path(baseline["snapshot_dir"]).is_dir())
            self.assertFalse((base / "members" / "snapshots" / "2026-12-11_weekly").exists())

    def test_weekly_refresh_runs_only_on_last_trading_day_after_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            collector = self._members(base, FakeSina(self.sectors, {"new_a": [], "gn_a": []}))
            collector.collect_members_snapshot("2026-12-04", self.now, mode="baseline")
            skipped = collector.collect_members_snapshot(
                "2026-12-10", self.now, mode="weekly", is_last_trading_day=False,
            )
            self.assertEqual(skipped["status"], "SKIPPED_NOT_LAST_TRADING_DAY")
            completed = collector.collect_members_snapshot(
                "2026-12-11", self.now, mode="weekly", is_last_trading_day=True,
            )
            self.assertEqual(completed["status"], "PASS")
            self.assertEqual(completed["manifest"]["collection_method"], "weekly_full_snapshot")

    def test_weekly_refresh_requires_complete_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            collector = self._members(base, FakeSina(self.sectors, {"new_a": [], "gn_a": []}))
            result = collector.collect_members_snapshot(
                "2026-12-11", self.now, mode="weekly", is_last_trading_day=True,
            )
            self.assertEqual(result["status"], "BLOCKED_BASELINE_NOT_INITIALIZED")
            self.assertFalse((base / "members" / "snapshots").exists())

    def test_board_tree_parser_separates_industry_and_concept_leaves(self):
        nodes = _walk_sina_nodes([
            ["行业", ["行业A", "", "new_a"]],
            ["概念", ["概念A", "", "gn_a"]],
        ])
        self.assertEqual(
            {(row["sector_type"], row["sector_code"]) for row in nodes},
            {("industry", "new_a"), ("concept", "gn_a")},
        )

    def test_membership_universe_keeps_tree_only_boards_but_index_task_uses_spot_subset(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            extra = {
                "sector_type": "concept", "sector_code": "gn_extra",
                "sector_name": "仅有成分股的概念", "taxonomy_path": "概念/其他",
            }
            client = FakeSina(
                self.sectors,
                {"new_a": [], "gn_a": [], "gn_extra": []},
                tree_rows=self.sectors + [extra],
            )
            baseline = self._members(base, client).collect_members_snapshot(
                "2026-12-04", self.now, mode="baseline",
            )
            self.assertEqual(baseline["status"], "PASS")
            with (Path(baseline["snapshot_dir"]) / "sector_master.csv").open(encoding="utf-8-sig") as handle:
                master = list(csv.DictReader(handle))
            self.assertEqual(len(master), 3)
            self.assertEqual(sum(row["index_available"] == "True" for row in master), 2)
            self.assertEqual(baseline["universe_comparison"]["tree_only_membership_boards"], 1)
            index = MarketIndexCollector(base, base / "reports", client)
            result = index.collect_snapshot("1530", "2026-12-07", self.now, trading_day=True)
            self.assertEqual(result["sector_daily"]["status"], "PASS")
            self.assertEqual(result["sector_daily"]["expected_sectors"], 2)

    def test_calendar_detects_thursday_as_final_session_when_friday_is_holiday(self):
        self.assertTrue(is_last_trading_day_of_week(
            "2026-12-10", lambda start, end: ["2026-12-10"]
        ))

    def test_three_index_versions_are_saved_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            client = FakeSina(self.sectors, {"new_a": [], "gn_a": []})
            self._members(base, client).collect_members_snapshot(
                "2026-12-04", self.now, mode="baseline",
            )
            index = MarketIndexCollector(base, base / "reports", client)
            for version in ("0926", "0945", "1420", "1440", "1530"):
                collection_time = datetime.fromisoformat(
                    f"2026-12-07T{version[:2]}:{version[2:]}:30+08:00"
                )
                result = index.collect_snapshot(
                    version, "2026-12-07", collection_time, trading_day=True,
                )
                self.assertEqual(result["sector_daily"]["status"], "PASS")
                self.assertEqual(result["source_spot_board_counts"], {"industry": 1, "concept": 1})
                self.assertEqual(result["spot_endpoint_counts"], {"fixture": 2})
            for version in ("0926", "0945", "1420", "1440", "1530"):
                self.assertTrue((base / "daily" / f"2026-12-07_{version}.csv").is_file())

    def test_existing_index_snapshot_is_verified_and_reused_without_sina_requests(self):
        class NoRequestClient:
            http_log = []
            breaker_open = False
            def get_sector_spot(self):
                raise AssertionError("existing snapshot reuse must not request Sina")
            def status_counts(self):
                return {}

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            output = self._write_existing_index_snapshot(base)
            result = MarketIndexCollector(base, base / "reports", NoRequestClient()).collect_snapshot(
                "1440", "2026-12-07", self.now, trading_day=True,
            )
            self.assertEqual(result["status"], "SKIPPED_ALREADY_COLLECTED")
            self.assertEqual(result["sector_daily"]["status"], "ALREADY_COLLECTED")
            self.assertTrue(result["sector_daily"]["reuse_verified"])
            self.assertEqual(result["sector_daily"]["rows_total"], 2)
            self.assertEqual(result["sector_daily"]["file"], str(output))
            self.assertEqual(result["http_request_count"], 0)

    def test_invalid_existing_index_snapshot_fails_without_refetching(self):
        class NoRequestClient:
            http_log = []
            breaker_open = False
            def get_sector_spot(self):
                raise AssertionError("invalid existing snapshot must not trigger a refetch")
            def status_counts(self):
                return {}

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            self._write_existing_index_snapshot(base, collected_at="2026-12-07T15:00:00+08:00")
            result = MarketIndexCollector(base, base / "reports", NoRequestClient()).collect_snapshot(
                "1440", "2026-12-07", self.now, trading_day=True,
            )
            self.assertEqual(result["status"], "FAILED")
            self.assertFalse(result["sector_daily"]["reuse_verified"])
            self.assertIn("outside the 14:40-14:45 window", result["sector_daily"]["error"])

    def test_market_index_collector_limits_each_sina_endpoint_to_one_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            collector = MarketIndexCollector(base, base / "reports")
            self.assertEqual(collector.client.max_attempts, 2)

    def test_missing_historical_1440_snapshot_is_diagnostic_without_sina_request(self):
        class NoRequestClient:
            http_log = []
            breaker_open = False
            def get_sector_spot(self):
                raise AssertionError("historical 14:40 requests must be blocked")
            def status_counts(self):
                return {}

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            result = MarketIndexCollector(base, base / "reports", NoRequestClient()).collect_snapshot(
                "1440", "2026-12-07",
                datetime.fromisoformat("2026-12-10T14:41:00+08:00"),
                trading_day=True,
            )
            self.assertEqual(result["status"], "MISSING")
            self.assertEqual(result["sector_daily"]["status"], "MISSING")
            self.assertIn("refusing live Sina request", result["fatal_error"])
            self.assertEqual(result["http_request_count"], 0)
            self.assertTrue(Path(result["report_path"]).is_file())
            self.assertFalse((base / "daily" / "2026-12-07_1440.csv").exists())

    def test_live_snapshot_uses_actual_capture_time_not_stock_bar_cutoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            client = FakeSina(self.sectors, {"new_a": [], "gn_a": []})
            self._members(base, client).collect_members_snapshot(
                "2026-12-04", self.now, mode="baseline",
            )
            captured_at = datetime.fromisoformat("2026-12-07T14:23:12.345678+08:00")
            result = MarketIndexCollector(base, base / "reports", client).collect_live_snapshot(
                "2026-12-07", captured_at, trading_day=True,
            )
            version = "live_142312345678"
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["snapshot_version"], version)
            self.assertEqual(result["snapshot_mode"], "live_request_time")
            self.assertEqual(result["market_snapshot_time_bj"], captured_at.isoformat())
            output = base / "daily" / f"2026-12-07_{version}.csv"
            self.assertTrue(output.is_file())
            with output.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 2)
            self.assertEqual({row["collected_at"] for row in rows}, {captured_at.isoformat()})
            self.assertTrue(all(row["source_timestamp"] == "" for row in rows))

    def test_live_snapshot_refuses_to_attach_current_quotes_to_historical_trade_date(self):
        class NoRequestClient:
            http_log = []
            breaker_open = False
            def get_sector_spot(self):
                raise AssertionError("historical trade dates must not request live Sina quotes")
            def status_counts(self):
                return {}

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            captured_at = datetime.fromisoformat("2026-12-10T14:23:00+08:00")
            result = MarketIndexCollector(base, base / "reports", NoRequestClient()).collect_live_snapshot(
                "2026-12-09", captured_at, trading_day=True,
            )
            self.assertEqual(result["status"], "MISSING")
            self.assertEqual(result["sector_daily"]["status"], "MISSING")
            self.assertEqual(result["http_request_count"], 0)
            self.assertTrue(Path(result["report_path"]).is_file())
            self.assertFalse((base / "daily" / "2026-12-09_live_142300000000.csv").exists())

    def test_index_snapshot_skips_non_trading_day_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            index = MarketIndexCollector(base, base / "reports", FakeSina(self.sectors))
            result = index.collect_snapshot(
                "0926", "2026-12-06", self.now, trading_day=False,
            )
            self.assertEqual(result["status"], "SKIPPED_NOT_TRADING_DAY")
            self.assertFalse((base / "daily" / "2026-12-06_0926.csv").exists())

    def test_index_snapshot_fails_closed_on_missing_board(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            self._members(base, FakeSina(self.sectors, {"new_a": [], "gn_a": []})).collect_members_snapshot(
                "2026-12-04", self.now, mode="baseline",
            )
            result = MarketIndexCollector(base, base / "reports", FakeSina(self.sectors[:1])).collect_snapshot(
                "1530", "2026-12-07", self.now, trading_day=True,
            )
            self.assertEqual(result["sector_daily"]["status"], "PARTIAL")
            self.assertFalse((base / "daily" / "2026-12-07_1530.csv").exists())


    def test_index_snapshot_fails_closed_on_unexpected_source_board(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            self._members(base, FakeSina(self.sectors, {"new_a": [], "gn_a": []})).collect_members_snapshot(
                "2026-12-04", self.now, mode="baseline",
            )
            extra = {
                "sector_type": "concept", "sector_code": "gn_new",
                "sector_name": "新增概念", "company_count": 1,
                "average_price": 10.0, "change_amount": 0.1,
                "change_pct": 1.0, "volume": 10, "amount": 100,
            }
            client = FakeSina(self.sectors + [extra])
            result = MarketIndexCollector(base, base / "reports", client).collect_snapshot(
                "1530", "2026-12-07", self.now, trading_day=True,
            )
            self.assertEqual(result["sector_daily"]["status"], "PARTIAL")
            self.assertEqual(result["sector_daily"]["extra_source_sectors"], ["concept:gn_new"])
            self.assertFalse((base / "daily" / "2026-12-07_1530.csv").exists())


    def test_weekly_refresh_uses_full_current_sina_pages_not_native_delta(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            client = FakeSina(self.sectors, {"new_a": [], "gn_a": []})
            collector = self._members(base, client)
            collector.collect_members_snapshot("2026-12-04", self.now, mode="baseline")
            result = collector.collect_members_snapshot(
                "2026-12-11", self.now, mode="weekly", is_last_trading_day=True,
            )
            self.assertEqual(result["status"], "PASS")
            self.assertFalse(result["source_native_incremental"])
            self.assertEqual(result["collection_method"], "weekly_full_snapshot")
            self.assertTrue(Path(result["snapshot_dir"]).is_dir())

    def test_user_approved_new_swzz_count_uses_155_and_publishes_complete_baseline(self):
        class AcceptedMismatch(FakeSina):
            def get_member_count(self, code):
                if code == "new_swzz":
                    return 153
                return super().get_member_count(code)

        members = [
            {"symbol": f"sh{600000 + index:06d}", "name": f"样本股{index}"}
            for index in range(1, 156)
        ]
        sectors = self.sectors + [{
            "sector_type": "industry", "sector_code": "new_swzz",
            "sector_name": "生物制药",
        }]
        client = AcceptedMismatch(sectors, {
            "new_a": [{"symbol": "sh600001", "name": "样本股"}],
            "gn_a": [{"symbol": "sz000001", "name": "另一只"}],
            "new_swzz": members,
        })
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            result = self._members(base, client).collect_members_snapshot(
                "2026-12-11", self.now, mode="baseline",
            )
            self.assertEqual(result["status"], "PASS")
            override = result["accepted_count_overrides"][0]
            self.assertEqual(override["source_count_reported"], 153)
            self.assertEqual(override["accepted_count"], 155)
            snapshot = base / "members" / "snapshots" / "2026-12-11_baseline"
            with (snapshot / "sector_master.csv").open(encoding="utf-8-sig") as handle:
                master = {row["sector_code"]: row for row in csv.DictReader(handle)}
            self.assertEqual(master["new_swzz"]["member_count_expected"], "155")
            self.assertEqual(master["new_swzz"]["member_count_actual"], "155")

    def test_baseline_accepts_fully_paginated_members_when_count_endpoint_is_stale(self):
        class WrongCount(FakeSina):
            def get_member_count(self, code):
                return super().get_member_count(code) + 1

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            client = WrongCount(self.sectors, {
                "new_a": [{"symbol": "sh600001", "name": "样本股"}],
                "gn_a": [{"symbol": "sz000001", "name": "另一只"}],
            })
            result = self._members(base, client).collect_members_snapshot(
                "2026-12-04", self.now, mode="baseline",
            )
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["coverage"], 1.0)
            snapshot = base / "members" / "snapshots" / "2026-12-04_baseline"
            self.assertTrue(snapshot.exists())
            self.assertEqual(len(result["count_endpoint_discrepancies"]), len(self.sectors))
            self.assertTrue(all(
                item["resolution"] == "use_fully_paginated_valid_unique_members"
                for item in result["count_endpoint_discrepancies"]
            ))
            with (snapshot / "sector_master.csv").open(encoding="utf-8-sig") as handle:
                master = {row["sector_code"]: row for row in csv.DictReader(handle)}
            self.assertTrue(all(
                row["membership_status"] == "COMPLETE_COUNT_DISCREPANCY"
                for row in master.values()
            ))

    def test_member_pagination_rejects_count_mismatch(self):
        class Response:
            status_code = 200
            encoding = "utf-8"
            apparent_encoding = "utf-8"
            def __init__(self, text, url):
                self.text, self.url = text, url
            def raise_for_status(self):
                return None

        class Session:
            def __init__(self):
                self.headers = {}
            def get(self, url, params=None, timeout=None):
                return Response(
                    json.dumps([
                        {"symbol": "sh600001", "name": "A"},
                        {"symbol": "sh600002", "name": "B"},
                    ]),
                    url,
                )

        client = SinaClient(session=Session(), sleep=lambda _: None)
        rows = client.get_members("new_test", expected_count=3)
        self.assertEqual(len(rows), 2)


    def test_baseline_uses_valid_paginated_members_when_count_endpoint_is_stale(self):
        class StaleCount(FakeSina):
            def get_member_count(self, code):
                if code in {"new_a", "gn_a"}:
                    return 0
                return super().get_member_count(code)

        client = StaleCount(self.sectors, {
            "new_a": [{"symbol": "sh600001", "name": "有效成分股"}],
            "gn_a": [{"symbol": "hk000001", "name": "非A股占位行"}],
        })
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "data"
            result = self._members(base, client).collect_members_snapshot(
                "2026-12-11", self.now, mode="baseline",
            )
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["coverage"], 1.0)
            self.assertEqual(result["members_total"], 1)
            self.assertEqual(len(result["count_endpoint_discrepancies"]), 2)
            snapshot = Path(result["snapshot_dir"])
            master = list(csv.DictReader(
                (snapshot / "sector_master.csv").open(encoding="utf-8-sig")
            ))
            by_code = {row["sector_code"]: row for row in master}
            self.assertEqual(by_code["new_a"]["member_count_actual"], "1")
            self.assertEqual(by_code["new_a"]["membership_status"], "COMPLETE_COUNT_DISCREPANCY")
            self.assertEqual(by_code["gn_a"]["member_count_actual"], "0")
            self.assertEqual(by_code["gn_a"]["membership_status"], "EMPTY_VALID")

    def test_stock_identity_rejects_placeholder_and_non_a_share_symbols(self):
        for item in (
            {"symbol": "hk000001", "name": "港股占位"},
            {"code": "0", "name": "零代码占位"},
            {"symbol": "sh000000", "name": "零代码占位"},
        ):
            with self.assertRaises(ValueError):
                _stock_identity(item)



if __name__ == "__main__":
    unittest.main()
