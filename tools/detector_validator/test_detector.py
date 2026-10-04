"""Unit tests derived from the real-time Detector specification."""

from __future__ import annotations

import unittest
from queue import Queue
from threading import Thread

from contracts import (
    ATTACK_COUNT_THRESHOLD,
    ATTACK_THRESHOLD,
    BURST_GAP_SECONDS,
    ComponentFailure,
    DEAUTH_COUNT_THRESHOLD,
    DetectionResult,
    DetectionState,
    FailureSource,
    NormalizedEvent,
    WARNING_THRESHOLD,
    WINDOW_SIZE,
    WINDOW_STRIDE,
)
from detector import Detector, DetectorWorker
from tools.detector_parameter_tuner.detector import detect as tune_detect
from tools.detector_parameter_tuner.models import (
    DetectorParams as TunerParams,
    NormalizedEvent as TunerEvent,
)


class ManualClock:
    def __init__(self, value: float = 0.0) -> None:
        self.value = value

    def __call__(self) -> float:
        return self.value


def event(
    event_time: float,
    record_id: str,
    *,
    source_id: str = "capture-session-test",
    bssid: str | None = "02:00:00:00:00:01",
    deauth: bool = True,
    retry: bool | None = False,
    sequence_number: int | None = None,
    sa: str | None = "02:00:00:00:00:02",
    da: str | None = "02:00:00:00:00:03",
) -> NormalizedEvent:
    return NormalizedEvent(
        source_id=source_id,
        source_record_id=record_id,
        event_time=event_time,
        frame_type=0 if deauth else 2,
        frame_subtype=12 if deauth else 0,
        sa=sa,
        da=da,
        bssid=bssid,
        sequence_number=sequence_number,
        retry=retry,
    )


def detections(outputs: tuple[DetectionResult | ComponentFailure, ...]):
    return [output for output in outputs if isinstance(output, DetectionResult)]


