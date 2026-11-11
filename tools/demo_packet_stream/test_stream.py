"""Exercise the standalone sender with a local socket receiver."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest


COMMAND = Path(__file__).resolve().parents[2] / "cmd/deauth-wips-mock-streamer"


class StreamTests(unittest.TestCase):
    def test_count_and_once(self):
        for arguments, count in ((["--count", "3"], 3), (["--once"], 4)):
            with self.subTest(arguments=arguments), tempfile.TemporaryDirectory(prefix="wips-tool-", dir="/tmp") as temp:
                root = Path(temp) / "deauth-wips-demo"
                root.mkdir(mode=0o700)
                with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
                    receiver.bind(str(root / "input.sock"))
                    receiver.settimeout(0.2)
                    result = subprocess.run(
                        [sys.executable, "-B", str(COMMAND), "--rate", "100", *arguments],
                        env=dict(os.environ, XDG_RUNTIME_DIR=temp, PYTHONPATH=""),
                        capture_output=True, text=True, timeout=5,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(len(result.stdout.splitlines()), count)
                    self.assertEqual([receiver.recv(64) for _ in range(count)],
                                     [f"DEAUTH1 {index}".encode() for index in range(count)])
                    with self.assertRaises(TimeoutError):
                        receiver.recv(64)

    def test_no_receiver_fails(self):
        with tempfile.TemporaryDirectory(prefix="wips-tool-", dir="/tmp") as temp:
            result = subprocess.run(
                [sys.executable, "-B", str(COMMAND), "--once"],
                env=dict(os.environ, XDG_RUNTIME_DIR=temp), capture_output=True, text=True, timeout=5,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("Local test channel", result.stderr)


if __name__ == "__main__":
    unittest.main()
