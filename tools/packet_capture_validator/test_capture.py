import json
from pathlib import Path
from queue import Queue, SimpleQueue
import signal
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import Mock, patch

from scapy.layers.dot11 import Dot11, RadioTap
from scapy.utils import PcapReader, wrpcap

from contracts import ComponentFailure, FailureSource, NormalizedEvent, NotificationEvent
from packet_capture import LinuxMonitorSource, PacketCapture, PcapSource, normalize_packet
from .make_fixture import AP, STA, fixture_packets, frame


ROOT = Path(__file__).resolve().parents[2]
CLI_MODULE = "tools.packet_capture_validator.validate"


class FakeSource:
    def __init__(self, packets=(), *, error=None, idle=False):
        self.packets = iter(packets)
        self.error = error
        self.idle = idle
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def read(self, timeout):
        if self.error:
            raise self.error
        if self.idle:
            Event().wait(timeout)
            return None
        return next(self.packets)


class NormalizationTests(unittest.TestCase):
    def normalize(self, packet, **options):
        return normalize_packet(packet, source_id="session", record_id="1", event_time=1.25, **options)

    def test_management_mapping_and_clock(self):
        packet = frame(sequence=4095, retry=True)
        packet.time = 99999
        result = self.normalize(packet)
        self.assertIsInstance(result, NormalizedEvent)
        self.assertEqual((result.sa, result.da, result.bssid), (AP, STA, AP))
        self.assertEqual((result.frame_type, result.frame_subtype), (0, 12))
        self.assertEqual(result.sequence_number, 4095)
        self.assertTrue(result.retry)
        self.assertEqual(result.event_time, 1.25)

    def test_beacons_and_disconnect_filter(self):
        self.assertEqual(self.normalize(frame(8)).frame_subtype, 8)
        self.assertIsNone(self.normalize(frame(8), frame_scope="disconnect"))
        self.assertEqual(self.normalize(frame(10), frame_scope="disconnect").frame_subtype, 10)
        for packet in fixture_packets()[-2:]:
            self.assertIsNone(self.normalize(packet))

    def test_missing_fields_and_bssid_filter(self):
        packet = RadioTap() / Dot11(type=0, subtype=12, addr1=None, addr2=None,
                                   addr3=None, SC=None, FCfield=None)
        result = self.normalize(packet)
        self.assertIsNone(result.sa)
        self.assertIsNone(result.da)
        self.assertIsNone(result.bssid)
        self.assertIsNone(result.sequence_number)
        # Scapy converts FCfield=None to a zero-valued FlagValue.
        self.assertFalse(result.retry)
        self.assertIsNone(self.normalize(packet, bssid=AP))
        packet = frame(bssid="02:AA:BB:CC:DD:EE")
        self.assertEqual(self.normalize(packet, bssid="02:aa:bb:cc:dd:ee").bssid, "02:aa:bb:cc:dd:ee")

    def test_deauth_filter_preserves_contract_and_retry(self):
        for frame_type in range(4):
            for subtype in range(16):
                with self.subTest(frame_type=frame_type, subtype=subtype):
                    packet = RadioTap() / Dot11(type=frame_type, subtype=subtype)
                    event = self.normalize(packet, frame_scope="deauth")
                    self.assertEqual(event is not None, (frame_type, subtype) == (0, 12))
        for retry in (False, True):
            packet = frame(sequence=4095, retry=retry)
            event = self.normalize(packet, frame_scope="deauth", bssid=AP)
            self.assertIsInstance(event, NormalizedEvent)
            self.assertEqual((event.sa, event.da, event.bssid), (AP, STA, AP))
            self.assertEqual(event.sequence_number, 4095)
            self.assertEqual(event.retry, retry)
            self.assertIsNone(self.normalize(packet, frame_scope="deauth", bssid=STA))


