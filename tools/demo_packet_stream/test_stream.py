"""Exercise the standalone sender with a local socket receiver."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1]
SENDER = """
from pathlib import Path
import sys
from demo_packet_stream import main
sys.argv = sys.argv[1:]
raise SystemExit(main(channel_path=Path(sys.argv[0])))
"""


def run_sender(path: Path, *args: str):
    return subprocess.run(
        [sys.executable, "-B", "-c", SENDER, str(path), *args],
        env=dict(os.environ, PYTHONPATH=str(TOOLS)),
        capture_output=True, text=True, timeout=5,
    )


class StreamTests(unittest.TestCase):
    def test_count_and_once(self):
        for arguments, count in ((["--count", "3"], 3), (["--once"], 4)):
            with self.subTest(arguments=arguments), tempfile.TemporaryDirectory(prefix="wips-tool-", dir="/tmp") as temp:
                channel = Path(temp) / "input.sock"
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
                    receiver.bind(str(channel))
                    receiver.settimeout(0.2)
                    result = run_sender(channel, "--rate", "100", *arguments)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(len(result.stdout.splitlines()), count)
                    self.assertEqual([receiver.recv(64) for _ in range(count)],
                                     [f"DEAUTH1 {index}".encode() for index in range(count)])
                    with self.assertRaises(TimeoutError):
                        receiver.recv(64)

    def test_no_receiver_fails(self):
        with tempfile.TemporaryDirectory(prefix="wips-tool-", dir="/tmp") as temp:
            result = run_sender(Path(temp) / "input.sock", "--once")
            self.assertEqual(result.returncode, 1)
            self.assertIn("Local test channel", result.stderr)


if __name__ == "__main__":
    unittest.main()
