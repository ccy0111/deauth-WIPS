from queue import Empty, Queue, SimpleQueue
import time
import unittest

from contracts import FailureSource
from packet_capture import PacketCapture

from .frames import (
    TEST_BSSID_A,
    beacon_frame,
    deauthentication_frame,
    disassociation_frame,
)
from .source import ScheduledPacket, TestPacketSource


class ManualClock:
    def __init__(self, value: float = 0.0) -> None:
        self.value = value

    def __call__(self) -> float:
        return self.value


class TestPacketSourceTests(unittest.TestCase):
    def test_scheduled_delivery_idle_and_close(self):
        clock = ManualClock()
        first = deauthentication_frame(1)
        second = deauthentication_frame(2)
        source = TestPacketSource(
            [ScheduledPacket(0.0, first), ScheduledPacket(0.5, second)],
            clock,
        )
        with source:
            self.assertIs(source.read(0), first)
            self.assertIsNone(source.read(0.01))
            clock.value = 0.5
            self.assertIs(source.read(0), second)
            self.assertIsNone(source.read(0))
        self.assertTrue(source.closed)

    def test_finite_source_ends_after_last_packet(self):
        clock = ManualClock()
        source = TestPacketSource(
            [ScheduledPacket(0, beacon_frame(1))],
            clock,
            remain_open=False,
        )
        with source:
            source.read(0)
            with self.assertRaises(StopIteration):
                source.read(0)

    def test_controlled_failure_crosses_packet_capture_boundary(self):
        started = time.monotonic()
        clock = lambda: time.monotonic() - started
        source = TestPacketSource(
            [],
            clock,
            failure_at=0.02,
            failure=OSError(f"adapter lost near {TEST_BSSID_A}"),
        )
        events = Queue(maxsize=4)
        failures = SimpleQueue()
        capture = PacketCapture(
            source,
            events,
            failures,
            clock,
            frame_scope="deauth",
        )
        capture.start()
        capture.join(1)
        self.assertFalse(capture.is_alive())
        failure = failures.get_nowait()
        self.assertIs(failure.source, FailureSource.PACKET_CAPTURE)
        self.assertIn("adapter lost", failure.diagnostic_message)
        self.assertNotIn(TEST_BSSID_A, failure.diagnostic_message)
        with self.assertRaises(Empty):
            failures.get_nowait()

    def test_real_packet_capture_filters_without_normalization_bypass(self):
        started = time.monotonic()
        clock = lambda: time.monotonic() - started
        source = TestPacketSource(
            [
                ScheduledPacket(0, beacon_frame(1)),
                ScheduledPacket(0, disassociation_frame(2)),
                ScheduledPacket(0, deauthentication_frame(3)),
            ],
            clock,
            remain_open=False,
        )
        events = Queue(maxsize=4)
        failures = SimpleQueue()
        capture = PacketCapture(
            source,
            events,
            failures,
            clock,
            frame_scope="deauth",
        )
        capture.start()
        capture.join(1)
        self.assertFalse(capture.is_alive())
        self.assertTrue(failures.empty())
        self.assertEqual(events.qsize(), 1)
        event = events.get_nowait()
        self.assertEqual(event.frame_subtype, 12)
        self.assertEqual(event.sequence_number, 3)

    def test_missing_bssid_keeps_source_and_destination_addresses(self):
        started = time.monotonic()
        clock = lambda: time.monotonic() - started
        source = TestPacketSource(
            [
                ScheduledPacket(
                    0,
                    deauthentication_frame(1, missing_bssid=True),
                )
            ],
            clock,
            remain_open=False,
        )
        events = Queue(maxsize=2)
        capture = PacketCapture(
            source,
            events,
            SimpleQueue(),
            clock,
            frame_scope="deauth",
        )
        capture.start()
        capture.join(1)
        event = events.get_nowait()
        self.assertIsNone(event.bssid)
        self.assertIsNotNone(event.sa)
        self.assertIsNotNone(event.da)

    def test_rejects_invalid_schedule_and_clock(self):
        clock = ManualClock()
        with self.assertRaisesRegex(ValueError, "ordered"):
            TestPacketSource(
                [
                    ScheduledPacket(1, beacon_frame(1)),
                    ScheduledPacket(0, beacon_frame(2)),
                ],
                clock,
            )
        with self.assertRaisesRegex(TypeError, "ScheduledPacket"):
            TestPacketSource([object()], clock)
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            ScheduledPacket(-1, beacon_frame(1))
        source = TestPacketSource([], lambda: float("nan"))
        with source, self.assertRaisesRegex(ValueError, "clock"):
            source.read(0)


if __name__ == "__main__":
    unittest.main()
