"""Scheduled PacketSource implementation for deterministic integration tests."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
import math
from threading import Event
import time


@dataclass(frozen=True, slots=True)
class ScheduledPacket:
    """A raw packet made readable at a session-relative clock value."""

    at: float
    packet: object

    def __post_init__(self) -> None:
        if isinstance(self.at, bool) or not isinstance(self.at, (int, float)):
            raise TypeError("at must be a number")
        if not math.isfinite(self.at) or self.at < 0:
            raise ValueError("at must be finite and nonnegative")
        object.__setattr__(self, "at", float(self.at))


class TestPacketSource:
    """Yield scheduled raw packets, bounded idle reads, or one fatal error.

    The source implements ``packet_capture.sources.PacketSource`` without
    importing or imitating Packet Capture's normalized event contract.
    """

    __test__ = False

    def __init__(
        self,
        packets: Iterable[ScheduledPacket],
        clock: Callable[[], float],
        *,
        failure_at: float | None = None,
        failure: BaseException | None = None,
        remain_open: bool = True,
    ) -> None:
        if not callable(clock):
            raise TypeError("clock must be callable")
        scheduled = tuple(packets)
        if not all(isinstance(item, ScheduledPacket) for item in scheduled):
            raise TypeError("packets must contain ScheduledPacket values")
        if any(
            scheduled[index].at > scheduled[index + 1].at
            for index in range(len(scheduled) - 1)
        ):
            raise ValueError("packets must be ordered by nondecreasing time")
        if failure_at is not None:
            if isinstance(failure_at, bool) or not isinstance(
                failure_at, (int, float)
            ):
                raise TypeError("failure_at must be a number")
            if not math.isfinite(failure_at) or failure_at < 0:
                raise ValueError("failure_at must be finite and nonnegative")
            failure_at = float(failure_at)
        if failure is not None and failure_at is None:
            raise ValueError("failure requires failure_at")
        if failure is not None and not isinstance(failure, Exception):
            raise TypeError("failure must be an Exception")
        if failure_at is not None and failure is None:
            failure = OSError("test packet source became unavailable")

        self._packets = scheduled
        self._clock = clock
        self._failure_at = failure_at
        self._failure = failure
        self._remain_open = bool(remain_open)
        self._index = 0
        self._entered = False
        self._closed = False
        self._failure_raised = False
        self._waiter = Event()

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def delivered_count(self) -> int:
        return self._index

    def __enter__(self):
        if self._entered:
            raise RuntimeError("test packet source cannot be entered twice")
        self._entered = True
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        del exc_type, exc_value, traceback
        self._closed = True
        self._waiter.set()

    def read(self, timeout: float):
        """Return one due packet, None on idle timeout, or raise configured error."""

        if not self._entered or self._closed:
            raise RuntimeError("test packet source is not open")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise TypeError("timeout must be a number")
        if not math.isfinite(timeout) or timeout < 0:
            raise ValueError("timeout must be finite and nonnegative")

        real_deadline = time.monotonic() + float(timeout)
        while True:
            now = self._read_clock()
            if (
                self._failure_at is not None
                and not self._failure_raised
                and now >= self._failure_at
            ):
                self._failure_raised = True
                assert self._failure is not None
                raise self._failure

            if self._index < len(self._packets):
                scheduled = self._packets[self._index]
                if now >= scheduled.at:
                    self._index += 1
                    return scheduled.packet
            elif not self._remain_open and self._failure_at is None:
                raise StopIteration

            remaining = real_deadline - time.monotonic()
            if remaining <= 0:
                return None
            self._waiter.wait(min(remaining, 0.01))

    def _read_clock(self) -> float:
        value = self._clock()
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("clock must return a number")
        value = float(value)
        if not math.isfinite(value) or value < 0:
            raise ValueError("clock must return a finite nonnegative value")
        return value
