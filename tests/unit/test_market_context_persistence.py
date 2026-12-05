"""Offline persistence contract tests for the Eastmoney market-context collector."""
import csv
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ashare.collectors.market_context import MarketContextCollector


class SequenceClock:
    def __init__(self, start):
        self.current = start

    def __call__(self):
        value = self.current
        self.current += timedelta(seconds=1)
        return value


class MarketContextPersistenceTests(unittest.TestCase):
    def _fixture_fetcher(self, close="11", flow="100"):
        def fetch(url):
            parsed = urlparse(url)
            query = parse_qs(parsed.query)
            if parsed.path.endswith("/clist/get"):
                fs = query.get("fs", [""])[0]
                if "t:2" in fs:
                    if query.get("fields") == ["f12,f14"]:
                        return {"data": {"total": 1, "diff": [{"f12": "BK001", "f14": "行业一"}]}}
                    return {"data": {"total": 1, "diff": [{"f12": "600000", "f13": "1", "f14": "示例股"}]}}
                if "t:3" in fs:
                    if query.get("fields") == ["f12,f14"]:
                        return {"data": {"total": 1, "diff": [{"f12": "BK002", "f14": "概念一"}]}}
                    return {"data": {"total": 1, "diff": [{"f12": "000001", "f13": "0", "f14": "示例股二"}]}}
                if fs.startswith("b:"):
                    code = fs.split(":", 1)[1].split()[0]
                    stock = "600000" if code == "BK001" else "000001"
                    name = "示例股" if code == "BK001" else "示例股二"
                    return {"data": {"total": 1, "diff": [{"f12": stock, "f13": "1", "f14": name}]}}
            if "/fflow/" in parsed.path:
                return {"data": {"klines": [f"2026-12-04,{flow},2,3,4,5,6"]}}
            if parsed.path.endswith("/kline/get"):
                return {"data": {"klines": [f"2026-12-04,10,{close},12,9,1000,2000,3,4,1,2"]}}
            raise AssertionError(f"Unexpected fixture URL: {url}")
        return fetch

    def test_collector_persists_daily_flow_members_master_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collector = MarketContextCollector(
                fetch_json=self._fixture_fetcher(),
                sleep=lambda _seconds: None,
                data_dir=root / "data",
                report_dir=root / "reports",
                clock=SequenceClock(datetime(
                    2026, 12, 5, 18, 0, 1,
                    tzinfo=timezone(timedelta(hours=8)),
                )),
            )
            now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
            result = collector.collect(
                "2026-12-04", "2026-12-04", ["2026-12-04"], now=now
            )

            base = root / "data"
            master_files = list(base.glob("sector_master_snapshot_2026-12-05_*.csv"))
            self.assertEqual(len(master_files), 1)
            self.assertTrue(master_files[0].exists())
            self.assertTrue((base / "daily" / "2026-12-04.csv").exists())
            self.assertTrue((base / "capital_flow" / "2026-12-04.csv").exists())
            member_files = list((base / "members").glob("current_2026-12-05_*.csv"))
            self.assertEqual(len(member_files), 1)
            self.assertTrue(member_files[0].exists())
            self.assertTrue(Path(result["report_path"]).exists())

            with (base / "daily" / "2026-12-04.csv").open(encoding="utf-8-sig", newline="") as handle:
                daily_rows = list(csv.DictReader(handle))
            self.assertEqual(len(daily_rows), 2)
            self.assertEqual({row["close"] for row in daily_rows}, {"11"})
            self.assertTrue(all(row["snapshot_complete"] == "True" for row in daily_rows))
            self.assertTrue(all(row["snapshot_expected_count"] == "2" for row in daily_rows))
            self.assertTrue(all(row["snapshot_received_count"] == "2" for row in daily_rows))

            with (base / "capital_flow" / "2026-12-04.csv").open(encoding="utf-8-sig", newline="") as handle:
                flow_rows = list(csv.DictReader(handle))
            self.assertEqual(len(flow_rows), 2)
            self.assertTrue(all(row["source"] == "eastmoney_vendor_calculated" for row in flow_rows))
            self.assertTrue(all(row["snapshot_complete"] == "True" for row in flow_rows))

            with member_files[0].open(encoding="utf-8-sig", newline="") as handle:
                member_rows = list(csv.DictReader(handle))
            self.assertEqual(len(member_rows), 2)
            self.assertTrue(all(row["historical_membership"] == "False" for row in member_rows))
            # Every dataset records the response receipt time, not the batch start.
            self.assertEqual(len({row["collected_at"] for row in member_rows}), 2)
            with master_files[0].open(encoding="utf-8-sig", newline="") as handle:
                master_rows = list(csv.DictReader(handle))
            self.assertEqual(len(master_rows), 2)
            self.assertEqual(len({row["collected_at"] for row in master_rows}), 2)
            self.assertGreater(
                min(datetime.fromisoformat(row["collected_at"]) for row in master_rows),
                datetime.fromisoformat("2026-12-05T18:00:00+08:00"),
            )
            self.assertEqual(len({row["collected_at"] for row in daily_rows}), 2)
            self.assertEqual(len({row["collected_at"] for row in flow_rows}), 2)
            self.assertTrue(all(row["snapshot_complete"] == "True" for row in master_rows))
            self.assertTrue(all(row["membership_complete"] == "True" for row in master_rows))
            self.assertTrue(all(row["membership_reported_total"] == "1" for row in master_rows))
            self.assertEqual(result["sector_membership"]["status"], "PASS")
            self.assertEqual(result["sector_master"]["status"], "PASS")
            self.assertTrue(result["sector_daily"]["date_coverage"]["2026-12-04"]["complete"])

            report = json.loads(Path(result["report_path"]).read_text(encoding="utf-8"))
            self.assertEqual(report["sector_daily"]["files_saved"], 1)
            self.assertEqual(report["sector_capital_flow"]["files_saved"], 1)

    def test_partial_daily_and_membership_snapshots_are_not_marked_complete(self):
        base_fetch = self._fixture_fetcher()

        def partial_fetch(url):
            parsed = urlparse(url)
            query = parse_qs(parsed.query)
            payload = base_fetch(url)
            if query.get("fs", [""])[0].startswith("b:BK002"):
                payload = {"data": {"total": 2, "diff": [
                    {"f12": "000001", "f13": "0", "f14": "示例股二"},
                    {"f12": "INVALID", "f13": "0", "f14": "无效代码"},
                ]}}
            if parsed.path.endswith("/kline/get") and "BK001" in query.get("secid", [""])[0]:
                payload = {"data": {"klines": []}}
            return payload

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collector = MarketContextCollector(
                fetch_json=partial_fetch, sleep=lambda _seconds: None,
                data_dir=root / "data", report_dir=root / "reports",
            )
            result = collector.collect(
                "2026-12-04", "2026-12-04", ["2026-12-04"],
                now=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
            )
            self.assertEqual(result["sector_daily"]["status"], "PARTIAL")
            self.assertFalse((root / "data/daily/2026-12-04.csv").exists())
            partial_files = list((root / "data/daily").glob("2026-12-04_partial_*.csv"))
            self.assertEqual(len(partial_files), 1)
            with partial_files[0].open(encoding="utf-8-sig", newline="") as handle:
                partial_rows = list(csv.DictReader(handle))
            self.assertEqual(len(partial_rows), 1)
            self.assertEqual(partial_rows[0]["snapshot_expected_count"], "2")
            self.assertEqual(partial_rows[0]["snapshot_received_count"], "1")
            self.assertEqual(partial_rows[0]["snapshot_complete"], "False")
            self.assertEqual(result["sector_membership"]["status"], "PARTIAL")
            self.assertEqual(result["sector_master"]["status"], "PASS")
            master_files = list((root / "data").glob("sector_master_snapshot_2026-12-05_*.csv"))
            with master_files[0].open(encoding="utf-8-sig", newline="") as handle:
                master = list(csv.DictReader(handle))
            concept = next(row for row in master if row["sector_type"] == "concept")
            self.assertEqual(concept["membership_reported_total"], "2")
            self.assertEqual(concept["membership_unique_valid"], "1")
            self.assertEqual(concept["membership_complete"], "False")

    def test_universe_source_failure_writes_versioned_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collector = MarketContextCollector(
                fetch_json=lambda _url: (_ for _ in ()).throw(RuntimeError("source down")),
                sleep=lambda _seconds: None,
                data_dir=root / "data", report_dir=root / "reports",
            )
            result = collector.collect(
                "2026-12-04", "2026-12-04", ["2026-12-04"],
                now=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
            )
            self.assertEqual(result["sector_master"]["status"], "SOURCE_ERROR")
            self.assertEqual(result["sector_daily"]["status"], "NOT_ATTEMPTED")
            self.assertTrue(Path(result["report_path"]).is_file())
            self.assertEqual(len(list((root / "reports").glob("2026-12-05_*.json"))), 1)

    def test_invalid_sector_kline_is_reported_and_prevents_complete_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            valid_fetch = self._fixture_fetcher()

            def fetch(url):
                parsed = urlparse(url)
                query = parse_qs(parsed.query)
                if parsed.path.endswith("/kline/get") and query.get("secid") == ["90.BK001"]:
                    return {"data": {"klines": [
                        "2026-12-04,10,11,9,12,1000,2000,3,4,1,2"
                    ]}}
                return valid_fetch(url)

            collector = MarketContextCollector(
                fetch_json=fetch,
                sleep=lambda _seconds: None,
                data_dir=root / "data",
                report_dir=root / "reports",
            )
            result = collector.collect(
                "2026-12-04", "2026-12-04", ["2026-12-04"],
                now=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
            )
            daily = result["sector_daily"]
            self.assertEqual(daily["status"], "PARTIAL")
            self.assertEqual(daily["invalid_rows_count"], 1)
            self.assertEqual(daily["date_coverage"]["2026-12-04"]["invalid_sector_codes"], ["BK001"])
            self.assertFalse(daily["date_coverage"]["2026-12-04"]["complete"])

    def test_current_membership_endpoint_cannot_be_labelled_historically(self):
        collector = MarketContextCollector(
            fetch_json=lambda _url: self.fail("source must not be called"),
            sleep=lambda _seconds: None,
        )
        with self.assertRaises(ValueError):
            collector.collect(
                "2026-12-04", "2026-12-04", ["2026-12-04"],
                now=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
                snapshot_date="2026-12-04",
            )

    def test_existing_sector_files_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            for path, original in (
                (data / "sector_master_snapshot_2026-12-05_180000000000.csv", "original-master\n"),
                (data / "daily" / "2026-12-04.csv", "original-daily\n"),
                (data / "capital_flow" / "2026-12-04.csv", "original-flow\n"),
                (data / "members" / "current_2026-12-05_180000000000.csv", "original-members\n"),
            ):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(original, encoding="utf-8")

            collector = MarketContextCollector(
                fetch_json=self._fixture_fetcher(close="99", flow="999"),
                sleep=lambda _seconds: None,
                data_dir=data,
                report_dir=root / "reports",
            )
            collector.collect(
                "2026-12-04", "2026-12-04", ["2026-12-04"],
                now=datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc),
            )

            self.assertEqual(
                (data / "sector_master_snapshot_2026-12-05_180000000000.csv").read_text(encoding="utf-8"),
                "original-master\n",
            )
            self.assertEqual(
                (data / "daily" / "2026-12-04.csv").read_text(encoding="utf-8"),
                "original-daily\n",
            )
            self.assertEqual(
                (data / "capital_flow" / "2026-12-04.csv").read_text(encoding="utf-8"),
                "original-flow\n",
            )
            self.assertEqual(
                (data / "members" / "current_2026-12-05_180000000000.csv").read_text(encoding="utf-8"),
                "original-members\n",
            )


if __name__ == "__main__":
    unittest.main()