class DetectorRuleTests(unittest.TestCase):
    def test_non_deauthentication_group_produces_zero_normal_result(self) -> None:
        clock = ManualClock(0.0)
        detector = Detector(clock)
        detector.process_event(event(0.0, "frame-1", deauth=False))

        clock.value = 0.501
        results = detections(detector.advance_time())

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].state, DetectionState.NORMAL)
        self.assertEqual(results[0].score, 0.0)
        self.assertEqual(results[0].evidence.raw_deauth_count, 0)
        self.assertEqual(results[0].evidence.maximum_burst_count, 0)

    def test_retry_with_complete_seen_signature_is_deduplicated(self) -> None:
        clock = ManualClock(0.1)
        detector = Detector(clock)
        detector.process_event(event(0.0, "frame-1", sequence_number=7))
        detector.process_event(
            event(0.05, "frame-2", sequence_number=7, retry=True)
        )

        clock.value = 0.501
        result = detections(detector.advance_time())[0]

        self.assertEqual(result.evidence.raw_deauth_count, 2)
        self.assertEqual(result.evidence.deduplicated_deauth_count, 1)
        self.assertEqual(result.evidence.duplicate_retry_count, 1)

    def test_retry_with_incomplete_signature_is_preserved(self) -> None:
        clock = ManualClock(0.1)
        detector = Detector(clock)
        detector.process_event(
            event(0.0, "frame-1", sequence_number=None, retry=False)
        )
        detector.process_event(
            event(0.05, "frame-2", sequence_number=None, retry=True)
        )

        clock.value = 0.501
        result = detections(detector.advance_time())[0]

        self.assertEqual(result.evidence.deduplicated_deauth_count, 2)
        self.assertEqual(result.evidence.duplicate_retry_count, 0)

    def test_burst_gap_and_tuned_thresholds_create_attack_candidate(self) -> None:
        clock = ManualClock(0.2)
        detector = Detector(clock)
        detector.process_event(event(0.0, "frame-1", sequence_number=1))
        detector.process_event(event(0.05, "frame-2", sequence_number=2))
        detector.process_event(event(0.1, "frame-3", sequence_number=3))

        clock.value = 0.501
        result = detections(detector.advance_time())[0]

        self.assertEqual(result.evidence.maximum_burst_count, 3)
        self.assertEqual(result.score, 1.0)
        self.assertEqual(result.state, DetectionState.ATTACK)
        self.assertGreaterEqual(result.score, ATTACK_THRESHOLD)

    def test_attack_is_emitted_as_one_window_group_candidate(self) -> None:
        clock = ManualClock(0.2)
        detector = Detector(clock)
        for number, timestamp in enumerate((0.0, 0.05, 0.1), start=1):
            detector.process_event(
                event(timestamp, f"frame-{number}", sequence_number=number)
            )

        clock.value = 0.501
        outputs = detector.advance_time()

        self.assertEqual(len(outputs), 1)
        self.assertIsInstance(outputs[0], DetectionResult)
        self.assertEqual(outputs[0].state, DetectionState.ATTACK)

    def test_runtime_window_rules_match_parameter_tuner_core(self) -> None:
        source_events = [
            event(0.0, "1", sequence_number=1),
            event(0.05, "2", sequence_number=2),
            event(0.1, "3", sequence_number=3),
            event(0.25, "4", deauth=False, bssid=None),
        ]
        clock = ManualClock(0.25)
        detector = Detector(clock)
        runtime_results: list[DetectionResult] = []
        for source_event in source_events:
            runtime_results.extend(detections(detector.process_event(source_event)))
        clock.value = 1.001
        runtime_results.extend(detections(detector.advance_time()))

        tuner_events = [
            TunerEvent(**{
                field: getattr(source_event, field)
                for field in source_event.__dataclass_fields__
            })
            for source_event in source_events
        ]
        tuner_results = tune_detect(
            tuner_events,
            TunerParams(
                window_size=WINDOW_SIZE,
                window_stride=WINDOW_STRIDE,
                deauth_count_threshold=DEAUTH_COUNT_THRESHOLD,
                burst_gap_seconds=BURST_GAP_SECONDS,
                warning_threshold=WARNING_THRESHOLD,
                attack_threshold=ATTACK_THRESHOLD,
                attack_count_threshold=ATTACK_COUNT_THRESHOLD,
            ),
        )

        runtime_projection = [
            (
                result.window_start,
                result.window_end,
                result.group_key,
                result.state.value,
                result.score,
                result.evidence.raw_deauth_count,
                result.evidence.deduplicated_deauth_count,
                result.evidence.maximum_burst_count,
            )
            for result in runtime_results
        ]
        tuner_projection = [
            (
                result.window_start,
                result.window_end,
                result.group_key,
                result.state.value,
                result.score,
                result.evidence.raw_deauth_count,
                result.evidence.deduplicated_deauth_count,
                result.evidence.maximum_burst_count,
            )
            for result in tuner_results
        ]
        self.assertEqual(runtime_projection, tuner_projection)


