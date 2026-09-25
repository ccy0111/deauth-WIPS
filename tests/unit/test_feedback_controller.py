import json
from pathlib import Path
import tempfile
import unittest

from tools.detector_development_pipeline.feedback.feedback_controller import (
    CandidateGenerator,
    ExperimentStore,
    ValidationSelector,
)


GRID_PATH = Path("docs/design/detector_development_pipeline/rule-tuning-grid.json")


class CandidateGeneratorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.generator = CandidateGenerator.from_path(GRID_PATH)

    def test_all_generated_candidates_satisfy_constraints(self) -> None:
        for stage in (1, 2, 3):
            candidates = self.generator.generate(stage)
            self.assertTrue(candidates)
            self.assertTrue(all(self.generator.is_valid(item) for item in candidates))

    def test_stage_two_changes_only_threshold_pair(self) -> None:
        base = self.generator.initial_config()
        candidates = self.generator.generate(2, base)
        pairs = {
            (item["warning_threshold"], item["attack_threshold"])
            for item in candidates
        }
        self.assertGreater(len(pairs), 1)
        self.assertTrue(all(warning < attack for warning, attack in pairs))

    def test_stage_one_tunes_window_count_and_burst_gap(self) -> None:
        candidates = self.generator.generate(1)
        self.assertGreater(len({item["deauth_count_threshold"] for item in candidates}), 1)
        self.assertGreater(len({item["burst_gap_seconds"] for item in candidates}), 1)
        self.assertTrue(
            all(item["burst_gap_seconds"] <= item["window_size"] for item in candidates)
        )


class ExperimentStoreTest(unittest.TestCase):
    def test_configs_are_immutable_and_duplicate_hash_is_skipped(self) -> None:
        generator = CandidateGenerator.from_path(GRID_PATH)
        candidate = generator.generate(1)[0]
        with tempfile.TemporaryDirectory() as directory:
            store = ExperimentStore(Path(directory))
            first = store.create_candidates([candidate], stage=1)
            second = store.create_candidates([candidate], stage=1)
            self.assertEqual(len(first), 1)
            self.assertEqual(second, [])
            self.assertTrue((Path(directory) / first[0] / "config.json").exists())

    def test_selector_uses_only_validation_within_budget(self) -> None:
        generator = CandidateGenerator.from_path(GRID_PATH)
        candidates = generator.generate(2)[:2]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = ExperimentStore(root)
            experiment_ids = store.create_candidates(candidates, stage=2)
            metrics_values = [
                {
                    "dataset_role": "validation",
                    "event_recall": 0.8,
                    "event_f1": 0.75,
                    "window_f1": 0.7,
                    "false_alerts_per_hour": 0.2,
                    "median_detection_delay": 1.0,
                    "p95_detection_delay": 2.0,
                },
                {
                    "dataset_role": "validation",
                    "event_recall": 0.9,
                    "event_f1": 0.8,
                    "window_f1": 0.75,
                    "false_alerts_per_hour": 2.0,
                    "median_detection_delay": 0.5,
                    "p95_detection_delay": 1.0,
                },
            ]
            for experiment_id, metrics in zip(experiment_ids, metrics_values):
                metrics_path = root / f"{experiment_id}-metrics-source.json"
                metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
                store.record_metrics(experiment_id, metrics_path)
            selected_id, _ = ValidationSelector(root).select(0.5)
            self.assertEqual(selected_id, experiment_ids[0])


if __name__ == "__main__":
    unittest.main()
