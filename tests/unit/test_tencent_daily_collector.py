"""Offline regression tests for the Tencent-only 15:30 daily collector."""
import csv
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.collectors import tencent_daily as collector


class TencentDailyCollectorTests(unittest.TestCase):
    def test_limit_up_flag_uses_board_and_st_limit_rules(self):
        previous = {"close": "10.00"}
        main_row = {"close": "11.00", "name": "普通股份"}
        self.assertEqual(
            collector._limit_up_flag(main_row, previous, "main_sh"), "true"
        )
        st_row = {"close": "10.50", "name": "*ST风险"}
        self.assertEqual(
            collector._limit_up_flag(st_row, previous, "main_sh"), "true"
        )
        post_reform_st = {"close": "10.50", "name": "*ST风险", "date": "2026-12-17"}
        self.assertEqual(
            collector._limit_up_flag(post_reform_st, previous, "main_sh"), "false"
        )
        post_reform_limit = {"close": "11.00", "name": "*ST风险", "date": "2026-12-17"}
        self.assertEqual(
            collector._limit_up_flag(post_reform_limit, previous, "main_sh"), "true"
        )
        growth_row = {"close": "12.00", "name": "创业板样本"}
        self.assertEqual(
            collector._limit_up_flag(growth_row, previous, "chinext"), "true"
        )
        self.assertEqual(
            collector._limit_up_flag(main_row, None, "main_sh"), "unknown"
        )
        self.assertEqual(
            collector._limit_up_flag(main_row, previous, "main_sh", early_ipo_window=True),
            "unknown",
        )

    def test_symbol_mapping(self):
        self.assertEqual(collector._symbol({"code": "sh.600000"}), "sh600000")
        self.assertEqual(collector._symbol({"code": "sz.300001"}), "sz300001")

    def test_newfqkline_row_parses_amount_and_board_specific_volume_units(self):
        stock = {"code": "sh.600000", "name": "浦发银行"}
        parsed = collector._parse_row(
            ["2026-12-11", "10", "10.2", "10.5", "9.8", "1000", "0", "1.2", "10200"],
            "2026-12-11", stock,
        )
        self.assertEqual(parsed["volume"], "100000")
        self.assertEqual(parsed["amount"], "102000000")
        self.assertTrue(collector._valid_row(parsed, "2026-12-11", "sh.600000"))

        star_row = collector._parse_row(
            ["2026-12-11", "10", "10.2", "10.5", "9.8", "1000", "0", "1.2", "10200"],
            "2026-12-11", {"code": "sh.688001", "name": "华兴源创"},
        )
        self.assertEqual(star_row["volume"], "1000")
        self.assertEqual(star_row["amount"], "102000000")

    def test_historical_newfqkline_parser_extracts_amount_and_normalizes_volume(self):
        class FakeResponse:
            text = 'kline_day={"data":{"sh600000":{"day":[["2026-12-10","10","10.2","10.5","9.8","","0","1.2","10200"],["2026-12-11","10","10.2","10.5","9.8","1000","0","1.2","10200"]]}}};'

            def raise_for_status(self):
                return None

        seen = {}

        def fake_get(url, **kwargs):
            seen["url"] = url
            seen.update(kwargs)
            return FakeResponse()

        stock = {"code": "sh.600000", "name": "浦发银行"}
        row = collector.fetch_historical_kline(stock, "2026-12-11", http_get=fake_get)
        self.assertEqual(seen["params"]["param"], "sh600000,day,,2026-12-11,640,")
        self.assertEqual(row["volume"], "100000")
        self.assertEqual(row["amount"], "102000000")
        self.assertTrue(collector._valid_row(row, "2026-12-11", "sh.600000"))

    def test_historical_kline_does_not_relabel_prior_bar_as_target(self):
        class FakeResponse:
            text = 'kline_day={"data":{"sz301611":{"day":[["2026-12-10","10","10.2","10.5","9.8","1000","0","1.2","10200"]]}}};'

            def raise_for_status(self):
                return None

        stock = {"code": "sz.301611", "name": "珂玛科技"}
        with self.assertRaisesRegex(ValueError, "last_available_date=2026-12-10"):
            collector.fetch_historical_kline(
                stock, "2026-12-11", http_get=lambda *args, **kwargs: FakeResponse()
            )

    def test_strict_unadjusted_history_does_not_mix_qfq_rows(self):
        class FakeResponse:
            text = 'kline_day={"data":{"sz000001":{"day":[["2026-12-10","10","10.2","10.5","9.8","1000","0","1.2","10200"]],"qfqday":[["2026-12-10","10","10.2","10.5","9.8","1000","0","1.2","10200"],["2026-12-11","10","10.2","10.5","9.8","1000","0","1.2","10200"]]}}};'

            def raise_for_status(self):
                return None

        rows = collector.fetch_historical_rows(
            {"code": "sz.000001", "name": "平安银行"},
            "2026-12-11",
            http_get=lambda *args, **kwargs: FakeResponse(),
            adjusted_fallback=False,
        )
        self.assertEqual(rows[-1]["date"], "2026-12-10")

    def test_historical_parser_falls_back_when_unadjusted_series_omits_target(self):
        class FakeResponse:
            text = 'kline_day={"data":{"sz301611":{"day":[["2026-12-10","10","10.2","10.5","9.8","1000","0","1.2","10200"]],"qfqday":[["2026-12-10","10","10.2","10.5","9.8","1000","0","1.2","10200"],["2026-12-11","10","10.2","10.5","9.8","1000","0","1.2","10200"]]}}};'

            def raise_for_status(self):
                return None

        stock = {"code": "sz.301611", "name": "珂玛科技"}
        row = collector.fetch_historical_kline(
            stock, "2026-12-11", http_get=lambda *args, **kwargs: FakeResponse()
        )
        self.assertEqual(row["date"], "2026-12-11")
        self.assertEqual(row["amount"], "102000000")

    def test_current_quote_parser_reads_real_amount_and_requires_close_timestamp(self):
        class FakeResponse:
            encoding = None

            def __init__(self, text):
                self.text = text

            def raise_for_status(self):
                return None

        fields = [""] * 50
        fields[1] = "浦发银行"
        fields[2] = "600000"
        fields[3] = "10.20"
        fields[5] = "10.00"
        fields[6] = "1000"
        fields[30] = "20261214150000"
        fields[33] = "10.50"
        fields[34] = "9.80"
        fields[36] = "1000"
        fields[37] = "10200"
        payload = "v_sh600000=\"" + "~".join(fields) + "\";"

        def fake_get(url, **kwargs):
            self.assertTrue(url.endswith("sh600000"))
            return FakeResponse(payload)

        stock = {"code": "sh.600000", "name": "浦发银行"}
        row = collector.fetch_current_quote(
            stock, "2026-12-14", http_get=fake_get, require_close=True
        )
        self.assertEqual(row["volume"], "100000")
        self.assertEqual(row["amount"], "102000000")
        self.assertEqual(row["close"], "10.20")

        fields[30] = "20261214145959"
        with self.assertRaisesRegex(ValueError, "not a closing snapshot"):
            collector.parse_quote_text(
                "v_sh600000=\"" + "~".join(fields) + "\";",
                stock, "2026-12-14", require_close=True,
            )

    def test_load_universe_requires_exact_date_baostock_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / "2026-12-14"
            snapshot.mkdir(parents=True)
            manifest = {
                "as_of_date": "2026-12-14",
                "source": "BaoStock query_all_stock",
                "files": {"star": {"stock_count": 1}},
            }
            (snapshot / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with (snapshot / "star.csv").open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.DictWriter(stream, fieldnames=["code", "name", "board"])
                writer.writeheader()
                writer.writerow({"code": "sh.688001", "name": "华兴源创", "board": "star"})
            current_file = root / "boards" / "star" / "universe.csv"
            current_file.parent.mkdir(parents=True)
            current_file.write_text(
                "code,name,board\nsh.688001,华兴源创,star\n", encoding="utf-8-sig"
            )
            (root / "universe" / "current_manifest.json").write_text(json.dumps({
                "as_of_date": "2026-12-14", "requested_trade_date": "2026-12-14",
                "source": "BaoStock query_all_stock",
                "files": {"star": {"path": "boards/star/universe.csv", "stock_count": 1}},
            }), encoding="utf-8")
            with (
                patch.object(collector, "universe_data_root", return_value=root),
                patch.dict(collector.MINIMUMS, {"star": 1}),
            ):
                stocks, info = collector.load_universe("star", "2026-12-14")
            self.assertEqual(len(stocks), 1)
            self.assertEqual(info["as_of_date"], "2026-12-14")
            self.assertEqual(info["age_days"], 0)
            self.assertFalse(info["universe_fallback"])
            self.assertEqual(info["source_provenance"], manifest["source"])

    def test_load_universe_rejects_other_date_snapshot_without_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / "2026-12-11"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(json.dumps({
                "as_of_date": "2026-12-11",
                "source": "BaoStock query_all_stock",
            }), encoding="utf-8")
            (root / "universe" / "current_manifest.json").write_text(json.dumps({
                "as_of_date": "2026-12-11", "requested_trade_date": "2026-12-11",
                "source": "BaoStock query_all_stock",
                "files": {"star": {"path": "boards/star/universe.csv", "stock_count": 1}},
            }), encoding="utf-8")
            with (
                patch.object(collector, "universe_data_root", return_value=root),
                patch.dict(collector.MINIMUMS, {"star": 1}),
            ):
                with self.assertRaisesRegex(RuntimeError, "target date mismatch"):
                    collector.load_universe("star", "2026-12-14")

    def test_load_universe_uses_previous_trading_day_and_reports_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / "2026-12-11"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(json.dumps({
                "as_of_date": "2026-12-11", "source": "BaoStock query_all_stock",
            }), encoding="utf-8")
            current_file = root / "boards" / "star" / "universe.csv"
            current_file.parent.mkdir(parents=True)
            current_file.write_text(
                "code,name,board" + chr(10) + "sh.688001,华兴源创,star" + chr(10),
                encoding="utf-8-sig",
            )
            (root / "universe" / "current_manifest.json").write_text(json.dumps({
                "as_of_date": "2026-12-11", "requested_trade_date": "2026-12-14",
                "universe_fallback": True, "source": "BaoStock query_all_stock",
                "files": {"star": {"path": "boards/star/universe.csv", "stock_count": 1}},
            }), encoding="utf-8")
            with (
                patch.object(collector, "universe_data_root", return_value=root),
                patch.dict(collector.MINIMUMS, {"star": 1}),
            ):
                stocks, info = collector.load_universe("star", "2026-12-14")
            self.assertEqual(len(stocks), 1)
            self.assertEqual(info["as_of_date"], "2026-12-11")
            self.assertEqual(info["requested_trade_date"], "2026-12-14")
            self.assertEqual(info["age_days"], 3)
            self.assertTrue(info["universe_fallback"])
            self.assertEqual(info["universe_relation"], "previous_trading_day_fallback")

    def test_load_universe_rejects_tencent_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "universe" / "daily" / "2026-12-14"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(json.dumps({
                "as_of_date": "2026-12-14",
                "source": "BaoStock query_all_stock",
                "files": {"star": {"stock_count": 1}},
            }), encoding="utf-8")
            (root / "universe" / "current_manifest.json").write_text(json.dumps({
                "as_of_date": "2026-12-14", "requested_trade_date": "2026-12-14",
                "source": "Tencent Finance qt.gtimg.cn batch quotes",
                "files": {"star": {"path": "boards/star/universe.csv", "stock_count": 1}},
            }), encoding="utf-8")
            with (
                patch.object(collector, "universe_data_root", return_value=root),
                patch.dict(collector.MINIMUMS, {"star": 1}),
            ):
                with self.assertRaisesRegex(RuntimeError, "requires a BaoStock-sourced universe"):
                    collector.load_universe("star", "2026-12-14")

    def test_fetch_stock_history_returns_seven_sessions_for_current_and_historical_dates(self):
        history_dates = [
            "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07",
            "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11",
            "2026-12-14",
        ]
        raw_rows = [
            [day, "10", "10.2", "10.5", "9.8", "1000", "0", "1.2", "10200"]
            for day in history_dates
        ]
        payload = "kline_day=" + json.dumps({
            "data": {"sh600000": {"day": raw_rows}}
        }) + ";"

        class FakeResponse:
            text = payload

            def raise_for_status(self):
                return None

        calls = []

        def fake_get(url, **kwargs):
            calls.append((url, kwargs))
            return FakeResponse()

        stock = {"code": "sh.600000", "name": "浦发银行"}
        real_datetime = collector.datetime

        class FrozenDateTime(real_datetime):
            @classmethod
            def now(cls, tz=None):
                return real_datetime(2026, 12, 14, 15, 30, tzinfo=tz)

        with patch.object(collector, "datetime", FrozenDateTime):
            current = collector.fetch_stock_history(stock, "2026-12-14", http_get=fake_get)
            historical = collector.fetch_stock_history(stock, "2026-12-11", http_get=fake_get)

        self.assertEqual(len(current["history_rows"]), 7)
        self.assertEqual(current["target_row"]["date"], "2026-12-14")
        self.assertEqual(current["history_rows"][0]["date"], "2026-12-04")
        self.assertEqual(current["target_row"]["amount"], "102000000")
        self.assertEqual(len(historical["history_rows"]), 7)
        self.assertEqual(historical["target_row"]["date"], "2026-12-11")
        self.assertEqual(historical["history_rows"][0]["date"], "2026-12-03")
        self.assertEqual(len(calls), 2)

    def test_collect_board_fails_fast_before_close_without_fetching(self):
        with tempfile.TemporaryDirectory() as tmp:
            results_root = Path(tmp) / "results"
            real_datetime = collector.datetime

            class FrozenDateTime(real_datetime):
                @classmethod
                def now(cls, tz=None):
                    return real_datetime(2026, 12, 14, 11, 30, tzinfo=tz)

            def should_not_load(*args, **kwargs):
                raise AssertionError("universe should not be loaded before close")

            with (
                patch.object(collector, "datetime", FrozenDateTime),
                patch.object(collector, "results_root", side_effect=lambda name: results_root / name / "88"),
                patch.object(collector, "load_universe", side_effect=should_not_load),
            ):
                with self.assertRaises(SystemExit):
                    collector.collect_board("star", "2026-12-14", workers=2)
            report_path = results_root / "board-daily-collection" / "88" / "star_tencent_report.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertIn("not final before 15:00", report["fatal_error"])

    def test_collector_retries_only_failed_stock_once_and_writes_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = root / "data" / "universe" / "daily" / "2026-12-11"
            snapshot.mkdir(parents=True)
            (snapshot / "manifest.json").write_text(
                json.dumps({"as_of_date": "2026-12-11", "source": "BaoStock query_all_stock"}),
                encoding="utf-8",
            )
            current_file = root / "data" / "boards" / "star" / "universe.csv"
            current_file.parent.mkdir(parents=True)
            with current_file.open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.DictWriter(stream, fieldnames=["code", "name", "board"])
                writer.writeheader()
                writer.writerows([
                    {"code": "sh.688001", "name": "华兴源创", "board": "star"},
                    {"code": "sh.688002", "name": "睿创微纳", "board": "star"},
                ])
            (root / "data" / "universe" / "current_manifest.json").write_text(json.dumps({
                "as_of_date": "2026-12-11", "requested_trade_date": "2026-12-11",
                "source": "BaoStock query_all_stock",
                "files": {"star": {"path": "boards/star/universe.csv", "stock_count": 2}},
            }), encoding="utf-8")
            with (snapshot / "star.csv").open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.DictWriter(stream, fieldnames=["code", "name", "board"])
                writer.writeheader()
                writer.writerows([
                    {"code": "sh.688001", "name": "华兴源创", "board": "star"},
                    {"code": "sh.688002", "name": "睿创微纳", "board": "star"},
                ])
            calls = {}
            lock = threading.Lock()

            def fake_fetch(stock, trade_date):
                code = stock["code"]
                with lock:
                    calls[code] = calls.get(code, 0) + 1
                    attempt = calls[code]
                if code == "sh.688001" and attempt == 1:
                    raise RuntimeError("temporary request failure")
                history_rows = [
                    {
                        "date": day, "code": code, "name": stock["name"],
                        "open": "10", "high": "11", "low": "9", "close": "10.5",
                        "volume": "1000", "amount": "10500",
                    }
                    for day in (
                        "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08",
                        "2026-12-09", "2026-12-10", "2026-12-11",
                    )
                ]
                return {"target_row": history_rows[-1], "history_rows": history_rows}

            results_root = root / "results"
            with (
                patch.object(collector, "data_root", return_value=root / "data"),
                patch.object(collector, "universe_data_root", return_value=root / "data"),
                patch.object(collector, "results_root", side_effect=lambda name: results_root / name / "77"),
                patch.dict(collector.MINIMUMS, {"star": 1}),
            ):
                result = collector.collect_board(
                    "star", "2026-12-11", workers=2, fetcher=fake_fetch
                )

            self.assertEqual(result["verdict"], "PASS_100_PERCENT_COVERAGE")
            self.assertEqual(calls["sh.688001"], 2)
            self.assertEqual(calls["sh.688002"], 1)
            self.assertEqual(result["max_observed_requests_per_stock"], 2)
            report_path = results_root / "board-daily-collection" / "77" / "star_tencent_report.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["source"], "Tencent Finance newfqkline daily bars with native turnover amount")
            target = root / "data" / "boards" / "star" / "daily" / "2026-12-11.csv"
            with target.open(newline="", encoding="utf-8-sig") as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 2)
            for day in ("2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"):
                prior_path = root / "data" / "boards" / "star" / "daily" / f"{day}.csv"
                with prior_path.open(newline="", encoding="utf-8-sig") as stream:
                    self.assertEqual(len(list(csv.DictReader(stream))), 2)
            self.assertEqual(len(result["historical_sessions_persisted"]), 6)

    def test_active_collector_has_no_baostock_import(self):
        source = Path(collector.__file__).read_text(encoding="utf-8")
        self.assertNotIn("import baostock", source)
        self.assertNotIn("ashare.providers.baostock", source)


if __name__ == "__main__":
    unittest.main()
