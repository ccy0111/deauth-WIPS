#!/usr/bin/env python3
"""Run Packet Capture with a diagnostic queue consumer, without a Detector."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
from queue import Empty, Queue, SimpleQueue
import signal
import sys
import time

# Support direct invocation without installing the repository as a package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.packet_capture import LinuxMonitorSource, PacketCapture, PcapSource
from src.packet_capture.capture import MAC_PATTERN


def positive_number(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be finite and positive")
    return number


def positive_integer(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def mac_address(value):
    if not MAC_PATTERN.fullmatch(value):
        raise argparse.ArgumentTypeError("must be a MAC address")
    return value.lower()


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--iface", help="prepared Linux monitor interface, e.g. mon0")
    source.add_argument("--read", type=Path, help="completed PCAP/PCAPNG file")
    parser.add_argument("--pcap-time-policy", choices=("strict", "clamp"),
                        help="--read only: reject backward timestamps (default: strict) or clamp event time")
    parser.add_argument("--channel", type=positive_integer, help="required live channel; verify only")
    parser.add_argument("--bssid", type=mac_address, help="filter by BSSID; omit for all")
    parser.add_argument("--frames", choices=("management", "disconnect", "deauth"),
                        default="management",
                        help="management: all management; disconnect: deauth + disassoc; deauth: deauth only")
    parser.add_argument("--duration", type=positive_number, help="live duration in seconds; omit to keep running")
    parser.add_argument("--queue-size", type=positive_integer, default=1024)
    parser.add_argument("--put-timeout", type=positive_number, default=0.25)
    parser.add_argument("--summary-interval", type=positive_number, default=2.0)
    parser.add_argument("--write", type=Path, help="save matching raw frames to a NEW private PCAP")
    parser.add_argument("--max-pcap-mib", type=positive_integer, default=64)
    args = parser.parse_args(argv)
    if args.iface and args.channel is None:
        parser.error("--iface requires --channel; configure monitor mode and a fixed channel first")
    if args.read and (args.channel is not None or args.duration is not None):
        parser.error("--channel and --duration apply only to live capture")
    if args.pcap_time_policy and not args.read:
        parser.error("--pcap-time-policy applies only to --read")
    if args.read and not args.read.is_file():
        parser.error("input PCAP does not exist")
    if args.write and args.write.exists():
        parser.error("output already exists; choose a new PCAP path")
    return args


def main(argv=None):
    args = arguments(argv)
    events = Queue(maxsize=args.queue_size)
    failures = SimpleQueue()
    started = time.monotonic()
    if args.read:
        source = PcapSource(args.read, timestamp_policy=args.pcap_time_policy or "strict")
        clock = lambda: source.event_time
    else:
        source = LinuxMonitorSource(args.iface, args.channel)
        clock = lambda: time.monotonic() - started
    capture = PacketCapture(
        source, events, failures, clock, bssid=args.bssid,
        frame_scope=args.frames, put_timeout=args.put_timeout,
        write_path=args.write, max_pcap_bytes=args.max_pcap_mib * 1024 * 1024,
    )
    previous_handlers = {}
    for signum in (signal.SIGINT, signal.SIGTERM):
        previous_handlers[signum] = signal.signal(signum, lambda *_: capture.stop())
    consumed = 0

    def report(status, diagnostic=None):
        values = {"status": status, "source_id": capture.source_id,
                  **asdict(capture.snapshot()), "consumed": consumed,
                  "queued": events.qsize(), "elapsed_seconds": round(time.monotonic() - started, 3)}
        if args.read:
            values.update(
                pcap_time_policy=source.timestamp_policy,
                timestamp_adjustments=source.timestamp_adjustments,
                max_timestamp_adjustment_seconds=source.max_timestamp_adjustment_seconds,
            )
        if diagnostic:
            values["diagnostic"] = diagnostic
        print(json.dumps(values), flush=True)

    try:
        capture.start()
        last_report = time.monotonic()
        while capture.is_alive() or not events.empty():
            if args.duration and time.monotonic() - started >= args.duration:
                capture.stop()
            try:
                events.get(timeout=0.1)
                consumed += 1
            except Empty:
                pass
            now = time.monotonic()
            if now - last_report >= args.summary_interval:
                report("running" if capture.ready.is_set() else "starting")
                last_report = now
        capture.join()
        try:
            failure = failures.get_nowait()
        except Empty:
            report("stopped" if capture.stop_requested.is_set() else "completed")
            return 0
        report("failed", failure.diagnostic_message)
        return 1
    finally:
        capture.stop()
        if capture.ident is not None:
            capture.join()
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    sys.exit(main())
