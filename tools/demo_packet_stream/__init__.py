"""Stream synthetic deauthentication stimuli over a local test channel."""

import argparse
import math
import os
from pathlib import Path
import socket
import sys
import time


CYCLE_SIZE = 4
CYCLE_PAUSE_SECONDS = 8


def _rate(value: str) -> float:
    rate = float(value)
    if not math.isfinite(rate) or not 1 <= rate <= 100:
        raise argparse.ArgumentTypeError("rate must be between 1 and 100 packets per second")
    return rate


def _count(value: str) -> int:
    count = int(value)
    if count < 1:
        raise argparse.ArgumentTypeError("count must be positive")
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description="Stream synthetic Deauth input over a local Unix socket")
    parser.add_argument("--rate", type=_rate, default=20, help="packets per second during a cycle (default: 20)")
    limit = parser.add_mutually_exclusive_group()
    limit.add_argument("--once", action="store_true", help=f"send one cycle of {CYCLE_SIZE} packets")
    limit.add_argument("--count", type=_count, help="send exactly this many packets and exit")
    args = parser.parse_args()

    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.geteuid()}")
    target = runtime / "deauth-wips-demo/input.sock"
    total = CYCLE_SIZE if args.once else args.count
    sent = 0
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
            channel.settimeout(0.5)
            channel.connect(str(target))
            while total is None or sent < total:
                sequence = sent % 4096
                channel.send(f"DEAUTH1 {sequence}".encode("ascii"))
                sent += 1
                print(f"Sent synthetic Deauth [seq={sequence} total={sent}]", flush=True)
                if total is None and sent % CYCLE_SIZE == 0:
                    time.sleep(CYCLE_PAUSE_SECONDS)
                elif total is None or sent < total:
                    time.sleep(1 / args.rate)
    except KeyboardInterrupt:
        print(f"Stopped after {sent} packets.")
        return 130
    except OSError as error:
        print(f"Local test channel {target}: {error}", file=sys.stderr)
        return 1
    return 0