class WorkerTests(unittest.TestCase):
    def worker(self, source, clock=lambda: 0.0, capacity=20, **kwargs):
        events, failures = Queue(maxsize=capacity), SimpleQueue()
        worker = PacketCapture(source, events, failures, clock, **kwargs)
        self.addCleanup(worker.stop)
        return worker, events, failures

    def finish(self, worker):
        worker.start()
        worker.join(3)
        self.assertFalse(worker.is_alive())

    def test_fifo_retry_preserved_and_new_session(self):
        source = FakeSource(fixture_packets())
        worker, events, failures = self.worker(source, bssid=AP)
        self.finish(worker)
        results = [events.get_nowait() for _ in range(events.qsize())]
        self.assertTrue(all(type(event) is NormalizedEvent for event in results))
        self.assertTrue(all(event.source_id == worker.source_id for event in results))
        self.assertEqual([x.source_record_id for x in results], ["1", "2", "3", "4"])
        self.assertEqual([x.event_time for x in results], [0.0] * 4)
        self.assertEqual(worker.snapshot().deauth, 2)
        self.assertEqual(worker.snapshot().ignored, 3)
        self.assertTrue(failures.empty())
        self.assertTrue(source.closed)
        other, _, _ = self.worker(FakeSource())
        self.assertNotEqual(worker.source_id, other.source_id)

    def test_queue_overflow_uses_separate_failure_queue(self):
        source = FakeSource([frame(), frame()])
        worker, events, failures = self.worker(source, capacity=1, put_timeout=0.01)
        self.finish(worker)
        self.assertEqual(events.qsize(), 1)
        failure = failures.get_nowait()
        self.assertIs(type(failure), ComponentFailure)
        self.assertIs(failure.source, FailureSource.PACKET_CAPTURE)
        self.assertIn("queue is full", failure.diagnostic_message)
        self.assertTrue(failures.empty())
        self.assertTrue(source.closed)

    def test_idle_stop_does_not_require_a_packet(self):
        source = FakeSource(idle=True)
        worker, _, failures = self.worker(source)
        worker.start()
        self.assertTrue(worker.ready.wait(1))
        self.assertTrue(worker.is_alive())
        worker.stop()
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertTrue(failures.empty())
        self.assertTrue(source.closed)

    def test_capture_error_redacts_identifiers(self):
        worker, _, failures = self.worker(FakeSource(error=OSError(f"USB disconnected {AP}")))
        self.finish(worker)
        diagnostic = failures.get_nowait().diagnostic_message
        self.assertIn("USB disconnected", diagnostic)
        self.assertNotIn(AP, diagnostic)

    def test_public_failure_is_accepted_by_existing_event_handler(self):
        # Keep the real consumer and replace only external writes/notifications.
        from event_handler import EventHandler

        worker, _, failures = self.worker(FakeSource(error=OSError("capture unavailable")))
        self.finish(worker)
        failure = failures.get_nowait()
        writer, notifier, stop = Mock(), Mock(), Mock()
        handler = EventHandler(writer, notifier, stop)
        handler.handle_component_failure(failure)
        writer.write_failure.assert_called_once_with(failure)
        self.assertIs(writer.write_failure.call_args.args[0], failure)
        self.assertIs(type(notifier.send.call_args.args[0]), NotificationEvent)
        notifier.send.assert_called_once()
        stop.assert_called_once_with()

    def test_startup_permission_failure(self):
        source = FakeSource()
        with patch.object(FakeSource, "__enter__", side_effect=PermissionError("capture denied")):
            worker, _, failures = self.worker(source)
            self.finish(worker)
        self.assertFalse(worker.ready.is_set())
        self.assertIn("PermissionError", failures.get_nowait().diagnostic_message)

    def test_clock_reversal_and_nonfinite_values(self):
        for times in ((1.0, 0.5), (0.0, float("nan")), (0.0, float("inf"))):
            with self.subTest(times=times):
                clock = iter(times)
                worker, _, failures = self.worker(FakeSource([frame(), frame()]), lambda: next(clock))
                self.finish(worker)
                self.assertIn("clock", failures.get_nowait().diagnostic_message)

    def test_invalid_queue_and_timeout(self):
        for queue, timeout in ((Queue(), .1), (Queue(1), 0), (Queue(1), float("inf"))):
            with self.assertRaises(ValueError):
                PacketCapture(FakeSource(), queue, SimpleQueue(), lambda: 0, put_timeout=timeout)


