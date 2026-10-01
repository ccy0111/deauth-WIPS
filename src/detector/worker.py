"""Reusable single-consumer queue loop; daemon assembly belongs to Bootstrap."""

from __future__ import annotations

from queue import Empty, Queue
from threading import Event

from contracts import NormalizedEvent

from .detector import Detector, DetectorOutput, _component_failure
from .parameters import _finite_number


class DetectorWorker:
    """Own a Detector and forward immutable outputs to an in-process FIFO queue.

    Run once in a thread owned by Bootstrap. The output queue must be unbounded
    so notification consumers cannot block detection or cooperative shutdown.
    """

    def __init__(
        self,
        detector: Detector,
        input_queue: Queue[NormalizedEvent],
        output_queue: Queue[DetectorOutput],
        *,
        poll_interval: float = 0.05,
    ) -> None:
        if not isinstance(detector, Detector):
            raise TypeError("detector must be a Detector")
        if output_queue.maxsize > 0:
            raise ValueError("output_queue must be unbounded")
        if _finite_number("poll_interval", poll_interval) <= 0:
            raise ValueError("poll_interval must be positive")
        self._detector = detector
        self._input_queue = input_queue
        self._output_queue = output_queue
        self._poll_interval = poll_interval
        self._stop_requested = Event()
        self._started = False

    def stop(self) -> None:
        """Request shutdown; the owner joins its thread to await completion."""
        self._stop_requested.set()

    def run(self) -> None:
        """Process queued events or advance the clock when the queue is idle."""
        if self._started:
            raise RuntimeError("DetectorWorker.run may only be called once")
        self._started = True
        try:
            while not self._stop_requested.is_set() and not self._detector.closed:
                try:
                    event = self._input_queue.get(timeout=self._poll_interval)
                except Empty:
                    if not self._stop_requested.is_set():
                        self._publish(self._detector.advance_time())
                    continue
                try:
                    if self._stop_requested.is_set():
                        break
                    self._publish(self._detector.process_event(event))
                finally:
                    self._input_queue.task_done()
        except Exception as error:
            # Try to report an unexpected worker/transport failure once. If the
            # queue cannot carry that failure either, propagate to the owner.
            if self._detector.failure is None:
                self._output_queue.put(_component_failure(error))
            else:
                raise
        finally:
            self._detector.close()

    def _publish(self, outputs: tuple[DetectorOutput, ...]) -> None:
        for output in outputs:
            self._output_queue.put(output)
