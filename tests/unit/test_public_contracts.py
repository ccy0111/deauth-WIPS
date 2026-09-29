from dataclasses import FrozenInstanceError
import unittest

from contracts import (
    ATTACK_RECORD_DIRECTORY,
    FAILURE_RECORD_DIRECTORY,
    MISSING_GROUP_KEY,
    WIPSD_SYSTEMD_UNIT,
    AttackRecord,
    ComponentFailure,
    DetectionEvidence,
    DetectionResult,
    DetectionState,
    FailureSource,
    NormalizedEvent,
    NotificationEvent,
    decode_attack_record,
    decode_component_failure,
    encode_attack_record,
    encode_component_failure,
    notification_socket_path,
)


class NormalizedEventTests(unittest.TestCase):
    def test_constructs_schema_compatible_event(self) -> None:
        event = NormalizedEvent(
            source_id="capture-session-01",
            source_record_id="packet-0042",
            event_time=12.125,
            frame_type=0,
            frame_subtype=12,
            sa="02:00:00:00:00:01",
            da="02:00:00:00:00:02",
            bssid="02:00:00:00:00:03",
            sequence_number=42,
            retry=False,
        )

        self.assertEqual(event.frame_subtype, 12)
        with self.assertRaises(FrozenInstanceError):
            event.retry = True  # type: ignore[misc]

    def test_rejects_invalid_sequence_number(self) -> None:
        with self.assertRaises(ValueError):
            NormalizedEvent(
                source_id="session",
                source_record_id="record",
                event_time=1.0,
                frame_type=0,
                frame_subtype=12,
                sa=None,
                da=None,
                bssid=None,
                sequence_number=4096,
                retry=None,
            )


class DetectionResultTests(unittest.TestCase):
    def test_constructs_consistent_result(self) -> None:
        evidence = DetectionEvidence(
            raw_deauth_count=4,
            deduplicated_deauth_count=3,
            duplicate_retry_count=1,
            maximum_burst_count=3,
        )

        result = DetectionResult(
            source_id="capture-session-01",
            window_start=12.0,
            window_end=12.5,
            group_key="02:00:00:00:00:03",
            state=DetectionState.ATTACK,
            score=1.0,
            evidence=evidence,
        )

        self.assertIs(result.state, DetectionState.ATTACK)

    def test_rejects_inconsistent_evidence(self) -> None:
        with self.assertRaises(ValueError):
            DetectionEvidence(
                raw_deauth_count=4,
                deduplicated_deauth_count=3,
                duplicate_retry_count=0,
                maximum_burst_count=3,
            )

    def test_rejects_invalid_window_and_score(self) -> None:
        evidence = DetectionEvidence(0, 0, 0, 0)

        with self.assertRaises(ValueError):
            DetectionResult(
                "session",
                2.0,
                2.0,
                "<missing>",
                DetectionState.NORMAL,
                0.0,
                evidence,
            )
        with self.assertRaises(ValueError):
            DetectionResult(
                "session",
                2.0,
                2.5,
                "<missing>",
                DetectionState.NORMAL,
                1.1,
                evidence,
            )


class EventContractTests(unittest.TestCase):
    def test_constructs_attack_record(self) -> None:
        record = AttackRecord(
            occurred_at="2026-09-30T01:30:00Z",
            source_id="capture-session-01",
            group_key="02:00:00:00:00:03",
        )

        self.assertEqual(record.source_id, "capture-session-01")
        self.assertEqual(
            ATTACK_RECORD_DIRECTORY.as_posix(),
            "/var/lib/deauth-wips/records/attacks",
        )
        self.assertEqual(
            FAILURE_RECORD_DIRECTORY.as_posix(),
            "/var/log/deauth-wips/failures",
        )

    def test_attack_record_requires_timezone(self) -> None:
        with self.assertRaises(ValueError):
            AttackRecord(
                occurred_at="2026-09-30T01:30:00",
                source_id="session",
                group_key="<missing>",
            )

    def test_attack_record_json_round_trip(self) -> None:
        record = AttackRecord(
            occurred_at="2026-09-30T01:30:00Z",
            source_id="capture-session-01",
            group_key=MISSING_GROUP_KEY,
        )

        self.assertEqual(decode_attack_record(encode_attack_record(record)), record)
        with self.assertRaises(ValueError):
            decode_attack_record(
                '{"occurred_at":"2026-09-30T01:30:00Z",'
                '"source_id":"session","group_key":"<missing>",'
                '"unexpected":true}'
            )

    def test_constructs_component_failure(self) -> None:
        failure = ComponentFailure(
            source=FailureSource.PACKET_CAPTURE,
            occurred_at="2026-09-30T01:30:00Z",
            diagnostic_message="interface is unavailable",
        )

        self.assertIs(failure.source, FailureSource.PACKET_CAPTURE)
        self.assertEqual(
            decode_component_failure(encode_component_failure(failure)),
            failure,
        )

    def test_shared_runtime_values(self) -> None:
        self.assertEqual(WIPSD_SYSTEMD_UNIT, "wipsd.service")
        self.assertEqual(
            notification_socket_path(1000).as_posix(),
            "/run/user/1000/deauth-wips/notification.sock",
        )
        with self.assertRaises(ValueError):
            notification_socket_path(-1)

    def test_component_failure_requires_timezone(self) -> None:
        with self.assertRaises(ValueError):
            ComponentFailure(
                source=FailureSource.DETECTOR,
                occurred_at="2026-09-30T01:30:00",
                diagnostic_message="detector stopped",
            )

    def test_notification_requires_non_empty_content(self) -> None:
        self.assertEqual(
            NotificationEvent("공격이 탐지되었습니다", "네트워크 연결을 확인하세요").title,
            "공격이 탐지되었습니다",
        )
        with self.assertRaises(ValueError):
            NotificationEvent("", "body")


if __name__ == "__main__":
    unittest.main()