class LiveConfigurationTests(unittest.TestCase):
    def test_monitor_mode_and_channel_check(self):
        source = LinuxMonitorSource("mon0", 1)
        with patch("packet_capture.sources.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, "Interface mon0\n\ttype monitor\n\tchannel 1 (2412 MHz)\n")
            source._check_interface()
            run.return_value.stdout = "\ttype managed\n\tchannel 1 (2412 MHz)\n"
            with self.assertRaisesRegex(RuntimeError, "monitor"):
                source._check_interface()
            run.return_value.stdout = "\ttype monitor\n\tchannel 6 (2437 MHz)\n"
            with self.assertRaisesRegex(RuntimeError, "Channel mismatch"):
                source._check_interface()
            run.return_value.returncode = 1
            with self.assertRaisesRegex(RuntimeError, "Cannot query"):
                source._check_interface()


class PcapAndCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.pcap = self.folder / "sample.pcap"
        wrpcap(str(self.pcap), fixture_packets())

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", CLI_MODULE, *map(str, args)], cwd=ROOT,
                              capture_output=True, text=True, timeout=10)

    def test_validator_module_help(self):
        result = self.cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--frames {management,disconnect,deauth}", result.stdout)
        self.assertIn("--pcap-time-policy {strict,clamp}", result.stdout)

    def test_offline_cli_roundtrip_and_no_identifiers_in_summary(self):
        output = self.folder / "selected.pcap"
        result = self.cli("--read", self.pcap, "--bssid", AP, "--write", output)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        summary = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual((summary["observed"], summary["emitted"], summary["consumed"]), (7, 4, 4))
        self.assertEqual((summary["deauth"], summary["disassoc"], summary["beacon"]), (2, 1, 1))
        self.assertNotIn(AP, result.stdout)
        self.assertNotIn(STA, result.stdout)
        with PcapReader(str(output)) as reader:
            saved = list(reader)
        self.assertEqual([bytes(p) for p in saved], [bytes(p) for p in fixture_packets()[:4]])
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        before = output.read_bytes()
        self.assertNotEqual(self.cli("--read", self.pcap, "--write", output).returncode, 0)
        self.assertEqual(output.read_bytes(), before)
        replay = self.cli("--read", output)
        self.assertEqual(json.loads(replay.stdout.splitlines()[-1])["emitted"], 4)

    def test_replay_retains_time_gaps(self):
        source = PcapSource(self.pcap)
        events, failures = Queue(20), SimpleQueue()
        worker = PacketCapture(source, events, failures, lambda: source.event_time)
        worker.start()
        worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertTrue(failures.empty())
        times = [events.get().event_time for _ in range(events.qsize())]
        for actual, expected in zip(times, (0, .1, .1, .3, .5), strict=True):
            self.assertAlmostEqual(actual, expected)

    def test_deauth_cli_queue_and_pcap_roundtrip(self):
        output = self.folder / "deauth.pcap"
        result = self.cli("--read", self.pcap, "--frames", "deauth", "--write", output)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        summary = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(summary["status"], "completed")
        self.assertEqual((summary["observed"], summary["ignored"]), (7, 5))
        self.assertEqual((summary["emitted"], summary["consumed"], summary["queued"]), (2, 2, 0))
        self.assertEqual((summary["deauth"], summary["disassoc"], summary["beacon"]), (2, 0, 0))
        with PcapReader(str(output)) as reader:
            saved = list(reader)
        self.assertEqual([bytes(p) for p in saved], [bytes(p) for p in fixture_packets()[1:3]])
        replay = self.cli("--read", output, "--frames", "deauth")
        self.assertEqual(replay.returncode, 0, replay.stderr + replay.stdout)
        self.assertEqual(json.loads(replay.stdout.splitlines()[-1])["consumed"], 2)

    def test_empty_selection_creates_valid_empty_pcap(self):
        output = self.folder / "empty.pcap"
        result = self.cli("--read", self.pcap, "--bssid", STA, "--write", output)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with PcapReader(str(output)) as reader:
            self.assertEqual(list(reader), [])
        self.assertEqual(self.cli("--read", output).returncode, 0)

    def test_pcap_size_limit_keeps_readable_prefix(self):
        output = self.folder / "limited.pcap"
        packets = fixture_packets()
        limit = 24 + 16 + len(bytes(packets[0]))
        failures = SimpleQueue()
        worker = PacketCapture(FakeSource(packets), Queue(20), failures, lambda: 0,
                               write_path=output, max_pcap_bytes=limit)
        worker.start()
        worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertIn("size limit", failures.get_nowait().diagnostic_message)
        self.assertLessEqual(output.stat().st_size, limit)
        with PcapReader(str(output)) as reader:
            self.assertEqual(len(list(reader)), 1)

    def test_reverse_pcap_timestamps_fail(self):
        packets = fixture_packets()[:2]
        packets[1].time = 999
        reverse = self.folder / "reverse.pcap"
        wrpcap(str(reverse), packets)
        result = self.cli("--read", reverse)
        self.assertEqual(result.returncode, 1)
        self.assertIn("timestamps must be nondecreasing", result.stdout)

    def test_clamped_replay_keeps_fifo_and_original_packet_times(self):
        packets = [frame(sequence=i) for i in range(7)]
        for packet, stamp in zip(packets, (1000, 1000.2, 1000.1, 999.9, 1000.15, 1000.2, 1000.4)):
            packet.time = stamp
        reverse = self.folder / "reverse.pcap"
        wrpcap(str(reverse), packets)
        before = reverse.read_bytes()
        source = PcapSource(reverse, timestamp_policy="clamp")
        events, failures = Queue(20), SimpleQueue()
        worker = PacketCapture(source, events, failures, lambda: source.event_time,
                               frame_scope="deauth")
        worker.start()
        worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertTrue(failures.empty())
        results = [events.get_nowait() for _ in range(events.qsize())]
        self.assertEqual([e.sequence_number for e in results], list(range(7)))
        self.assertEqual([e.source_record_id for e in results], [str(i) for i in range(1, 8)])
        for event, expected in zip(results, (0, .2, .2, .2, .2, .2, .4), strict=True):
            self.assertAlmostEqual(event.event_time, expected)
        self.assertEqual(source.timestamp_adjustments, 3)
        self.assertAlmostEqual(source.max_timestamp_adjustment_seconds, .3)

        output = self.folder / "replayed.pcap"
        result = self.cli("--read", reverse, "--frames", "deauth",
                          "--pcap-time-policy", "clamp", "--write", output)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        summary = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(summary["status"], "completed")
        self.assertEqual((summary["observed"], summary["emitted"], summary["consumed"]), (7, 7, 7))
        self.assertEqual(summary["pcap_time_policy"], "clamp")
        self.assertEqual(summary["timestamp_adjustments"], 3)
        self.assertAlmostEqual(summary["max_timestamp_adjustment_seconds"], .3)
        self.assertEqual(reverse.read_bytes(), before)
        with PcapReader(str(reverse)) as reader:
            original = [(bytes(p), p.time) for p in reader]
        with PcapReader(str(output)) as reader:
            saved = [(bytes(p), p.time) for p in reader]
        self.assertEqual(saved, original)

    def test_clamp_keeps_nondecreasing_times_and_rejects_nonfinite_times(self):
        source = PcapSource(self.pcap, timestamp_policy="clamp")
        with source:
            for expected in (0, .1, .1, .3, .5, .6, .7):
                source.read(.1)
                self.assertAlmostEqual(source.event_time, expected)
        self.assertEqual(source.timestamp_adjustments, 0)
        for policy in ("strict", "clamp"):
            for stamp in (float("nan"), float("inf"), -float("inf")):
                with self.subTest(policy=policy, stamp=stamp):
                    packet = frame()
                    packet.time = stamp
                    with PcapSource(self.pcap, timestamp_policy=policy) as source:
                        with patch.object(source._reader, "read_packet", return_value=packet):
                            with self.assertRaisesRegex(ValueError, "non-finite"):
                                source.read(.1)

    def test_invalid_arguments_and_unreadable_pcap(self):
        for args in (("--iface", "mon0"), ("--read", self.pcap, "--duration", "1"),
                     ("--iface", "mon0", "--channel", "6", "--pcap-time-policy", "clamp"),
                     ("--read", self.pcap, "--pcap-time-policy", "invalid"),
                     ("--read", self.pcap, "--bssid", "invalid"),
                     ("--read", self.pcap, "--put-timeout", "nan"),
                     ("--read", self.pcap, "--queue-size", "0")):
            with self.subTest(args=args):
                self.assertEqual(self.cli(*args).returncode, 2)
        broken = self.folder / "broken.pcap"
        broken.write_text("not a capture")
        self.assertEqual(self.cli("--read", broken).returncode, 1)

    def test_signals_stop_an_idle_worker_and_close_pcap(self):
        # Only the live input is substituted; exercise the real CLI signal path.
        for signum in (signal.SIGINT, signal.SIGTERM):
            output = self.folder / f"signal-{signum}.pcap"
            program = (
                "import runpy; "
                "from tools.packet_capture_validator.test_capture import FakeSource; "
                "import packet_capture; "
                "packet_capture.LinuxMonitorSource = lambda *args: FakeSource(idle=True); "
                f"runpy.run_module({CLI_MODULE!r}, run_name='__main__')"
            )
            child = subprocess.Popen(
                [sys.executable, "-c", program, "--iface", "mon0", "--channel", "1",
                 "--write", str(output), "--summary-interval", "0.05", "--duration", "3"],
                cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            try:
                # A report confirms that signal handlers and the worker exist.
                first_line = child.stdout.readline()
                self.assertEqual(json.loads(first_line)["status"], "running")
                child.send_signal(signum)
                stdout, stderr = child.communicate(timeout=3)
                self.assertEqual(child.returncode, 0, stderr + stdout)
                self.assertEqual(json.loads(stdout.splitlines()[-1])["status"], "stopped")
                with PcapReader(str(output)) as reader:
                    self.assertEqual(list(reader), [])
            finally:
                if child.poll() is None:
                    child.kill()
                child.communicate()


if __name__ == "__main__":
    unittest.main()
