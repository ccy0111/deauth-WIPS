import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scapy.all import Dot11, Dot11Beacon, Dot11Deauth, Dot11Disas, Ether, IP, RadioTap, Raw, rdpcap, wrpcap

ROOT = Path(__file__).resolve().parents[2]
MONITOR_DIR = ROOT / "libs"

# A direct file run starts sys.path in tools/wifi_monitor_validator, not ROOT.
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from libs.wifi_monitor import Monitor, parse_frame

AP = "02:00:00:00:00:01"
STA = "02:00:00:00:00:02"


def frame(subtype=12, **flags):
    header = Dot11(type=0, subtype=subtype, addr1=STA, addr2=AP, addr3=AP, **flags)
    body = Dot11Deauth(reason=3) if subtype == 12 else Dot11Disas(reason=8)
    return RadioTap() / header / body


class ParsingTests(unittest.TestCase):
    def test_types_and_bssid(self):
        self.assertEqual(parse_frame(frame(), AP).kind, "DEAUTH")
        self.assertEqual(parse_frame(frame(10), AP).reason, 8)
        self.assertIsNone(parse_frame(frame(), STA))
        self.assertIsNone(parse_frame(Ether() / IP()))
        self.assertIsNone(parse_frame(RadioTap() / Dot11(type=0, subtype=8) / Dot11Beacon()))

    def test_protected_body_is_not_reason(self):
        event = parse_frame(frame(FCfield=0x40))
        self.assertTrue(event.protected)
        self.assertIsNone(event.reason)

    def test_metadata_and_missing_fields(self):
        event = parse_frame(frame(FCfield=0x08, SC=123 << 4))
        self.assertTrue(event.retry)
        self.assertEqual(event.sequence, 123)
        self.assertIsNone(event.rssi)
        packet = RadioTap(present="Channel+dBm_AntSignal", ChannelFrequency=2437,
                          ChannelFlags=0x00a0, dBm_AntSignal=-48) / frame()[Dot11]
        self.assertEqual(parse_frame(packet).rssi, -48)
        self.assertEqual(parse_frame(packet).frequency, 2437)

    def test_truncated_reason(self):
        packet = RadioTap() / Dot11(type=0, subtype=12, addr1=STA, addr2=AP, addr3=AP) / Raw(b"\x03")
        self.assertIsNone(parse_frame(packet).reason)

    def test_bounded_history_full_count(self):
        monitor = Monitor(2, AP)
        for _ in range(5):
            monitor.receive(frame())
        monitor.receive(Ether() / IP())
        self.assertEqual(len(monitor.events), 2)
        self.assertEqual(monitor.counts["DEAUTH"], 5)
        self.assertEqual(monitor.observed, 6)

class CliTests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(MONITOR_DIR / "wifi_monitor.py"), *map(str, args)],
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_offline_round_trip_and_overwrite_guard(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / "input.pcap", Path(folder) / "output.pcap"
            packets = [frame(), frame(10), RadioTap() / Dot11(type=0, subtype=8) / Dot11Beacon()]
            wrpcap(str(source), packets)
            result = self.cli("--read", source, "--write", output, "--bssid", AP, "--plain")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Deauth: 1", result.stdout)
            self.assertIn("Disassoc: 1", result.stdout)
            saved = rdpcap(str(output))
            self.assertEqual(len(saved), 2)
            self.assertEqual(bytes(saved[0]), bytes(packets[0]))
            before = output.read_bytes()
            self.assertNotEqual(self.cli("--read", source, "--write", output, "--plain").returncode, 0)
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(self.cli("--read", output, "--plain").returncode, 0)

    def test_empty_output_is_readable(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / "input.pcap", Path(folder) / "empty.pcap"
            wrpcap(str(source), [frame()])
            result = self.cli("--read", source, "--write", output, "--bssid", STA, "--plain")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(len(rdpcap(str(output))), 0)

    def test_invalid_inputs(self):
        self.assertNotEqual(self.cli("--read", "/nonexistent/wifi.pcap").returncode, 0)
        self.assertNotEqual(self.cli("--iface", "wlan0mon", "--bssid", "bad").returncode, 0)
        self.assertNotEqual(self.cli("--iface", "wlan0mon", "--rows", "0").returncode, 0)


if __name__ == "__main__":
    unittest.main()
