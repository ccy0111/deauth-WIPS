"""Composition root and lifecycle owner for one wipsd process run."""

from __future__ import annotations

from queue import Empty, Queue, SimpleQueue
import signal
import sys
from threading import Event, Thread
import time
from types import FrameType
from typing import Callable

from contracts import ComponentFailure, DetectionResult
from detector import Detector, DetectorWorker
from event_handler import EventHandler, LogWriter, NotificationClient
from packet_capture import LinuxMonitorSource, PacketCapture
from packet_capture.sources import PacketSource

from .config import (
    DETECTOR_OUTPUT_QUEUE_MAXSIZE,
    DETECTOR_POLL_INTERVAL_SECONDS,
    EVENT_HANDLER_POLL_INTERVAL_SECONDS,
    NORMALIZED_EVENT_QUEUE_MAXSIZE,
    PACKET_CAPTURE_BSSID_FILTER,
    PACKET_CAPTURE_FAILURE_PRIORITY,
    PACKET_CAPTURE_FRAME_SCOPE,
    PACKET_CAPTURE_PUT_TIMEOUT_SECONDS,
    PACKET_CAPTURE_WRITE_PATH,
)


SUCCESS_EXIT_CODE = 0
FAILURE_EXIT_CODE = 1


class _WorkerTarget:
    """Keep a target exception observable by the lifecycle owner."""

    def __init__(self, target: Callable[[], None]) -> None:
        self._target = target
        self.error: BaseException | None = None

    def __call__(self) -> None:
        try:
            self._target()
        except BaseException as error:
            self.error = error


def run(
    *,
    interface: str,
    channel: int,
    notification_user_id: int,
) -> int:
    """Assemble and run one foreground wipsd monitoring session."""

    return run_pipeline(
        lambda: LinuxMonitorSource(interface, channel), LogWriter,
        lambda: NotificationClient(notification_user_id),
    )


def run_pipeline(
    source_factory: Callable[[], PacketSource],
    log_writer_factory: Callable[[], LogWriter],
    notification_factory: Callable[[], NotificationClient],
) -> int:
    """Run the common capture, detection, and event-handling pipeline."""

    stop_requested = Event()
    component_failed = Event()
    capture: PacketCapture | None = None
    detector_worker: DetectorWorker | None = None
    detector_thread: Thread | None = None
    detector_target: _WorkerTarget | None = None
    capture_started = False
    detector_started = False
    previous_handlers: dict[signal.Signals, signal.Handlers] = {}

    def request_stop() -> None:
        stop_requested.set()

    def handle_signal(
        signum: int,
        frame: FrameType | None,
    ) -> None:
        del signum, frame
        request_stop()

    try:
        if PACKET_CAPTURE_FAILURE_PRIORITY is not True:
            raise RuntimeError(
                "Packet Capture failure priority must be enabled"
            )

        event_queue = Queue(maxsize=NORMALIZED_EVENT_QUEUE_MAXSIZE)
        detector_output_queue = Queue(maxsize=DETECTOR_OUTPUT_QUEUE_MAXSIZE)
        capture_failure_queue = SimpleQueue()

        clock_origin = 0.0

        def session_clock() -> float:
            return time.monotonic() - clock_origin

        source = source_factory()
        detector = Detector(session_clock)
        detector_worker = DetectorWorker(
            detector,
            event_queue,
            detector_output_queue,
            poll_interval=DETECTOR_POLL_INTERVAL_SECONDS,
        )
        detector_target = _WorkerTarget(detector_worker.run)
        detector_thread = Thread(
            target=detector_target,
            name="detector-worker",
            daemon=False,
        )
        capture = PacketCapture(
            source,
            event_queue,
            capture_failure_queue,
            session_clock,
            bssid=PACKET_CAPTURE_BSSID_FILTER,
            frame_scope=PACKET_CAPTURE_FRAME_SCOPE,
            put_timeout=PACKET_CAPTURE_PUT_TIMEOUT_SECONDS,
            write_path=PACKET_CAPTURE_WRITE_PATH,
        )
        event_handler = EventHandler(
            log_writer_factory(),
            notification_factory(),
            request_stop,
        )

        for handled_signal in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[handled_signal] = signal.getsignal(handled_signal)
            signal.signal(handled_signal, handle_signal)

        # Establish the shared time origin immediately before the workers are
        # started, so capture timestamps and Detector window progress use the
        # same capture-session-relative clock.
        clock_origin = time.monotonic()
        detector_thread.start()
        detector_started = True
        capture.start()
        capture_started = True

        while not stop_requested.is_set():
            capture_failure = _get_nowait(capture_failure_queue)
            if capture_failure is not None:
                _handle_failure(event_handler, capture_failure, component_failed)
                continue

            detector_output = _get_with_timeout(
                detector_output_queue,
                EVENT_HANDLER_POLL_INTERVAL_SECONDS,
            )

            # A capture failure that arrived during the timed wait takes
            # precedence over the detector item held by this iteration.
            capture_failure = _get_nowait(capture_failure_queue)
            if capture_failure is not None:
                _handle_failure(event_handler, capture_failure, component_failed)
                if detector_output is not None:
                    detector_output_queue.task_done()
                continue

            if detector_output is not None:
                try:
                    _dispatch_detector_output(
                        event_handler,
                        detector_output,
                        component_failed,
                    )
                finally:
                    detector_output_queue.task_done()
                continue

            if not capture.is_alive():
                raise RuntimeError(
                    "Packet Capture stopped without reporting ComponentFailure"
                )
            if not detector_thread.is_alive():
                if detector_target.error is not None:
                    raise RuntimeError(
                        "Detector Worker stopped without reporting ComponentFailure"
                    ) from detector_target.error
                raise RuntimeError(
                    "Detector Worker stopped without reporting ComponentFailure"
                )

        return FAILURE_EXIT_CODE if component_failed.is_set() else SUCCESS_EXIT_CODE
    except Exception as error:
        print(f"wipsd: {type(error).__name__}: {error}", file=sys.stderr)
        return FAILURE_EXIT_CODE
    finally:
        stop_requested.set()
        if capture is not None:
            capture.stop()
        if detector_worker is not None:
            detector_worker.stop()
        if capture_started:
            capture.join()
        if detector_started and detector_thread is not None:
            detector_thread.join()
        for handled_signal, previous_handler in previous_handlers.items():
            signal.signal(handled_signal, previous_handler)


def _get_nowait(queue: SimpleQueue) -> object | None:
    try:
        return queue.get_nowait()
    except Empty:
        return None


def _get_with_timeout(queue: Queue, timeout: float) -> object | None:
    try:
        return queue.get(timeout=timeout)
    except Empty:
        return None


def _handle_failure(
    event_handler: EventHandler,
    value: object,
    component_failed: Event,
) -> None:
    if not isinstance(value, ComponentFailure):
        raise TypeError("Packet Capture failure queue contained an invalid value")
    component_failed.set()
    event_handler.handle_component_failure(value)


def _dispatch_detector_output(
    event_handler: EventHandler,
    value: object,
    component_failed: Event,
) -> None:
    if isinstance(value, DetectionResult):
        event_handler.handle_detection_result(value)
        return
    if isinstance(value, ComponentFailure):
        component_failed.set()
        event_handler.handle_component_failure(value)
        return
    raise TypeError("Detector output queue contained an invalid value")
