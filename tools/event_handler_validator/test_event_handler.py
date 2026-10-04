"""Unit tests derived from the Event Handler architecture specification."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from contracts import (
    AttackRecord,
    ComponentFailure,
    DetectionEvidence,
    DetectionResult,
    DetectionState,
    FailureSource,
)
from event_handler import AttackStateTracker, EventHandler, LogWriter


EVIDENCE = DetectionEvidence(
    raw_deauth_count=3,
    deduplicated_deauth_count=3,
    duplicate_retry_count=0,
    maximum_burst_count=3,
)


def detection_result(
    *,
    window_end: float,
    state: DetectionState,
    source_id: str = "capture-session-test",
    group_key: str = "02:00:00:00:00:01",
) -> DetectionResult:
    """Build one valid detector result without real network identifiers."""

    return DetectionResult(
        source_id=source_id,
        window_start=window_end - 0.5,
        window_end=window_end,
        group_key=group_key,
        state=state,
        score=1.0 if state is DetectionState.ATTACK else 0.0,
        evidence=EVIDENCE,
    )


class RecordingLogWriter:
    def __init__(self, *, fail_attacks: bool = False, fail_failures: bool = False):
        self.attacks: list[AttackRecord] = []
        self.failures: list[ComponentFailure] = []
        self.fail_attacks = fail_attacks
        self.fail_failures = fail_failures

    def write_attack(self, record: AttackRecord) -> None:
        if self.fail_attacks:
            raise OSError("simulated attack record failure")
        self.attacks.append(record)

    def write_failure(self, failure: ComponentFailure) -> None:
        if self.fail_failures:
            raise OSError("simulated failure record failure")
        self.failures.append(failure)


class RecordingNotificationClient:
    def __init__(self, *, fail: bool = False):
        self.events = []
        self.fail = fail

    def send(self, event) -> None:
        if self.fail:
            raise OSError("simulated notification failure")
        self.events.append(event)


class AttackStateTransitionTests(unittest.TestCase):
    def test_initial_normal_and_warning_results_do_not_enter_attack(self) -> None:
        tracker = AttackStateTracker()

        for state in (DetectionState.NORMAL, DetectionState.WARNING):
            decision = tracker.register_result(
                detection_result(window_end=1.0, state=state)
            )
            self.assertFalse(decision.first_confirmation)
            self.assertFalse(decision.notification_due)

        self.assertFalse(tracker.is_attack_active("capture-session-test"))

    def test_threshold_aggregates_candidates_regardless_of_bssid(self) -> None:
        tracker = AttackStateTracker(attack_count_threshold=2)

        first = tracker.register_result(
            detection_result(
                window_end=1.0,
                state=DetectionState.ATTACK,
                group_key="02:00:00:00:00:01",
            )
        )
        second = tracker.register_result(
            detection_result(
                window_end=1.0,
                state=DetectionState.ATTACK,
                group_key="<missing>",
            )
        )

        self.assertFalse(first.first_confirmation)
        self.assertTrue(second.first_confirmation)
        self.assertTrue(second.notification_due)

    def test_candidate_exactly_one_second_old_is_included(self) -> None:
        tracker = AttackStateTracker(attack_count_threshold=2)
        tracker.register_result(
            detection_result(window_end=1.0, state=DetectionState.ATTACK)
        )

        decision = tracker.register_result(
            detection_result(window_end=2.0, state=DetectionState.ATTACK)
        )

        self.assertTrue(decision.first_confirmation)

    def test_candidate_older_than_one_second_is_not_included(self) -> None:
        tracker = AttackStateTracker(attack_count_threshold=2)
        tracker.register_result(
            detection_result(window_end=1.0, state=DetectionState.ATTACK)
        )

        decision = tracker.register_result(
            detection_result(window_end=2.001, state=DetectionState.ATTACK)
        )

        self.assertFalse(decision.first_confirmation)
        self.assertFalse(tracker.is_attack_active("capture-session-test"))

    def test_other_bssid_normal_does_not_clear_source_attack(self) -> None:
        tracker = AttackStateTracker()
        tracker.register_result(
            detection_result(window_end=1.0, state=DetectionState.ATTACK)
        )

        decision = tracker.register_result(
            detection_result(
                window_end=1.0,
                state=DetectionState.NORMAL,
                group_key="02:00:00:00:00:02",
            )
        )

        self.assertFalse(decision.first_confirmation)
        self.assertTrue(tracker.is_attack_active("capture-session-test"))

    def test_attack_returns_to_normal_after_five_unconfirmed_seconds(self) -> None:
        tracker = AttackStateTracker()
        tracker.register_result(
            detection_result(window_end=1.0, state=DetectionState.ATTACK)
        )

        tracker.register_result(
            detection_result(window_end=5.999, state=DetectionState.NORMAL)
        )
        self.assertTrue(tracker.is_attack_active("capture-session-test"))

        tracker.register_result(
            detection_result(window_end=6.0, state=DetectionState.NORMAL)
        )
        self.assertFalse(tracker.is_attack_active("capture-session-test"))

    def test_attack_after_recovery_is_a_new_incident(self) -> None:
        tracker = AttackStateTracker()
        tracker.register_result(
            detection_result(window_end=1.0, state=DetectionState.ATTACK)
        )
        tracker.register_result(
            detection_result(window_end=6.0, state=DetectionState.NORMAL)
        )

        decision = tracker.register_result(
            detection_result(window_end=6.25, state=DetectionState.ATTACK)
        )

        self.assertTrue(decision.first_confirmation)
        self.assertTrue(decision.notification_due)

    def test_sources_have_independent_state(self) -> None:
        tracker = AttackStateTracker()
        tracker.register_result(
            detection_result(
                window_end=1.0,
                state=DetectionState.ATTACK,
                source_id="capture-session-a",
            )
        )

        self.assertTrue(tracker.is_attack_active("capture-session-a"))
        self.assertFalse(tracker.is_attack_active("capture-session-b"))


class EventHandlerEventTests(unittest.TestCase):
    def make_handler(
        self,
        *,
        writer: RecordingLogWriter | None = None,
        client: RecordingNotificationClient | None = None,
    ):
        selected_writer = writer or RecordingLogWriter()
        selected_client = client or RecordingNotificationClient()
        stop_calls: list[None] = []
        handler = EventHandler(
            selected_writer,
            selected_client,
            lambda: stop_calls.append(None),
            utc_now_provider=lambda: "2026-10-01T00:00:00Z",
        )
        return handler, selected_writer, selected_client, stop_calls

    def test_attack_entry_writes_record_and_sends_notification(self) -> None:
        handler, writer, client, _ = self.make_handler()

        handler.handle_detection_result(
            detection_result(window_end=1.0, state=DetectionState.ATTACK)
        )

        self.assertEqual(len(writer.attacks), 1)
        self.assertEqual(writer.attacks[0].occurred_at, "2026-10-01T00:00:00Z")
        self.assertEqual(writer.attacks[0].source_id, "capture-session-test")
        self.assertEqual(writer.attacks[0].group_key, "02:00:00:00:00:01")
        self.assertEqual(len(client.events), 1)
        self.assertEqual(client.events[0].title, "공격이 탐지되었습니다")

    def test_continuing_attack_records_once_and_notifies_again_after_five_seconds(self) -> None:
        handler, writer, client, _ = self.make_handler()

        for window_end in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0):
            handler.handle_detection_result(
                detection_result(
                    window_end=window_end,
                    state=DetectionState.ATTACK,
                )
            )

        self.assertEqual(len(writer.attacks), 1)
        self.assertEqual(len(client.events), 2)

    def test_recovered_attack_creates_a_second_record_and_notification(self) -> None:
        handler, writer, client, _ = self.make_handler()
        handler.handle_detection_result(
            detection_result(window_end=1.0, state=DetectionState.ATTACK)
        )
        handler.handle_detection_result(
            detection_result(window_end=6.0, state=DetectionState.NORMAL)
        )
        handler.handle_detection_result(
            detection_result(window_end=6.25, state=DetectionState.ATTACK)
        )

        self.assertEqual(len(writer.attacks), 2)
        self.assertEqual(len(client.events), 2)

    def test_attack_record_failure_does_not_suppress_notification(self) -> None:
        writer = RecordingLogWriter(fail_attacks=True)
        handler, _, client, _ = self.make_handler(writer=writer)

        with self.assertLogs("event_handler.handler", level="ERROR"):
            handler.handle_detection_result(
                detection_result(window_end=1.0, state=DetectionState.ATTACK)
            )

        self.assertEqual(len(client.events), 1)

    def test_component_failure_is_recorded_notified_and_stops_monitoring(self) -> None:
        handler, writer, client, stop_calls = self.make_handler()
        failure = ComponentFailure(
            source=FailureSource.DETECTOR,
            occurred_at="2026-10-01T00:00:00Z",
            diagnostic_message="synthetic detector failure",
        )

        handler.handle_component_failure(failure)

        self.assertEqual(writer.failures, [failure])
        self.assertEqual(len(client.events), 1)
        self.assertEqual(client.events[0].title, "네트워크 감시가 중단되었습니다")
        self.assertEqual(stop_calls, [None])

    def test_failure_record_error_still_notifies_and_stops(self) -> None:
        writer = RecordingLogWriter(fail_failures=True)
        handler, _, client, stop_calls = self.make_handler(writer=writer)
        failure = ComponentFailure(
            source=FailureSource.PACKET_CAPTURE,
            occurred_at="2026-10-01T00:00:00Z",
            diagnostic_message="synthetic capture failure",
        )

        with self.assertLogs("event_handler.handler", level="ERROR"):
            handler.handle_component_failure(failure)

        self.assertEqual(len(client.events), 1)
        self.assertEqual(stop_calls, [None])

    def test_notification_error_still_stops_after_component_failure(self) -> None:
        client = RecordingNotificationClient(fail=True)
        handler, writer, _, stop_calls = self.make_handler(client=client)
        failure = ComponentFailure(
            source=FailureSource.DETECTOR,
            occurred_at="2026-10-01T00:00:00Z",
            diagnostic_message="synthetic detector failure",
        )

        with self.assertLogs("event_handler.handler", level="ERROR"):
            handler.handle_component_failure(failure)

        self.assertEqual(writer.failures, [failure])
        self.assertEqual(stop_calls, [None])


class ImmutableRecordTests(unittest.TestCase):
    def test_attack_and_failure_are_written_as_separate_complete_json_files(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            writer = LogWriter(
                attack_directory=root / "attacks",
                failure_directory=root / "failures",
            )
            attack = AttackRecord(
                occurred_at="2026-10-01T00:00:00Z",
                source_id="capture-session-test",
                group_key="02:00:00:00:00:01",
            )
            failure = ComponentFailure(
                source=FailureSource.DETECTOR,
                occurred_at="2026-10-01T00:00:01Z",
                diagnostic_message="synthetic detector failure",
            )

            attack_path = writer.write_attack(attack)
            failure_path = writer.write_failure(failure)

            self.assertEqual(
                json.loads(attack_path.read_text())["source_id"],
                attack.source_id,
            )
            self.assertEqual(
                json.loads(failure_path.read_text())["diagnostic_message"],
                failure.diagnostic_message,
            )
            self.assertEqual(list(root.rglob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
