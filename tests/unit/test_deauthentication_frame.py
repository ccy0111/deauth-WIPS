import struct
import unittest

from deauth_wips.frames import (
    DeauthenticationReason,
    NormalDeauthenticationFrameGenerator,
)


class NormalDeauthenticationFrameGeneratorTest(unittest.TestCase):
    def test_generates_expected_management_frame(self) -> None:
        frame = NormalDeauthenticationFrameGenerator(
            receiver="02:00:00:00:00:01",
            transmitter="02:00:00:00:00:02",
            bssid="02:00:00:00:00:02",
            sequence_number=42,
            reason=DeauthenticationReason.STATION_LEAVING,
        ).generate()

        self.assertEqual(len(frame), 26)
        self.assertEqual(struct.unpack_from("<H", frame, 0)[0], 0x00C0)
        self.assertEqual(frame[4:10], bytes.fromhex("020000000001"))
        self.assertEqual(frame[10:16], bytes.fromhex("020000000002"))
        self.assertEqual(frame[16:22], bytes.fromhex("020000000002"))
        self.assertEqual(struct.unpack_from("<H", frame, 22)[0], 42 << 4)
        self.assertEqual(struct.unpack_from("<H", frame, 24)[0], 3)

    def test_sets_retry_flag(self) -> None:
        frame = NormalDeauthenticationFrameGenerator(
            receiver="02:00:00:00:00:01",
            transmitter="02:00:00:00:00:02",
            bssid="02:00:00:00:00:02",
            retry=True,
        ).generate()

        self.assertEqual(struct.unpack_from("<H", frame, 0)[0], 0x08C0)

    def test_rejects_invalid_mac_address(self) -> None:
        generator = NormalDeauthenticationFrameGenerator(
            receiver="not-a-mac",
            transmitter="02:00:00:00:00:02",
            bssid="02:00:00:00:00:02",
        )

        with self.assertRaises(ValueError):
            generator.generate()

    def test_rejects_non_ap_transmitter(self) -> None:
        generator = NormalDeauthenticationFrameGenerator(
            receiver="02:00:00:00:00:01",
            transmitter="02:00:00:00:00:03",
            bssid="02:00:00:00:00:02",
        )

        with self.assertRaises(ValueError):
            generator.generate()

    def test_rejects_unknown_reason_code(self) -> None:
        generator = NormalDeauthenticationFrameGenerator(
            receiver="02:00:00:00:00:01",
            transmitter="02:00:00:00:00:02",
            bssid="02:00:00:00:00:02",
            reason=99,  # type: ignore[arg-type]
        )

        with self.assertRaises(ValueError):
            generator.generate()


if __name__ == "__main__":
    unittest.main()
