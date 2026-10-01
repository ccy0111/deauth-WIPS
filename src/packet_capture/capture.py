"""Bounded, ordered delivery of management frames to the Detector."""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import math
from pathlib import Path
from queue import Full, Queue, SimpleQueue
import re
from threading import Event, Lock, Thread
from typing import Callable
from uuid import uuid4

from scapy.layers.dot11 import Dot11

from src.contracts import ComponentFailure, FailureSource, NormalizedEvent
from .sources import PacketSource, PcapSink


MAC_PATTERN = re.compile(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}")


def _address(value: str | None) -> str | None:
    return value.lower() if value and MAC_PATTERN.fullmatch(value) else None


def normalize_packet(packet, *, source_id: str, record_id: str,
                     event_time: float, bssid: str | None = None,
                     frame_scope: str = "management") -> NormalizedEvent | None:
    """Normalize management headers; retry removal belongs to the Detector.

    Management frames use addr2/addr1/addr3 as SA/DA/BSSID. Data and control
    frames are excluded, so their different address mappings cannot leak in.
    """
    if frame_scope not in ("management", "disconnect", "deauth"):
        raise ValueError("frame_scope must be management, disconnect or deauth")
    if bssid is not None and not MAC_PATTERN.fullmatch(bssid):
        raise ValueError("bssid must be a MAC address")
    header = packet.getlayer(Dot11)
    if header is None or header.type != 0:
        return None
    if frame_scope == "disconnect" and header.subtype not in (10, 12):
        return None
    if frame_scope == "deauth" and header.subtype != 12:
        return None
    address = _address(header.addr3)
    if bssid is not None and address != bssid.lower():
        return None
    return NormalizedEvent(
        source_id=source_id, source_record_id=record_id, event_time=event_time,
        frame_type=int(header.type),
        frame_subtype=int(header.subtype) if header.subtype is not None else None,
        sa=_address(header.addr2), da=_address(header.addr1), bssid=address,
        sequence_number=int(header.SC) >> 4 if header.SC is not None else None,
        retry=bool(int(header.FCfield) & 0x08) if header.FCfield is not None else None,
    )


@dataclass
class CaptureStats:
    observed: int = 0
    emitted: int = 0
    ignored: int = 0
    deauth: int = 0
    disassoc: int = 0
    beacon: int = 0
    last_event_time: float | None = None


class PacketCapture(Thread):
    """One capture session, one producer thread, one bounded output queue.

    The caller owns the session clock and both queues. The failure queue is
    separate from the bounded data queue; this worker emits at most one failure.
    Sources must finish read(timeout) within a bounded time, including at idle.
    """

    def __init__(self, source: PacketSource, events: Queue,
                 failures: SimpleQueue, clock: Callable[[], float], *,
                 bssid: str | None = None, frame_scope: str = "management",
                 put_timeout: float = 0.25, write_path: Path | None = None,
                 max_pcap_bytes: int = 64 * 1024 * 1024):
        super().__init__(name="packet-capture", daemon=False)
        if events.maxsize <= 0:
            raise ValueError("events must be a bounded queue")
        if not math.isfinite(put_timeout) or put_timeout <= 0:
            raise ValueError("put_timeout must be finite and positive")
        if frame_scope not in ("management", "disconnect", "deauth"):
            raise ValueError("frame_scope must be management, disconnect or deauth")
        if bssid is not None and not MAC_PATTERN.fullmatch(bssid):
            raise ValueError("bssid must be a MAC address")
        if max_pcap_bytes < 24:
            raise ValueError("max_pcap_bytes must allow a PCAP header")
        self.source = source
        self.events = events
        self.failures = failures
        self.clock = clock
        self.source_id = uuid4().hex
        self.bssid = bssid.lower() if bssid else None
        self.frame_scope = frame_scope
        self.put_timeout = put_timeout
        self.write_path = write_path
        self.max_pcap_bytes = max_pcap_bytes
        self.stop_requested = Event()
        self.ready = Event()
        self._stats = CaptureStats()
        self._lock = Lock()

    def stop(self) -> None:
        self.stop_requested.set()

    def snapshot(self) -> CaptureStats:
        with self._lock:
            return replace(self._stats)

    def run(self) -> None:
        try:
            with ExitStack() as stack:
                source = stack.enter_context(self.source)
                sink = (stack.enter_context(PcapSink(self.write_path, self.max_pcap_bytes))
                        if self.write_path else None)
                self.ready.set()
                previous_time = -math.inf
                while not self.stop_requested.is_set():
                    try:
                        packet = source.read(timeout=0.2)
                    except StopIteration:
                        break
                    if packet is None or self.stop_requested.is_set():
                        continue
                    event_time = self.clock()
                    if not math.isfinite(event_time) or event_time < 0 or event_time < previous_time:
                        raise ValueError("capture clock must be finite, nonnegative and nondecreasing")
                    previous_time = event_time
                    with self._lock:
                        self._stats.observed += 1
                        record_id = str(self._stats.observed)
                    event = normalize_packet(
                        packet, source_id=self.source_id, record_id=record_id,
                        event_time=event_time, bssid=self.bssid, frame_scope=self.frame_scope,
                    )
                    if event is None:
                        with self._lock:
                            self._stats.ignored += 1
                        continue
                    try:
                        self.events.put(event, timeout=self.put_timeout)
                    except Full as error:
                        if self.stop_requested.is_set():
                            break
                        raise RuntimeError("Detector input queue is full; capture stopped") from error
                    with self._lock:
                        self._stats.emitted += 1
                        self._stats.deauth += event.frame_subtype == 12
                        self._stats.disassoc += event.frame_subtype == 10
                        self._stats.beacon += event.frame_subtype == 8
                        self._stats.last_event_time = event_time
                    if sink is not None:
                        sink.write(packet)
        except Exception as error:
            message = MAC_PATTERN.sub("<redacted-mac>", f"{type(error).__name__}: {error}")
            self.failures.put(ComponentFailure(
                source=FailureSource.PACKET_CAPTURE,
                occurred_at=datetime.now(timezone.utc).isoformat(),
                diagnostic_message=message,
            ))
