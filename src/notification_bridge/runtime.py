"""Sequential Bridge runtime and foreground process lifecycle."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import signal
import socket
import sys

from contracts import NOTIFICATION_MAX_MESSAGE_SIZE_BYTES, notification_socket_path
from .config import READ_TIMEOUT_SECONDS, SHUTDOWN_TIMEOUT_SECONDS
from .dbus_adapter import DeliveryError, FreedesktopNotifier, NotificationSink
from .diagnostics import private_library_logging, report
from .local_socket import LocalListener, peer_uid
from .wire import InvalidMessage, decode_message


class NotificationBridge:
    """One sequential receiver, with an injectable sink and isolated test path.

    Production uses the process EUID and contracts.notification_socket_path().
    The optional path/sink are for embedding and later isolated tests, not CLI
    overrides of the production identity or transport policy.
    """

    def __init__(
        self, *, sink: NotificationSink | None = None, socket_path: Path | None = None
    ) -> None:
        self.uid = os.geteuid()
        self.socket_path = (
            notification_socket_path(self.uid) if socket_path is None else Path(socket_path)
        )
        self.sink = FreedesktopNotifier() if sink is None else sink
        self._listener = LocalListener(self.socket_path, self.uid)
        self._connection: socket.socket | None = None

    async def _read(self, connection: socket.socket) -> bytes:
        message = bytearray()
        loop = asyncio.get_running_loop()
        limit = NOTIFICATION_MAX_MESSAGE_SIZE_BYTES
        while True:
            chunk = await loop.sock_recv(connection, min(4096, limit + 1 - len(message)))
            if not chunk:
                return bytes(message)
            message.extend(chunk)
            if len(message) > limit:
                raise InvalidMessage("message_size")

    async def serve(self) -> None:
        """Run until cancelled; startup and unrecoverable errors propagate."""
        listener = await self._listener.open()
        loop = asyncio.get_running_loop()
        while True:
            connection, _ = await loop.sock_accept(listener)
            accepted_at = loop.time()
            self._connection = connection
            try:
                try:
                    if peer_uid(connection) not in (self.uid, 0):
                        raise PermissionError("peer_uid")
                    remaining = READ_TIMEOUT_SECONDS - (loop.time() - accepted_at)
                    message = await asyncio.wait_for(self._read(connection), max(0, remaining))
                    event = decode_message(message)
                except (OSError, ValueError, asyncio.TimeoutError) as error:
                    report("socket_input", error)
                    continue
                finally:
                    connection.close()
                    self._connection = None
                try:
                    await self.sink.notify(event)
                except DeliveryError as error:
                    report(error.stage, error.__cause__ or error)
            finally:
                connection.close()
                self._connection = None

    def stop_io(self) -> None:
        self._listener.stop_accepting()
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def close(self) -> None:
        try:
            self.stop_io()
            self.sink.close()
        finally:
            self._listener.close()


async def _run_session() -> int:
    loop = asyncio.get_running_loop()
    bridge = NotificationBridge()
    stop = asyncio.Event()
    previous_handlers = {}
    previous_exception_handler = loop.get_exception_handler()
    worker = None
    stop_waiter = None
    exit_code = 0
    callback_failed = False

    def request_stop() -> None:
        if not stop.is_set():
            stop.set()
            bridge.stop_io()

    def callback_error(_loop, context) -> None:
        nonlocal callback_failed
        callback_failed = True
        error = context.get("exception")
        report("asyncio", error if isinstance(error, BaseException) else RuntimeError())
        request_stop()

    try:
        loop.set_exception_handler(callback_error)
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[signum] = signal.getsignal(signum)
            loop.add_signal_handler(signum, request_stop)
        worker = asyncio.create_task(bridge.serve())
        stop_waiter = asyncio.create_task(stop.wait())
        done, _ = await asyncio.wait((worker, stop_waiter), return_when=asyncio.FIRST_COMPLETED)
        if worker in done and not stop.is_set():
            await worker
            raise RuntimeError("unexpected_receiver_exit")
    except Exception as error:
        report("runtime", error)
        exit_code = 1
    finally:
        bridge.stop_io()
        tasks = [task for task in (worker, stop_waiter) if task is not None]
        for task in tasks:
            task.cancel()
        if tasks:
            # All owned coroutines cooperate with cancellation; no background
            # retry workers or blocking socket calls survive this boundary.
            _, pending = await asyncio.wait(tasks, timeout=SHUTDOWN_TIMEOUT_SECONDS)
            for task in tasks:
                if task in pending:
                    task.cancel()
                elif not task.cancelled():
                    error = task.exception()
                    if error is not None and not stop.is_set():
                        exit_code = 1
        try:
            bridge.close()
        except Exception as error:
            report("cleanup", error)
            exit_code = 1
        for signum, handler in previous_handlers.items():
            loop.remove_signal_handler(signum)
            signal.signal(signum, handler)
        loop.set_exception_handler(previous_exception_handler)
    return 1 if callback_failed else exit_code


def run() -> int:
    """Run the Linux user-session service on the main thread, returning 0/1."""
    with private_library_logging():
        try:
            if sys.platform != "linux" or not hasattr(socket, "SO_PEERCRED"):
                raise RuntimeError("linux_required")
            return asyncio.run(_run_session())
        except Exception as error:
            report("startup", error)
            return 1
