from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ashare.orchestration import run_receipts


class RunReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "ASHARE_RUN_ID": "123456789",
            "ASHARE_RUN_ATTEMPT": "2",
            "ASHARE_GITHUB_SHA": "a" * 40,
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.root_patch = patch.object(run_receipts, "results_root", side_effect=lambda namespace: self.root / namespace / "123456789")
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def test_receipt_verifies_exact_run_attempt_commit_and_snapshot_hash(self):
        snapshot = self.root / "snapshot.csv"
        snapshot.write_text("code,value\n000001,1\n", encoding="utf-8")
        receipt = run_receipts.record_collection_receipt(
            "daily_close", "2026-12-10", "daily_bars_main_sh", "PASS",
            {"snapshot_path": str(snapshot)},
        )
        verified = run_receipts.verify_collection_receipt(
            "daily_close", "2026-12-10", "daily_bars_main_sh"
        )
        self.assertEqual(receipt["run_attempt"], "2")
        self.assertEqual(verified["verification_status"], "VERIFIED")
        self.assertEqual(verified["status"], "PASS")

        snapshot.write_text("tampered", encoding="utf-8")
        tampered = run_receipts.verify_collection_receipt(
            "daily_close", "2026-12-10", "daily_bars_main_sh"
        )
        self.assertEqual(tampered["verification_status"], "SNAPSHOT_SHA256_MISMATCH")

    def test_record_receipt_freezes_hashes_for_all_artifact_fields(self):
        snapshot = self.root / "snapshot.csv"
        report = self.root / "report.html"
        extra = self.root / "chart.png"
        snapshot.write_text("snapshot", encoding="utf-8")
        report.write_text("report", encoding="utf-8")
        extra.write_bytes(b"chart")
        receipt = run_receipts.record_collection_receipt(
            "daily_close", "2026-12-10", "daily_bars_main_sh", "PASS",
            {
                "snapshot_path": str(snapshot),
                "report_path": str(report),
                "artifacts": [{"path": str(extra), "name": "chart"}],
            },
        )
        details = receipt["details"]
        self.assertEqual(details["snapshot_path_sha256"], run_receipts.file_sha256(snapshot))
        self.assertEqual(details["report_path_sha256"], run_receipts.file_sha256(report))
        self.assertEqual(details["artifacts"][0]["sha256"], run_receipts.file_sha256(extra))
        self.assertEqual(
            run_receipts.verify_collection_receipt(
                "daily_close", "2026-12-10", "daily_bars_main_sh"
            )["verification_status"],
            "VERIFIED",
        )

    def test_receipt_rejects_wrong_attempt_and_commit(self):
        run_receipts.record_collection_receipt(
            "daily_close", "2026-12-10", "market_context_1530", "PASS", {}
        )
        os.environ["ASHARE_RUN_ATTEMPT"] = "3"
        self.assertEqual(
            run_receipts.verify_collection_receipt(
                "daily_close", "2026-12-10", "market_context_1530"
            )["verification_status"],
            "RUN_ATTEMPT_MISMATCH",
        )
        os.environ["ASHARE_RUN_ATTEMPT"] = "2"
        os.environ["ASHARE_GITHUB_SHA"] = "b" * 40
        self.assertEqual(
            run_receipts.verify_collection_receipt(
                "daily_close", "2026-12-10", "market_context_1530"
            )["verification_status"],
            "COMMIT_SHA_MISMATCH",
        )

    def test_reused_existing_receipt_is_not_usable(self):
        snapshot = self.root / "old.csv"
        snapshot.write_text("old", encoding="utf-8")
        run_receipts.record_collection_receipt(
            "daily_close", "2026-12-10", "market_context_1530", "REUSED_EXISTING",
            {"snapshot_path": str(snapshot)},
        )
        result = run_receipts.verify_collection_receipt(
            "daily_close", "2026-12-10", "market_context_1530"
        )
        self.assertEqual(result["verification_status"], "COLLECTION_STATUS_NOT_USABLE")
        self.assertEqual(result["status"], "FAIL")

    def test_pass_receipt_without_any_snapshot_fails_closed(self):
        run_receipts.record_collection_receipt(
            "daily_close", "2026-12-10", "market_context_1530", "PASS", {}
        )
        result = run_receipts.verify_collection_receipt(
            "daily_close", "2026-12-10", "market_context_1530"
        )
        self.assertEqual(result["verification_status"], "RECEIPT_HAS_NO_ARTIFACTS")
        self.assertEqual(result["status"], "FAIL")

    def test_receipts_are_isolated_by_run_id_and_attempt(self):
        snapshot = self.root / "isolated.csv"
        snapshot.write_text("content", encoding="utf-8")
        run_receipts.record_collection_receipt(
            "daily_close", "2026-12-10", "daily_bars_main_sh", "PASS",
            {"snapshot_path": str(snapshot)},
        )
        first_path = run_receipts._receipt_path(
            "daily_close", "2026-12-10", "daily_bars_main_sh"
        )
        os.environ["ASHARE_RUN_ATTEMPT"] = "3"
        second_path = run_receipts._receipt_path(
            "daily_close", "2026-12-10", "daily_bars_main_sh"
        )
        self.assertNotEqual(first_path, second_path)
        self.assertIn("attempt-2", first_path.name)
        self.assertIn("attempt-3", second_path.name)

    def test_missing_market_receipt_is_verified_as_diagnostic_not_snapshot(self):
        audit = self.root / "sina_audit.json"
        audit.write_text('{"status":"MISSING"}', encoding="utf-8")
        receipt = run_receipts.record_collection_receipt(
            "afternoon_1440", "2026-12-09", "market_context_1440", "MISSING",
            {"report_path": str(audit), "source_status": "MISSING"},
        )
        verified = run_receipts.verify_market_context_receipt(
            "afternoon_1440", "2026-12-09", "1440"
        )
        self.assertEqual(receipt["status"], "MISSING")
        self.assertEqual(verified["verification_status"], "MARKET_SNAPSHOT_MISSING")
        self.assertEqual(verified["status"], "MISSING")
        self.assertFalse((verified.get("receipt") or {}).get("details", {}).get("snapshot_path"))

    def test_missing_market_receipt_cannot_claim_a_snapshot(self):
        audit = self.root / "sina_audit.json"
        snapshot = self.root / "old_market.csv"
        audit.write_text('{"status":"MISSING"}', encoding="utf-8")
        snapshot.write_text("old", encoding="utf-8")
        run_receipts.record_collection_receipt(
            "afternoon_1440", "2026-12-09", "market_context_1440", "MISSING",
            {"report_path": str(audit), "snapshot_path": str(snapshot)},
        )
        verified = run_receipts.verify_market_context_receipt(
            "afternoon_1440", "2026-12-09", "1440"
        )
        self.assertEqual(verified["verification_status"], "MISSING_RECEIPT_HAS_SNAPSHOT")
        self.assertEqual(verified["status"], "FAIL")

    def test_market_receipt_must_match_exact_date_version_file(self):
        market_file = self.root / "market_context" / "sina_sectors" / "daily" / "2026-12-10_1530.csv"
        market_file.parent.mkdir(parents=True)
        market_file.write_text("sector_type,sector_code\\nindustry,1\\n", encoding="utf-8")
        run_receipts.record_collection_receipt(
            "daily_close", "2026-12-10", "market_context_1530", "PASS",
            {"snapshot_path": str(market_file)},
        )
        with patch("ashare.analysis.data_access.market_snapshots.data_root", return_value=self.root):
            verified = run_receipts.verify_market_context_receipt(
                "daily_close", "2026-12-10", "1530"
            )
        self.assertEqual(verified["verification_status"], "VERIFIED")

    def test_market_receipt_rejects_a_different_snapshot_path(self):
        other = self.root / "old_snapshot.csv"
        other.write_text("old", encoding="utf-8")
        run_receipts.record_collection_receipt(
            "daily_close", "2026-12-10", "market_context_1530", "PASS",
            {"snapshot_path": str(other)},
        )
        with patch("ashare.analysis.data_access.market_snapshots.data_root", return_value=self.root):
            rejected = run_receipts.verify_market_context_receipt(
                "daily_close", "2026-12-10", "1530"
            )
        self.assertEqual(rejected["verification_status"], "MARKET_SNAPSHOT_PATH_MISMATCH")
        self.assertEqual(rejected["status"], "FAIL")

    def test_missing_attempt_or_commit_identity_fails_closed(self):
        # GitHub Actions always exports native identity variables. Clear both
        # the project-specific and native fallbacks to simulate truly missing
        # identity, rather than merely removing the preferred alias.
        os.environ.pop("ASHARE_RUN_ATTEMPT", None)
        with patch.dict(os.environ, {"GITHUB_RUN_ATTEMPT": ""}):
            missing_attempt = run_receipts.verify_collection_receipt(
                "daily_close", "2026-12-10", "market_context_1530"
            )
        self.assertEqual(missing_attempt["verification_status"], "INVALID_RUN_IDENTITY")

        os.environ["ASHARE_RUN_ATTEMPT"] = "2"
        os.environ.pop("ASHARE_GITHUB_SHA", None)
        with patch.dict(os.environ, {"GITHUB_SHA": ""}):
            missing_commit = run_receipts.verify_collection_receipt(
                "daily_close", "2026-12-10", "market_context_1530"
            )
        self.assertEqual(missing_commit["verification_status"], "INVALID_RUN_IDENTITY")

    def test_missing_receipt_fails_closed(self):
        result = run_receipts.verify_collection_receipt(
            "daily_close", "2026-12-10", "market_context_1530"
        )
        self.assertEqual(result["verification_status"], "MISSING_RECEIPT")
        self.assertEqual(result["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
