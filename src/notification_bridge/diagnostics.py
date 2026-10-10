"""Payload-free diagnostics for the standalone Bridge process."""

from contextlib import contextmanager
import logging
import sys


def report(stage: str, error: BaseException) -> None:
    # Never stringify exceptions: decoder and D-Bus exceptions may hold input.
    print(f"notification_bridge: {stage}: {type(error).__name__}", file=sys.stderr)


class _DiagnosticHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        # dbus-next 0.2.x logs on the root logger, sometimes with raw messages.
        kind = "LibraryDiagnostic"
        if record.exc_info and record.exc_info[0]:
            kind = record.exc_info[0].__name__
        print(f"notification_bridge: dependency: {kind}", file=sys.stderr)


@contextmanager
def private_library_logging():
    """Sanitize dependency logging only while owning the standalone runtime."""
    logger = logging.getLogger()
    handlers, level = logger.handlers[:], logger.level
    logger.handlers = [_DiagnosticHandler()]
    logger.setLevel(logging.WARNING)
    try:
        yield
    finally:
        logger.handlers = handlers
        logger.setLevel(level)
