import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ashare.research.datasets.manifest import build_dataset_manifest
from ashare.research.diagnostics.data_quality import inspect_daily_records
from ashare.research.diagnostics.readiness import assess_readiness
from ashare.research.experiments.artifacts import build_artifact_manifest, write_artifact_manifest
from ashare.research.experiments.registry import start_experiment, finalize_experiment
from ashare.research.governance.promotion_gate import evaluate_promotion_readiness

class ResearchFoundationTests(unittest.TestCase):
    def test_manifest_hash_is_deterministic(self):
        args=dict(dataset_id="fixture", source_versions={"daily":"v1"}, boards=["main_sh"], start_date="2026-01-01", end_date="2026-01-02", data_families=["daily_bars"], point_in_time_policy="decision-date-only")
        self.assertEqual(build_dataset_manifest(**args).sha256(), build_dataset_manifest(**args).sha256())
    def test_diagnostics_are_read_only_and_readiness_blocks_duplicates(self):
        row=dict(date="2026-01-02", code="sh.600000", open=10, high=11, low=9, close=10.5, volume=100)
        result=inspect_daily_records([row, row])
        self.assertEqual(result["duplicate_code_date_rows"], 1)
        self.assertEqual(result["rows_modified"], 0)
        status=assess_readiness([{"board":"main_sh", **result}], required_boards=["main_sh"])
        self.assertEqual(status["status"], "BLOCKED")
        self.assertFalse(status["source_mutated"])
    def test_experiment_terminal_record_is_write_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            def isolated_root(run_id):
                path = Path(tmp) / run_id
                path.mkdir(parents=True, exist_ok=True)
                return path
            with patch("ashare.research.experiments.registry.research_root", side_effect=isolated_root):
                run=start_experiment("unit", metadata={})
                finalize_experiment(run, status="SUCCEEDED", metrics={"n":1})
                with self.assertRaises(FileExistsError): finalize_experiment(run, status="SUCCEEDED")
    def test_artifact_manifest_is_write_once_and_hashes_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"result.csv").write_text("a,b\\n1,2\\n", encoding="utf-8")
            self.assertEqual(build_artifact_manifest("exp", root, ["result.csv"])["artifact_count"], 1)
            write_artifact_manifest("exp", root, ["result.csv"])
            with self.assertRaises(FileExistsError): write_artifact_manifest("exp", root, ["result.csv"])
    def test_promotion_gate_never_activates_parameters(self):
        result=evaluate_promotion_readiness({})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["automatic_parameter_activation"])
        self.assertFalse(result["production_mutation_performed"])

if __name__ == "__main__": unittest.main()
