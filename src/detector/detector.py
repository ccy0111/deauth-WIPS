"""Incremental windows on the capture session's shared monotonic time axis."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from math import floor

from contracts import ComponentFailure, DetectionResult, FailureSource, NormalizedEvent

from .parameters import _Parameters, _finite_number
from .rules import classify_window


DetectorOutput = DetectionResult | ComponentFailure


@dataclass(slots=True)
class _Window:
    start: float
    end: float
    events: list[NormalizedEvent] = field(default_factory=list)


@dataclass(slots=True)
class _Source:
    anchor: float
    windows: dict[int, _Window] = field(default_factory=dict)


def _component_failure(error: Exception) -> ComponentFailure:
    return ComponentFailure(
        source=FailureSource.DETECTOR,
        occurred_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        diagnostic_message=str(error).strip() or type(error).__name__,
    )


class Detector:
    """Consume FIFO events and emit completed window decisions.

    One owner must serialize all calls. ``monotonic_clock`` must be the exact
    capture-relative clock used to populate NormalizedEvent.event_time.
    Construction snapshots contracts.params; a new session uses a new instance.
    """

    def __init__(self, monotonic_clock: Callable[[], float]) -> None:
        if not callable(monotonic_clock):
            raise TypeError("monotonic_clock must be callable")
        self._params = _Parameters.from_shared()
        self._clock = monotonic_clock
        self._sources: dict[str, _Source] = {}
        self._last_clock: float | None = None
        self._completed_before = float("-inf")
        self._closed = False
        self._failure: ComponentFailure | None = None

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def failure(self) -> ComponentFailure | None:
        return self._failure

    def process_event(self, event: NormalizedEvent) -> tuple[DetectorOutput, ...]:
        """Accept one FIFO event, completing windows preceding its timestamp.

        Do not advance directly to processing time here: other earlier packets
        may still be queued. Idle-time completion is performed by advance_time.
        Late events can affect open windows only; completed windows stay final.
        """
        self._require_open()
        try:
            if not isinstance(event, NormalizedEvent):
                raise TypeError("event must be a NormalizedEvent")
            now = self._read_clock()
            if event.event_time > now:
                raise ValueError("event_time is ahead of the shared monotonic clock")
            results = self._advance(max(self._completed_before, event.event_time))
            source = self._sources.setdefault(event.source_id, _Source(event.event_time))
            self._add_event(source, event)
            return tuple(results)
        except Exception as error:
            return self._fail(error)

    def advance_time(self) -> tuple[DetectorOutput, ...]:
        """Complete elapsed windows, including during packet silence.

        The queue owner calls this after consuming available queued events.
        This call establishes a finalization frontier for subsequent late input.
        """
        self._require_open()
        try:
            return tuple(self._advance(self._read_clock()))
        except Exception as error:
            return self._fail(error)

    def close(self) -> None:
        """Discard pending windows; shutdown never flushes a final window."""
        self._sources.clear()
        self._closed = True

    def _require_open(self) -> None:
        if self._closed:
            raise RuntimeError("Detector is closed; create a new instance for a new session")

    def _read_clock(self) -> float:
        now = _finite_number("monotonic_clock", self._clock())
        if self._last_clock is not None and now < self._last_clock:
            raise ValueError("shared monotonic clock moved backwards")
        self._last_clock = now
        return now

    def _add_event(self, source: _Source, event: NormalizedEvent) -> None:
        params = self._params
        offset = event.event_time - source.anchor
        # Check one extra index on either side against the actual boundaries.
        # This avoids dropping boundary packets due to quotient rounding.
        first = max(0, floor((offset - params.window_size) / params.window_stride) - 1)
        last = floor(offset / params.window_stride) + 1
        for index in range(first, last + 1):
            start = source.anchor + index * params.window_stride
            end = start + params.window_size
            if not start <= event.event_time <= end or end < self._completed_before:
                continue
            if end <= start:
                raise ValueError("window duration is not representable on the clock time axis")
            window = source.windows.setdefault(index, _Window(start, end))
            window.events.append(event)

    def _advance(self, now: float) -> list[DetectionResult]:
        self._completed_before = now
        completed = [
            (source_id, source, index, window)
            for source_id, source in self._sources.items()
            for index, window in source.windows.items()
            if window.end < now
        ]
        # Stable ordering preserves source arrival order when window ends tie.
        completed.sort(key=lambda item: item[3].end)
        results: list[DetectionResult] = []
        for source_id, source, index, window in completed:
            results.extend(classify_window(
                source_id, window.start, window.end, window.events, self._params
            ))
            del source.windows[index]
        return results

    def _fail(self, error: Exception) -> tuple[ComponentFailure]:
        self._failure = _component_failure(error)
        self.close()
        return (self._failure,)
