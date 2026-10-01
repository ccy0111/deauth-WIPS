"""Integration checks using the real Capture queue and offline Detector."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from scapy.utils import wrpcap

from .check_detector import check, main
from .make_fixture import frame


class DetectorBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "input.pcap"

    def test_fixture_delivers_shared_objects_and_detector_removes_retry(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main([]), 0)
        summary = json.loads(output.getvalue())
        self.assertEqual(summary["status"], "completed")
        self.assertEqual(summary["observed"], 7)
        self.assertEqual(summary["detector_input_events"], 2)
        self.assertEqual(summary["event_class"], "src.contracts.normalized_event.NormalizedEvent")
        self.assertEqual(summary["states"], {"NORMAL": 0, "WARNING": 1, "ATTACK": 0})
        self.assertEqual(summary["first_result"]["evidence"], {
            "raw_deauth_count": 2, "deduplicated_deauth_count": 1,
            "duplicate_retry_count": 1, "maximum_burst_count": 1,
        })

    def test_unique_burst_is_classified_by_existing_detector(self):
        packets = [frame(sequence=i) for i in range(3)]
        for packet, stamp in zip(packets, (1000, 1000.02, 1000.04)):
            packet.time = stamp
        wrpcap(str(self.path), packets)
        summary = check(self.path)
        self.assertEqual(summary["states"]["ATTACK"], 1)
        self.assertEqual(summary["first_result"]["evidence"]["maximum_burst_count"], 3)

    def test_incomplete_capture_fails_and_clamp_can_finish(self):
        packets = [frame(sequence=1), frame(sequence=2)]
        packets[0].time, packets[1].time = 1000, 999.9
        wrpcap(str(self.path), packets)
        with self.assertRaisesRegex(RuntimeError, "nondecreasing"):
            check(self.path)
        summary = check(self.path, timestamp_policy="clamp")
        self.assertEqual(summary["detector_input_events"], 2)
        self.assertEqual(summary["timestamp_adjustments"], 1)
        with self.assertRaisesRegex(ValueError, "limit exceeded"):
            check(self.path, timestamp_policy="clamp", max_events=1)

    def test_no_deauth_has_no_verdict_and_large_time_span_is_rejected(self):
        wrpcap(str(self.path), [frame(8)])
        summary = check(self.path)
        self.assertEqual(summary["detector_input_events"], 0)
        self.assertEqual(summary["detection_results"], 0)
        self.assertIsNone(summary["first_result"])
        packets = [frame(sequence=1), frame(sequence=2)]
        packets[0].time, packets[1].time = 1000, 4601
        wrpcap(str(self.path), packets)
        with self.assertRaisesRegex(ValueError, "3600 seconds"):
            check(self.path)


if __name__ == "__main__":
    unittest.main()
