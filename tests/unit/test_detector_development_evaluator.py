import unittest

from tools.detector_development_pipeline.evaluator import EvaluationPolicy, evaluate


class EvaluatorTest(unittest.TestCase):
    def setUp(self):
        self.truth = [
            {"source_id": "capture-a", "event_id": "attack-1", "start_time": 10.0, "end_time": 20.0, "label": "Deauth", "label_source": "fixture"}
        ]
        self.predictions = [
            {"source_id": "capture-a", "window_start": 0.0, "window_end": 5.0, "state": "NORMAL"},
            {"source_id": "capture-a", "window_start": 10.0, "window_end": 12.0, "state": "WARNING"},
            {"source_id": "capture-a", "window_start": 12.0, "window_end": 15.0, "state": "ATTACK"},
            {"source_id": "capture-a", "window_start": 15.0, "window_end": 18.0, "state": "ATTACK"},
            {"source_id": "capture-a", "window_start": 25.0, "window_end": 30.0, "state": "ATTACK"},
        ]

    def test_warning_views_and_event_metrics(self):
        result = evaluate(self.predictions, self.truth)
        views = result["metrics"]["window_views"]
        self.assertEqual(views["decided_only"]["true_positive"], 2)
        self.assertEqual(views["warning_as_normal"]["false_negative"], 1)
        self.assertEqual(views["warning_as_attack"]["true_positive"], 3)
        self.assertEqual(result["metrics"]["warning_rate"], 0.2)
        self.assertEqual(result["metrics"]["decision_coverage"], 0.8)
        event = result["metrics"]["event"]
        self.assertEqual(event["true_positive"], 1)
        self.assertEqual(event["false_positive"], 1)
        self.assertEqual(event["false_negative"], 0)
        self.assertEqual(event["median_detection_delay"], 2.0)

    def test_undefined_metrics_are_null_with_reason(self):
        result = evaluate(
            [{"source_id": "capture-a", "window_start": 0.0, "window_end": 1.0, "state": "NORMAL"}],
            [],
        )
        metrics = result["metrics"]["window"]
        self.assertIsNone(metrics["precision"])
        self.assertIsNone(metrics["recall"])
        self.assertIn("no positive", metrics["undefined_reasons"]["precision"])

    def test_overlap_policy_and_invalid_state(self):
        policy = EvaluationPolicy(minimum_truth_overlap_ratio=0.75)
        result = evaluate(
            [{"source_id": "capture-a", "window_start": 8.0, "window_end": 12.0, "state": "ATTACK"}],
            self.truth,
            policy,
        )
        self.assertEqual(result["metrics"]["window"]["false_positive"], 1)
        with self.assertRaises(ValueError):
            evaluate([{"source_id": "x", "window_start": 0, "window_end": 1, "state": "MAYBE"}], [])

    def test_point_truth_rows_are_merged_into_one_event(self):
        truth = [
            {"source_id": "capture-a", "start_time": 10.0, "end_time": 10.0, "label": "Deauth"},
            {"source_id": "capture-a", "start_time": 10.5, "end_time": 10.5, "label": "Deauth"},
        ]
        predictions = [
            {"source_id": "capture-a", "window_start": 9.0, "window_end": 11.0, "state": "ATTACK"}
        ]
        result = evaluate(predictions, truth)
        self.assertEqual(result["metrics"]["window"]["true_positive"], 1)
        self.assertEqual(result["metrics"]["event"]["true_positive"], 1)
        self.assertEqual(result["metrics"]["event"]["false_negative"], 0)


if __name__ == "__main__":
    unittest.main()
