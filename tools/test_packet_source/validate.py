#!/usr/bin/env python3
"""Exercise TestPacketSource through the real PacketCapture boundary."""

from __future__ import annotations

from dataclasses import asdict
import json
from queue import Empty, Queue, SimpleQueue
import sys
import time

from packet_capture import PacketCapture

from .frames import beacon_frame, deauthentication_frame, disassociation_frame
from .source import ScheduledPacket, TestPacketSource


def _drain(queue: Queue) -> list:
    values = []
    while True:
        try:
            values.append(queue.get_nowait())
        except Empty:
            return values


def main() -> int:
    started = time.monotonic()
    clock = lambda: time.monotonic() - started
    source = TestPacketSource(
        [
            ScheduledPacket(0.00, beacon_frame(1)),
            ScheduledPacket(0.01, disassociation_frame(2)),
            ScheduledPacket(0.02, deauthentication_frame(3)),
            ScheduledPacket(0.03, deauthentication_frame(3, retry=True)),
        ],
        clock,
        remain_open=True,
    )
    events = Queue(maxsize=16)
    failures = SimpleQueue()
    capture = PacketCapture(
        source,
        events,
        failures,
        clock,
        frame_scope="deauth",
    )
    capture.start()
    if not capture.ready.wait(1):
        capture.stop()
        capture.join(1)
        print(json.dumps({"status": "failed", "reason": "source not ready"}))
        return 1

    deadline = time.monotonic() + 1
    while capture.snapshot().observed < 4 and time.monotonic() < deadline:
        time.sleep(0.005)
    capture.stop()
    capture.join(1)

    normalized = _drain(events)
    failures_found = []
    while True:
        try:
            failures_found.append(failures.get_nowait())
        except Empty:
            break

    checks = {
        "capture_stopped": not capture.is_alive(),
        "source_closed": source.closed,
        "all_raw_packets_delivered": source.delivered_count == 4,
        "deauth_filter_count": len(normalized) == 2,
        "sequence_preserved": [event.sequence_number for event in normalized]
        == [3, 3],
        "retry_preserved": [event.retry for event in normalized]
        == [False, True],
        "no_failure": not failures_found,
    }
    success = all(checks.values())
    print(
        json.dumps(
            {
                "status": "passed" if success else "failed",
                "checks": checks,
                "capture_stats": asdict(capture.snapshot()),
            },
            sort_keys=True,
        )
    )
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
