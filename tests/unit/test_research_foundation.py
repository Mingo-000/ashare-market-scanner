import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ashare.research.datasets.manifest import build_dataset_manifest
from ashare.research.diagnostics.data_quality import inspect_daily_records
from ashare.research.diagnostics.readiness import assess_readiness
from ashare.research.experiments.artifacts import build_artifact_manifest, write_artifact_manifest
from ashare.research.experiments.registry import start_experiment, finalize_experiment, fail_experiment
from ashare.research.runtime import fingerprint_source_files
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


    def test_event_cohorts_and_duplicate_guard(self):
        from ashare.research.events.sampling import build_event_cohorts
        rows=[{"date":"2026-01-02","board":"main_sh","code":"sh.600000"}]
        self.assertEqual(build_event_cohorts(rows)["event_count"],1)
        with self.assertRaises(ValueError): build_event_cohorts([rows[0],rows[0]])

    def test_execution_t_plus_one_and_limit_lock(self):
        from ashare.research.replay.execution import assess_daily_fill, ExecutionModel
        row={"open":10,"high":10,"low":10,"close":10,"volume":1000,"previous_close":11}
        self.assertEqual(assess_daily_fill("d1","d1",row,board="main_sh",side="SELL")["reason"],"T_PLUS_ONE_RESTRICTION")
        locked={"open":11,"high":11,"low":11,"close":11,"volume":1000,"previous_close":10}
        self.assertEqual(assess_daily_fill("d1","d2",locked,board="main_sh")["reason"],"one_price_limit_lock")
        partial=assess_daily_fill("d1","d2",{"open":10,"high":11,"low":9,"close":10,"volume":10},board="main_sh",model=ExecutionModel(max_participation_rate=.1),quantity=2)
        self.assertEqual(partial["status"],"PARTIAL_FILL")

    def test_walk_forward_windows_are_chronological(self):
        from ashare.research.evaluation.robustness import walk_forward_windows
        dates=[f"d{i:02d}" for i in range(20)]
        windows=walk_forward_windows(dates,train_size=5,validation_size=3,test_size=2,embargo=1)
        self.assertTrue(windows)
        self.assertLess(windows[0]["train"][-1],windows[0]["validation"][0])
        self.assertLess(windows[0]["validation"][-1],windows[0]["test"][0])
        with self.assertRaises(ValueError):
            walk_forward_windows(list(reversed(dates)),train_size=5,validation_size=3,test_size=2)

    def test_factor_quantiles_and_walk_forward_optimizer(self):
        from ashare.research.scoring.factors import factor_quantiles
        from ashare.research.optimization.walk_forward import evaluate_walk_forward
        q=factor_quantiles([{"x":i,"y":i*2} for i in range(10)],factor="x",outcome="y")
        self.assertEqual(q["sample_count"],10)
        result=evaluate_walk_forward([f"d{i:02d}" for i in range(12)],[{"x":1}],lambda c,d:{"n":len(d)},train_size=4,validation_size=2,test_size=2)
        self.assertTrue(result)
        self.assertFalse(result[0]["test_used_for_selection"])

    def test_prototype_registry_is_research_only(self):
        from ashare.research.strategy_lab.prototypes import Prototype, validate_prototype
        validate_prototype(Prototype("p","1","test",lambda x:x))
        with self.assertRaises(ValueError): validate_prototype(Prototype("p","1","test",lambda x:x,False))

    def test_point_in_time_membership_fails_closed(self):
        from ashare.research.regime_studies.point_in_time import require_point_in_time_membership
        with self.assertRaises(RuntimeError): require_point_in_time_membership([{"code":"a"}],as_of="2026-01-02")
        self.assertEqual(len(require_point_in_time_membership([{"code":"a","effective_from":"2025-01-01"}],as_of="2026-01-02")),1)

    def test_portfolio_ledger_and_drift_are_research_only(self):
        from ashare.research.portfolio.ledger import equal_weight_daily_ledger
        from ashare.research.monitoring.drift import compare_metric_windows, build_change_proposal
        ledger=equal_weight_daily_ledger([{"date":"d1","code":"a","net_return_pct":2},{"date":"d1","code":"b","net_return_pct":0}],top_n=2)
        self.assertAlmostEqual(ledger["total_return_pct"],1.0)
        self.assertEqual(compare_metric_windows([1,1],[2,2],tolerance=.5)["status"],"DRIFT_DETECTED")
        self.assertFalse(build_change_proposal(evidence={},proposed_change={})["production_mutation_performed"])

    def test_runtime_preparation_blocks_duplicates(self):
        from ashare.research.runtime import prepare_dataset
        row={"date":"2026-01-02","code":"sh.600000","open":10,"high":11,"low":9,"close":10.5,"volume":100}
        result=prepare_dataset(dataset_id="fixture",board_records={"main_sh":[row,row]},source_versions={"daily":"fixture"},start_date="2026-01-02",end_date="2026-01-02")
        self.assertEqual(result["readiness"]["status"],"BLOCKED")

    def test_runtime_rejects_empty_or_reversed_dataset_scope(self):
        from ashare.research.runtime import prepare_dataset
        with self.assertRaises(ValueError):
            prepare_dataset(dataset_id="empty",board_records={},source_versions={},start_date="2026-01-01",end_date="2026-01-02")
        with self.assertRaises(ValueError):
            prepare_dataset(dataset_id="reverse",board_records={"main_sh":[]},source_versions={},start_date="2026-01-03",end_date="2026-01-02")

    def test_optimizer_candidate_params_follow_strategy_parameter_contract(self):
        from ashare.research.strategies.formal_adapter import candidate_strategy_params
        p=candidate_strategy_params({"pattern":"either","vol_min":1.2,"vol_max":3.0,"shrink_max":.8,"dev_max":4.5,"upper_max":.3})
        self.assertEqual(p["today_vs_prevday_min"],1.2)
        self.assertEqual(p["today_vs_prevday_max"],3.0)
        with self.assertRaises(ValueError):
            candidate_strategy_params({"pattern":"none","vol_min":1,"vol_max":2,"shrink_max":1,"dev_max":6,"upper_max":.4})

    def test_formal_strategy_adapter_executes_daily_replay_candidate(self):
        from ashare.analysis.contracts import DataVersion, HistoricalReplayInput
        from ashare.analysis.daily_replay import analyze_daily_replay
        from ashare.research.strategies.formal_adapter import qualify_daily_replay_candidate
        rows=[
            {"date":f"2026-12-0{i}","open":c,"high":c+.2,"low":c-.2,"close":c,"volume":v}
            for i,(c,v) in enumerate([(10,1000),(9.9,1000),(9.8,1000),(9.7,700),(9.6,700)],start=1)
        ]
        rows.append({"date":"2026-12-06","open":9.7,"high":10.0,"low":9.5,"close":9.9,"volume":840})
        req=HistoricalReplayInput(DataVersion("2026-12-06","15:00","daily","fixture","AVAILABLE"),"main_sh","2026-12-06",rows)
        features,status=analyze_daily_replay(req)
        self.assertEqual(status,"features_ready")
        config={"pattern":"either","vol_min":1.1,"vol_max":3.5,"shrink_max":.85,"dev_max":6,"upper_max":.45}
        self.assertIsNotNone(qualify_daily_replay_candidate(features,config))

    def test_execution_cost_calculation_is_shared_by_replay_paths(self):
        from ashare.research.replay.execution import ExecutionModel, net_return_after_costs
        value=net_return_after_costs(10,11,model=ExecutionModel(slippage_bps=10))
        self.assertIsNotNone(value)
        self.assertGreater(value,0)
        self.assertIsNone(net_return_after_costs(0,11))

    def test_factor_rank_correlation_reports_monotonic_association(self):
        from ashare.research.scoring.factors import factor_rank_correlation
        result=factor_rank_correlation([{"x":i,"y":i*3} for i in range(5)],factor="x",outcome="y")
        self.assertAlmostEqual(result["spearman_rho"],1.0)

    def test_strategy_lab_runs_only_isolated_research_prototype(self):
        from ashare.research.strategy_lab.prototypes import Prototype, run_prototype
        prototype=Prototype("p","1","test",lambda row:row["x"]*2)
        result=run_prototype(prototype,[{"x":2},{"x":3}])
        self.assertEqual(result["results"],[4,6])
        self.assertFalse(result["production_mutation_performed"])

    def test_sector_relative_strength_uses_only_valid_point_in_time_members(self):
        from ashare.research.regime_studies.point_in_time import sector_relative_strength
        members=[
            {"code":"a","sector":"S1","effective_from":"2025-01-01","effective_to":"2026-12-31"},
            {"code":"b","sector":"S1","effective_from":"2025-01-01","effective_to":"2026-12-31"},
            {"code":"c","sector":"S2","effective_from":"2027-01-01"}
        ]
        result=sector_relative_strength(members,{"a":5,"b":1,"c":99},as_of="2026-12-07")
        self.assertEqual(result["sectors"]["S1"]["member_count"],2)
        self.assertNotIn("S2",result["sectors"])

    def test_portfolio_exposure_reports_concentration_and_strategy_overlap(self):
        from ashare.research.portfolio.ledger import exposure_summary
        result=exposure_summary([
            {"code":"a","board":"main_sh","strategy_id":"s1","market_value":60},
            {"code":"a","board":"main_sh","strategy_id":"s2","market_value":20},
            {"code":"b","board":"star","strategy_id":"s1","market_value":20}
        ])
        self.assertAlmostEqual(result["max_stock_concentration"],.8)
        self.assertEqual(result["overlapping_stock_count"],1)
        self.assertAlmostEqual(sum(result["board_weights"].values()),1.0)


    def test_source_file_fingerprint_changes_when_any_input_file_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "2026-01-02.csv"
            path.write_text("code,close\\n600000,10.0\\n", encoding="utf-8")
            sources = {"main_sh": {"2026-01-02": path}}
            first = fingerprint_source_files(sources)
            self.assertEqual(first["daily_source_file_count"], "1")
            self.assertEqual(len(first["daily_source_files_sha256"]), 64)
            path.write_text("code,close\\n600000,10.1\\n", encoding="utf-8")
            second = fingerprint_source_files(sources)
            self.assertNotEqual(first["daily_source_files_sha256"], second["daily_source_files_sha256"])
            self.assertNotEqual(first["daily_source_files_main_sh_sha256"], second["daily_source_files_main_sh_sha256"])

    def test_failed_and_cancelled_experiments_receive_terminal_records_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            def isolated_root(run_id):
                path = Path(tmp) / run_id
                path.mkdir(parents=True, exist_ok=True)
                return path
            with patch("ashare.research.experiments.registry.research_root", side_effect=isolated_root):
                failed = start_experiment("failure", metadata={})
                fail_experiment(failed, RuntimeError("simulated failure"))
                failed_record = json.loads((failed["output_dir"] / "completion.json").read_text(encoding="utf-8"))
                self.assertEqual(failed_record["status"], "FAILED")
                self.assertIsNone(fail_experiment(failed, RuntimeError("second failure")))

                cancelled = start_experiment("cancelled", metadata={})
                fail_experiment(cancelled, KeyboardInterrupt())
                cancelled_record = json.loads((cancelled["output_dir"] / "completion.json").read_text(encoding="utf-8"))
                self.assertEqual(cancelled_record["status"], "CANCELLED")


    def test_v3_entrypoint_has_required_research_lifecycle_dependencies(self):
        from ashare.research.optimization import daily_v3
        for name in ("prepare_dataset", "start_experiment", "finalize_experiment", "fail_experiment", "get_strategy"):
            self.assertTrue(callable(getattr(daily_v3, name)), name)


    def test_experiment_records_exact_bootstrap_source_sha_before_workflow_sha(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".source_sha").write_text("exact-bootstrap-sha", encoding="utf-8")
            with patch("ashare.research.experiments.registry.REPO_ROOT", root):
                with patch.dict("os.environ", {"GITHUB_SHA": "workflow-trigger-sha"}, clear=False):
                    from ashare.research.experiments.registry import _repository_commit_sha
                    self.assertEqual(_repository_commit_sha(), "exact-bootstrap-sha")
                from ashare.research.experiments.registry import _repository_commit_sha
                self.assertEqual(_repository_commit_sha(), "exact-bootstrap-sha")

if __name__ == "__main__": unittest.main()
