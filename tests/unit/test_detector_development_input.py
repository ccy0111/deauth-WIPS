import csv
import tempfile
import unittest
from pathlib import Path

from tools.detector_development_pipeline.input.adapters import Awid3CsvAdapter, PcapTsharkAdapter


class PipelineInputNormalizationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.csv_path = Path(self.temporary_directory.name) / "capture.csv"
        columns = [
            "frame.number", "frame.time_epoch", "wlan.fc.type", "wlan.fc.subtype",
            "wlan.sa", "wlan.da", "wlan.bssid", "wlan.seq", "wlan.fc.retry",
            "wlan.fc.protected", "wlan.fixed.reason_code", "wlan_radio.signal_dbm",
            "wlan_radio.channel", "wlan_radio.frequency", "Label",
        ]
        with self.csv_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            writer.writerow({
                "frame.number": "2", "frame.time_epoch": "2.5", "wlan.fc.type": "0",
                "wlan.fc.subtype": "12", "wlan.sa": "02:00:00:00:00:02",
                "wlan.da": "02:00:00:00:00:01", "wlan.bssid": "02:00:00:00:00:02",
                "wlan.seq": "11", "wlan.fc.retry": "0", "wlan.fc.protected": "1",
                "wlan.fixed.reason_code": "3", "wlan_radio.signal_dbm": "-42",
                "wlan_radio.channel": "6", "wlan_radio.frequency": "2437", "Label": "Normal",
            })
            writer.writerow({
                "frame.number": "1", "frame.time_epoch": "bad-time", "Label": "Deauth"
            })

    def test_csv_separates_label_and_sorts_events(self) -> None:
        output = Awid3CsvAdapter().read(self.csv_path)

        self.assertEqual(len(output.events), 1)
        self.assertEqual(len(output.ground_truth), 1)
        event = output.events[0]
        self.assertNotIn("label", event.as_dict())
        self.assertEqual(event.frame_subtype, 12)
        self.assertEqual(event.retry, False)
        self.assertEqual(event.signal_dbm, -42.0)
        self.assertEqual(output.ground_truth[0].label, "Normal")
        self.assertEqual(output.quality.skipped_rows, 1)
        self.assertEqual(output.quality.conversion_failures["event_time"], 1)

    def test_source_record_id_includes_content_based_source_id(self) -> None:
        output = Awid3CsvAdapter().read(self.csv_path)

        self.assertTrue(output.events[0].source_id.startswith("sha256:"))
        self.assertEqual(
            output.events[0].source_record_id,
            f"{output.events[0].source_id}#2",
        )

    def test_restores_subsecond_precision_from_frame_time(self) -> None:
        path = Path(self.temporary_directory.name) / "precise.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=[
                    "frame.number", "frame.time", "frame.time_epoch",
                    "wlan.fc.type", "wlan.fc.subtype", "Label",
                ],
            )
            writer.writeheader()
            writer.writerow({
                "frame.number": "1",
                "frame.time": "Dec 18, 2020 17:50:02.330434000 GTB Standard Time",
                "frame.time_epoch": "1608306602",
                "wlan.fc.type": "0",
                "wlan.fc.subtype": "12",
                "Label": "Deauth",
            })
        output = Awid3CsvAdapter().read(path)
        self.assertAlmostEqual(output.events[0].event_time, 1608306602.330434, places=6)

    def test_pcap_command_requests_only_contract_fields(self) -> None:
        command = PcapTsharkAdapter().command(Path("capture.pcap"))

        self.assertEqual(command[:3], ["tshark", "-r", "capture.pcap"])
        self.assertIn("frame.time_epoch", command)
        self.assertNotIn("Label", command)


if __name__ == "__main__":
    unittest.main()
