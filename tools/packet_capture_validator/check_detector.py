"""Check Capture -> queue -> offline Detector with a fixture or finished PCAP."""

import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
from queue import Empty, Queue, SimpleQueue
import tempfile

from src.contracts import NormalizedEvent
from src.packet_capture import PacketCapture, PcapSource
from src.packet_capture.capture import MAC_PATTERN
from src.packet_capture.sources import PcapSink
from tools.detector_parameter_tuner.detector import detect
from tools.detector_parameter_tuner.models import DetectorParams
from .make_fixture import fixture_packets


PARAMETERS = (Path(__file__).resolve().parents[1] / "detector_parameter_tuner"
              / "tuning-result" / "final-test.json")


def check(path, *, timestamp_policy="strict", max_events=100_000):
    """Collect a finite input; fail before detection if capture was incomplete."""
    params = DetectorParams(**json.loads(PARAMETERS.read_text())["detector_params"])
    queue, failures = Queue(maxsize=1024), SimpleQueue()
    source = PcapSource(path, timestamp_policy=timestamp_policy)
    capture = PacketCapture(source, queue, failures, lambda: source.event_time,
                            frame_scope="deauth")
    events = []
    capture.start()
    try:
        while capture.is_alive() or not queue.empty():
            try:
                event = queue.get(timeout=.1)
            except Empty:
                continue
            if type(event) is not NormalizedEvent:
                raise TypeError("Capture did not emit the shared NormalizedEvent")
            if len(events) >= max_events:
                raise ValueError(f"Offline demo limit exceeded: {max_events} events")
            if events and event.event_time - events[0].event_time > 3600:
                raise ValueError("Offline demo limit exceeded: 3600 seconds")
            events.append(event)
        capture.join()
        if not failures.empty():
            raise RuntimeError(failures.get_nowait().diagnostic_message)
    finally:
        capture.stop()
        capture.join()

    # The current tuner consumes the complete finite list before classifying it.
    # Pass the actual shared objects; do not serialize or replace their class.
    results = detect(events, params)
    states = Counter(result.state.value for result in results)
    return {
        "status": "completed", "mode": "offline_detector_check",
        "observed": capture.snapshot().observed,
        "detector_input_events": len(events),
        "event_class": f"{NormalizedEvent.__module__}.{NormalizedEvent.__name__}",
        "detection_results": len(results),
        "states": {state: states[state] for state in ("NORMAL", "WARNING", "ATTACK")},
        "first_result": ({"state": results[0].state.value,
                          "score": results[0].score,
                          "evidence": asdict(results[0].evidence)} if results else None),
        "pcap_time_policy": source.timestamp_policy,
        "timestamp_adjustments": source.timestamp_adjustments,
        "max_timestamp_adjustment_seconds": source.max_timestamp_adjustment_seconds,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read", type=Path, help="finished PCAP; omit for anonymous 7-packet fixture")
    parser.add_argument("--pcap-time-policy", choices=("strict", "clamp"), default="strict")
    args = parser.parse_args(argv)
    if args.read and not args.read.is_file():
        parser.error("input PCAP does not exist")
    try:
        if args.read:
            summary = check(args.read, timestamp_policy=args.pcap_time_policy)
        else:
            with tempfile.TemporaryDirectory(prefix="wips-detector-check-") as folder:
                path = Path(folder) / "fixture.pcap"
                with PcapSink(path, max_bytes=1024 * 1024) as sink:
                    for packet in fixture_packets():
                        sink.write(packet)
                summary = check(path, timestamp_policy=args.pcap_time_policy)
    except (OSError, ValueError, TypeError, RuntimeError) as error:
        print(json.dumps({"status": "failed", "diagnostic": MAC_PATTERN.sub("<redacted-mac>", str(error))}))
        return 1
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
