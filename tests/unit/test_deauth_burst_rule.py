import unittest

from tools.detector_development_pipeline.detector import (
    DeauthBurstCountRule,
    NormalizedEvent,
    RuleContext,
    Window,
)


def event(
    record: str,
    timestamp: float,
    *,
    subtype: int = 12,
    sequence: int = 1,
    retry: bool = False,
) -> NormalizedEvent:
    return NormalizedEvent(
        schema_version="1.0",
        source_id="capture-a",
        source_record_id=record,
        event_time=timestamp,
        frame_type=0,
        frame_subtype=subtype,
        sa="02:00:00:00:00:01",
        da="02:00:00:00:00:02",
        bssid="02:00:00:00:00:01",
        sequence_number=sequence,
        retry=retry,
    )


def context(threshold: int = 3, gap: float = 0.1) -> RuleContext:
    return RuleContext(
        options={}, deauth_count_threshold=threshold, burst_gap_seconds=gap
    )


class DeauthBurstCountRuleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.rule = DeauthBurstCountRule()

    def test_activates_on_largest_burst_at_threshold(self) -> None:
        events = (
            event("1", 1.00, sequence=1),
            event("2", 1.05, sequence=2),
            event("3", 1.10, sequence=3),
            event("4", 1.50, sequence=4),
        )
        result = self.rule.evaluate(Window("capture-a", "bssid=x", 1, 2, events), context())
        self.assertTrue(result.activated)
        self.assertEqual(result.score, 1.0)
        self.assertEqual(result.evidence["maximum_burst_count"], 3)

    def test_retry_with_same_signature_is_not_counted_twice(self) -> None:
        events = (
            event("1", 1.00, sequence=7),
            event("2", 1.01, sequence=7, retry=True),
            event("3", 1.02, sequence=8),
        )
        result = self.rule.evaluate(Window("capture-a", "bssid=x", 1, 2, events), context())
        self.assertTrue(result.activated)
        self.assertAlmostEqual(result.score, 2 / 3)
        self.assertEqual(result.evidence["deduplicated_deauth_count"], 2)
        self.assertEqual(result.evidence["duplicate_retry_count"], 1)

    def test_reused_sequence_after_burst_gap_is_counted(self) -> None:
        events = (
            event("1", 1.00, sequence=7),
            event("2", 1.50, sequence=7, retry=True),
        )
        result = self.rule.evaluate(Window("capture-a", "bssid=x", 1, 2, events), context())
        self.assertEqual(result.evidence["deduplicated_deauth_count"], 2)
        self.assertEqual(result.evidence["duplicate_retry_count"], 0)

    def test_ignores_non_deauthentication_management_frames(self) -> None:
        events = (
            event("1", 1.00, subtype=10),
            event("2", 1.01, subtype=10),
            event("3", 1.02, subtype=10),
        )
        result = self.rule.evaluate(Window("capture-a", "bssid=x", 1, 2, events), context())
        self.assertFalse(result.activated)
        self.assertEqual(result.score, 0.0)
        self.assertEqual(result.evidence["raw_deauth_count"], 0)


if __name__ == "__main__":
    unittest.main()
