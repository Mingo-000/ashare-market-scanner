"""Offline persistence contract tests for the Eastmoney market-context collector."""
import csv
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ashare.collectors.market_context import MarketContextCollector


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
            )
            now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
            result = collector.collect(
                "2026-12-04", "2026-12-04", ["2026-12-04"], now=now
            )

            base = root / "data"
            self.assertTrue((base / "sector_master_snapshot_2026-12-05.csv").exists())
            self.assertTrue((base / "daily" / "2026-12-04.csv").exists())
            self.assertTrue((base / "capital_flow" / "2026-12-04.csv").exists())
            self.assertTrue((base / "members" / "current_2026-12-05.csv").exists())
            self.assertTrue(Path(result["report_path"]).exists())

            with (base / "daily" / "2026-12-04.csv").open(encoding="utf-8-sig", newline="") as handle:
                daily_rows = list(csv.DictReader(handle))
            self.assertEqual(len(daily_rows), 2)
            self.assertEqual({row["close"] for row in daily_rows}, {"11"})

            with (base / "capital_flow" / "2026-12-04.csv").open(encoding="utf-8-sig", newline="") as handle:
                flow_rows = list(csv.DictReader(handle))
            self.assertEqual(len(flow_rows), 2)
            self.assertTrue(all(row["source"] == "eastmoney_vendor_calculated" for row in flow_rows))

            with (base / "members" / "current_2026-12-05.csv").open(encoding="utf-8-sig", newline="") as handle:
                member_rows = list(csv.DictReader(handle))
            self.assertEqual(len(member_rows), 2)
            self.assertTrue(all(row["historical_membership"] == "False" for row in member_rows))

            report = json.loads(Path(result["report_path"]).read_text(encoding="utf-8"))
            self.assertEqual(report["sector_daily"]["files_saved"], 1)
            self.assertEqual(report["sector_capital_flow"]["files_saved"], 1)


    def test_daily_snapshots_keep_three_independent_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collector = MarketContextCollector(
                fetch_json=self._fixture_fetcher(),
                sleep=lambda _seconds: None,
                data_dir=root / "data",
                report_dir=root / "reports",
            )
            for version, hour, minute in (
                ("0926", 9, 26), ("1440", 14, 40), ("1530", 15, 30)
            ):
                result = collector.collect_snapshot(
                    version,
                    trade_date="2026-12-04",
                    now=datetime(2026, 12, 5, hour, minute, tzinfo=timezone.utc),
                )
                self.assertEqual(result["snapshot_version"], version)
                self.assertTrue((root / "data" / "daily" / f"2026-12-04_{version}.csv").is_file())
                self.assertTrue((root / "data" / "capital_flow" / f"2026-12-04_{version}.csv").is_file())
                self.assertTrue((root / "data" / "members" / f"current_2026-12-05_{version}.csv").is_file())
                self.assertTrue((root / "data" / f"sector_master_snapshot_2026-12-05_{version}.csv").is_file())
                self.assertTrue(Path(result["report_path"]).is_file())

            for version in ("0926", "1440", "1530"):
                with (root / "data" / "daily" / f"2026-12-04_{version}.csv").open(
                    encoding="utf-8-sig", newline=""
                ) as handle:
                    rows = list(csv.DictReader(handle))
                self.assertEqual(len(rows), 2)
                self.assertEqual({row["snapshot_version"] for row in rows}, {version})

    def test_daily_snapshot_rejects_unknown_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector = MarketContextCollector(
                fetch_json=self._fixture_fetcher(),
                sleep=lambda _seconds: None,
                data_dir=Path(tmp) / "data",
                report_dir=Path(tmp) / "reports",
            )
            with self.assertRaises(ValueError):
                collector.collect_snapshot("0927", trade_date="2026-12-04")

    def test_existing_sector_files_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            for path, original in (
                (data / "sector_master_snapshot_2026-12-05.csv", "original-master\n"),
                (data / "daily" / "2026-12-04.csv", "original-daily\n"),
                (data / "capital_flow" / "2026-12-04.csv", "original-flow\n"),
                (data / "members" / "current_2026-12-05.csv", "original-members\n"),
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
                (data / "sector_master_snapshot_2026-12-05.csv").read_text(encoding="utf-8"),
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
                (data / "members" / "current_2026-12-05.csv").read_text(encoding="utf-8"),
                "original-members\n",
            )


if __name__ == "__main__":
    unittest.main()
