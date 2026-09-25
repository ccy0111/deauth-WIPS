import unittest

from tools.detector_development_pipeline.detector import (
    ActiveRuleConfig,
    DetectionConfig,
    Detector,
    NormalizedEvent,
    RuleContext,
    RuleOutcome,
    RuleRegistry,
    Window,
)


class ConstantRule:
    rule_id = "test.constant"

    def evaluate(self, window: Window, context: RuleContext) -> RuleOutcome:
        score = float(context.options["score"])
        return RuleOutcome(
            available=True,
            score=score,
            activated=score > 0,
            evidence={
                "event_count": len(window.events),
                "deauth_count_threshold": context.deauth_count_threshold,
                "burst_gap_seconds": context.burst_gap_seconds,
            },
        )


def config(**overrides: object) -> DetectionConfig:
    values = {
        "config_schema_version": "2.0",
        "dataset_split_version": "split-v1",
        "feature_set_version": "features-v1",
        "rule_set_version": "rules-v1",
        "threshold_set_version": "thresholds-v2",
        "window_size": 1.0,
        "window_stride": 1.0,
        "deauth_count_threshold": 10,
        "burst_gap_seconds": 1.0,
        "warning_threshold": 0.5,
        "attack_threshold": 0.8,
        "persistence_windows": 1,
        "active_rules": (
            ActiveRuleConfig("test.constant", options={"score": 0.9}),
        ),
    }
    values.update(overrides)
    return DetectionConfig(**values)  # type: ignore[arg-type]


def event(record: str, time: float, source: str = "capture-a") -> NormalizedEvent:
    return NormalizedEvent("1.0", source, record, time, bssid="02:00:00:00:00:01")


class DetectorCoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.detector = Detector(RuleRegistry((ConstantRule(),)))

    def test_validates_grid_constraints(self) -> None:
        with self.assertRaises(ValueError):
            config(warning_threshold=0.8, attack_threshold=0.8).validate()
        with self.assertRaises(ValueError):
            config(window_size=1.0, window_stride=2.0).validate()
        with self.assertRaises(ValueError):
            config(window_size=1.0, burst_gap_seconds=2.0).validate()

    def test_window_score_and_contract_output_are_deterministic(self) -> None:
        events = [event("1", 10.1), event("2", 10.8)]
        first = self.detector.run(events, config(), "experiment-1")
        second = self.detector.run(events, config(), "experiment-1")

        self.assertEqual(first, second)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0].state.value, "ATTACK")
        self.assertEqual(first[0].normalized_score, 0.9)
        self.assertEqual(first[0].activated_rule_ids, ("test.constant",))
        self.assertEqual(first[0].evidence["test.constant"]["values"]["deauth_count_threshold"], 10)
        self.assertEqual(len(first[0].config_hash), 64)

    def test_persistence_is_isolated_by_source(self) -> None:
        events = [
            event("1", 10.1, "a"),
            event("2", 11.1, "a"),
            event("3", 12.1, "a"),
            event("1", 10.1, "b"),
            event("2", 11.1, "b"),
        ]
        results = self.detector.run(
            events,
            config(persistence_windows=2),
            "experiment-2",
        )
        states = [(result.source_id, result.window_start, result.state.value) for result in results]
        self.assertEqual(
            states,
            [
                ("a", 10.0, "WARNING"),
                ("a", 11.0, "ATTACK"),
                ("a", 12.0, "ATTACK"),
                ("b", 10.0, "WARNING"),
                ("b", 11.0, "ATTACK"),
            ],
        )

    def test_rejects_out_of_order_events_within_source(self) -> None:
        with self.assertRaisesRegex(ValueError, "not ordered"):
            self.detector.run(
                [event("2", 2.0), event("1", 1.0)], config(), "experiment-3"
            )

    def test_persistence_resets_across_empty_window_gap(self) -> None:
        results = self.detector.run(
            [event("1", 10.1), event("2", 12.1)],
            config(persistence_windows=2),
            "experiment-gap",
        )
        self.assertEqual(
            [result.state.value for result in results],
            ["WARNING", "WARNING"],
        )

    def test_missing_rule_is_always_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "missing_rule_policy='error'"):
            config(missing_rule_policy="skip").validate()
        with self.assertRaisesRegex(ValueError, "not registered"):
            self.detector.run(
                [event("1", 1.1)],
                config(
                    active_rules=(ActiveRuleConfig("not.registered"),),
                    missing_rule_policy="error",
                ),
                "experiment-5",
            )


if __name__ == "__main__":
    unittest.main()