class DetectorWindowTests(unittest.TestCase):
    def test_window_end_is_inclusive_and_finalized_only_after_end(self) -> None:
        clock = ManualClock(0.0)
        detector = Detector(clock)
        detector.process_event(event(0.0, "frame-1", sequence_number=1))

        clock.value = 0.5
        self.assertEqual(detector.advance_time(), ())
        detector.process_event(event(0.5, "frame-2", sequence_number=2))

        clock.value = 0.501
        result = detections(detector.advance_time())[0]
        self.assertEqual(result.window_start, 0.0)
        self.assertEqual(result.window_end, 0.5)
        self.assertEqual(result.evidence.raw_deauth_count, 2)

    def test_overlapping_windows_each_include_the_same_event(self) -> None:
        clock = ManualClock(0.25)
        detector = Detector(clock)
        detector.process_event(event(0.0, "frame-1", sequence_number=1))
        detector.process_event(event(0.25, "frame-2", sequence_number=2))

        clock.value = 0.501
        first = detections(detector.advance_time())
        clock.value = 0.751
        second = detections(detector.advance_time())

        self.assertEqual(first[0].window_start, 0.0)
        self.assertEqual(first[0].evidence.raw_deauth_count, 2)
        self.assertEqual(second[0].window_start, 0.25)
        self.assertEqual(second[0].evidence.raw_deauth_count, 1)

    def test_packet_silence_completes_nonempty_window_without_empty_outputs(self) -> None:
        clock = ManualClock(0.0)
        detector = Detector(clock)
        detector.process_event(event(0.0, "frame-1"))

        clock.value = 10.0
        first_outputs = detector.advance_time()
        second_outputs = detector.advance_time()

        self.assertEqual(len(detections(first_outputs)), 1)
        self.assertEqual(second_outputs, ())

    def test_late_event_does_not_reopen_completed_window(self) -> None:
        clock = ManualClock(0.0)
        detector = Detector(clock)
        detector.process_event(event(0.0, "frame-1", sequence_number=1))
        clock.value = 0.6
        detector.advance_time()

        outputs = detector.process_event(
            event(0.1, "late-frame", sequence_number=2)
        )
        clock.value = 1.0
        outputs += detector.advance_time()

        self.assertEqual(detections(outputs), [])

    def test_equal_timestamp_retry_processing_preserves_fifo_order(self) -> None:
        first_clock = ManualClock(0.0)
        original_first = Detector(first_clock)
        original_first.process_event(
            event(0.0, "original", sequence_number=9, retry=False)
        )
        original_first.process_event(
            event(0.0, "retry", sequence_number=9, retry=True)
        )
        first_clock.value = 0.501
        original_count = detections(original_first.advance_time())[
            0
        ].evidence.deduplicated_deauth_count

        second_clock = ManualClock(0.0)
        retry_first = Detector(second_clock)
        retry_first.process_event(
            event(0.0, "retry", sequence_number=9, retry=True)
        )
        retry_first.process_event(
            event(0.0, "original", sequence_number=9, retry=False)
        )
        second_clock.value = 0.501
        retry_count = detections(retry_first.advance_time())[
            0
        ].evidence.deduplicated_deauth_count

        self.assertEqual(original_count, 1)
        self.assertEqual(retry_count, 2)

    def test_close_discards_incomplete_windows(self) -> None:
        clock = ManualClock(0.0)
        detector = Detector(clock)
        detector.process_event(event(0.0, "frame-1"))

        detector.close()

        self.assertTrue(detector.closed)
        with self.assertRaises(RuntimeError):
            detector.advance_time()


class DetectorFailureTests(unittest.TestCase):
    def test_future_event_becomes_detector_component_failure(self) -> None:
        detector = Detector(ManualClock(0.0))

        outputs = detector.process_event(event(0.1, "future-frame"))

        self.assertEqual(len(outputs), 1)
        self.assertIsInstance(outputs[0], ComponentFailure)
        self.assertEqual(outputs[0].source, FailureSource.DETECTOR)
        self.assertTrue(detector.closed)

    def test_backwards_clock_becomes_detector_component_failure(self) -> None:
        clock = ManualClock(1.0)
        detector = Detector(clock)
        detector.advance_time()
        clock.value = 0.5

        outputs = detector.advance_time()

        self.assertEqual(len(outputs), 1)
        self.assertIsInstance(outputs[0], ComponentFailure)
        self.assertEqual(outputs[0].source, FailureSource.DETECTOR)
        self.assertTrue(detector.closed)


class DetectorWorkerTests(unittest.TestCase):
    def test_worker_forwards_completed_detection_result(self) -> None:
        clock = ManualClock(0.0)
        detector = Detector(clock)
        input_queue = Queue()
        output_queue = Queue()
        worker = DetectorWorker(
            detector,
            input_queue,
            output_queue,
            poll_interval=0.001,
        )
        thread = Thread(target=worker.run)
        thread.start()
        input_queue.put(event(0.0, "frame-1"))
        input_queue.join()

        clock.value = 0.501
        output = output_queue.get(timeout=1.0)
        worker.stop()
        thread.join(timeout=1.0)

        self.assertIsInstance(output, DetectionResult)
        self.assertFalse(thread.is_alive())

    def test_worker_forwards_detector_failure_and_stops(self) -> None:
        detector = Detector(ManualClock(0.0))
        input_queue = Queue()
        output_queue = Queue()
        worker = DetectorWorker(
            detector,
            input_queue,
            output_queue,
            poll_interval=0.001,
        )
        thread = Thread(target=worker.run)
        thread.start()
        input_queue.put(event(0.1, "future-frame"))
        input_queue.join()

        output = output_queue.get(timeout=1.0)
        thread.join(timeout=1.0)

        self.assertIsInstance(output, ComponentFailure)
        self.assertEqual(output.source, FailureSource.DETECTOR)
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()
