import json
from pathlib import Path
import tempfile
import unittest

from tools.detector_development_pipeline.orchestrator import OrchestratorPaths, StagedOrchestrator


GRID_PATH = Path("docs/design/detector_development_pipeline/rule-tuning-grid.json").resolve()


class FakeBackend:
    def __init__(self, false_alerts_per_hour=None):
        self.calls = []
        self.false_alerts_per_hour = false_alerts_per_hour

    def execute(self, experiment_id, config, dataset_role, output_dir):
        self.calls.append((experiment_id, dataset_role, dict(config)))
        score = 1.0 - abs(float(config["warning_threshold"]) - 0.5)
        return {
            "dataset_role": dataset_role,
            "window_precision": score,
            "window_recall": score,
            "window_f1": score,
            "event_precision": score,
            "event_recall": score,
            "event_f1": score,
            "false_alerts_per_hour": (
                1.0 - score
                if self.false_alerts_per_hour is None
                else self.false_alerts_per_hour
            ),
            "median_detection_delay": float(config["window_size"]),
            "p95_detection_delay": float(config["window_size"]),
        }


class PipelineOrchestratorTest(unittest.TestCase):
    def test_default_output_stays_inside_development_module(self):
        paths = OrchestratorPaths.defaults()
        expected = (
            paths.repository_root
            / "tools/detector_development_pipeline/artifacts/tuning/split-v1"
        )
        self.assertEqual(paths.output_root, expected)

    def test_rejects_every_candidate_above_false_alert_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            orchestrator = StagedOrchestrator(
                self._paths(root), FakeBackend(false_alerts_per_hour=2.0)
            )
            initial = orchestrator.generator.initial_config()
            orchestrator.generator.generate = lambda stage, base=None: [initial]
            self.assertEqual(orchestrator.false_alerts_per_hour_budget, 1.0)
            with self.assertRaisesRegex(RuntimeError, "false_alerts_per_hour_budget=1.0"):
                orchestrator._run_stage(1, None)

    def _paths(self, root):
        assignment = root / "assignment.csv"
        assignment.write_text("dataset_role,source_id\nvalidation,x\ntest,y\n", encoding="utf-8")
        return OrchestratorPaths(
            repository_root=root,
            grid=GRID_PATH,
            dataset_root=root,
            assignment=assignment,
            evaluation_policy=Path("docs/design/detector_development_pipeline/evaluation-policy-v1.json").resolve(),
            output_root=root / "output",
        )

    def test_runs_three_stages_and_final_test(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            backend = FakeBackend()
            result = StagedOrchestrator(self._paths(root), backend).run()
            self.assertEqual(result["status"], "completed")
            self.assertEqual([item["stage"] for item in result["stages"]], [1, 2, 3])
            self.assertEqual(backend.calls[-1][1], "test")
            self.assertTrue((root / "output/selected-config.json").exists())
            self.assertTrue((root / "output/result.json").exists())

    def test_completed_run_is_resumable_without_backend_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._paths(root)
            first = FakeBackend()
            StagedOrchestrator(paths, first).run()
            second = FakeBackend()
            result = StagedOrchestrator(paths, second).run()
            self.assertEqual(result["status"], "completed")
            self.assertEqual(second.calls, [])

    def test_every_experiment_records_json_contracts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = self._paths(root)
            StagedOrchestrator(paths, FakeBackend()).run()
            experiments = list((root / "output/stage-01/experiments").iterdir())
            self.assertTrue(experiments)
            for experiment in experiments:
                self.assertEqual(json.loads((experiment / "run.json").read_text())["status"], "completed")
                self.assertEqual(json.loads((experiment / "metrics.json").read_text())["dataset_role"], "validation")


if __name__ == "__main__":
    unittest.main()
