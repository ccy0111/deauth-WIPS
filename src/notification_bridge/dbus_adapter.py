"""Freedesktop Notify adapter using dbus-next's asyncio client."""

from __future__ import annotations

import asyncio
import os
import socket
from typing import Protocol

from dbus_next import BusType, Message, MessageType
from dbus_next.aio import MessageBus

from contracts import NotificationEvent
from .config import DBUS_CALL_TIMEOUT_SECONDS, DBUS_CONNECT_TIMEOUT_SECONDS


class NotificationSink(Protocol):
    async def notify(self, event: NotificationEvent) -> None: ...

    def close(self) -> None: ...


class DeliveryError(RuntimeError):
    """An adapter failure carrying only a fixed processing stage."""

    def __init__(self, stage: str) -> None:
        super().__init__(stage)
        self.stage = stage


def create_notify_message(event: NotificationEvent) -> Message:
    """Build a D-Bus message without connecting to a bus."""
    if not isinstance(event, NotificationEvent):
        raise TypeError("event must be a NotificationEvent")
    return Message(
        destination="org.freedesktop.Notifications",
        path="/org/freedesktop/Notifications",
        interface="org.freedesktop.Notifications",
        member="Notify",
        signature="susssasa{sv}i",
        body=["Deauth WIPS", 0, "", event.title, event.body, [], {}, -1],
    )


class _SessionBus(MessageBus):
    """Contain the dbus-next 0.2.x transport compatibility code here.

    Its normal constructor performs a blocking connect, and disconnect does
    not close descriptors during incomplete authentication. Defer socket
    connection to asyncio and explicitly release owned descriptors on reset.
    This private hook is tied to the declared dbus-next >=0.2.3,<0.3 range.
    """

    def _setup_socket(self) -> None:
        transport, options = self._bus_address[0]
        if transport == "unix":
            if "path" in options:
                self._endpoint = options["path"]
            elif "abstract" in options:
                self._endpoint = "\0" + options["abstract"]
            else:
                raise ValueError("bus_address")
            family = socket.AF_UNIX
        elif transport == "tcp":
            family = (
                socket.AF_INET6 if options.get("family") == "ipv6"
                else socket.AF_INET
            )
            self._endpoint = (options["host"], int(options["port"]))
        else:
            raise ValueError("bus_transport")
        self._sock = socket.socket(family, socket.SOCK_STREAM)
        self._sock.setblocking(False)
        self._stream = self._sock.makefile("rwb")
        self._fd = self._sock.fileno()

    async def open(self) -> None:
        await asyncio.get_running_loop().sock_connect(self._sock, self._endpoint)
        await self.connect()

    async def _auth_readline(self):
        # 0.2.x otherwise loops on EOF without yielding, defeating timeout
        # and signal handling when the bus closes during authentication.
        line = bytearray()
        while not line.endswith(b"\r\n"):
            chunk = await self._loop.sock_recv(self._sock, 2)
            if not chunk:
                raise ConnectionError("authentication_eof")
            line.extend(chunk)
        return bytes(line[:-2]).decode("utf-8")

    def release(self) -> None:
        # _finalize removes the library's reader/writer before fd reuse.
        self._user_disconnect = True
        try:
            self._finalize()
            # Retrieve a previous unexpected-disconnect exception so asyncio
            # does not print its potentially sensitive details at GC time.
            if self._disconnect_future.done() and not self._disconnect_future.cancelled():
                self._disconnect_future.exception()
        finally:
            try:
                self._stream.close()
            finally:
                self._sock.close()


class FreedesktopNotifier:
    """Reuse a healthy session connection; discard and reset on any failure."""

    def __init__(self) -> None:
        self._bus: _SessionBus | None = None

    async def _connect(self) -> None:
        address = os.environ.get("DBUS_SESSION_BUS_ADDRESS")
        if not address:
            raise ValueError("missing_session_bus_address")
        # Address alternatives belong to the same inherited session address;
        # do not discover another session or fall back to the system bus.
        for candidate in address.split(";"):
            try:
                self._bus = _SessionBus(bus_address=candidate, bus_type=BusType.SESSION)
                await self._bus.open()
                return
            except asyncio.CancelledError:
                self.close()
                raise
            except Exception:
                self.close()
        raise ConnectionError("session_bus_connection")

    async def notify(self, event: NotificationEvent) -> None:
        stage = "dbus_connect"
        try:
            if self._bus is None or not self._bus.connected:
                self.close()
                await asyncio.wait_for(self._connect(), DBUS_CONNECT_TIMEOUT_SECONDS)
            stage = "dbus_notify"
            assert self._bus is not None
            reply = await asyncio.wait_for(
                self._bus.call(create_notify_message(event)), DBUS_CALL_TIMEOUT_SECONDS
            )
            if (
                reply is None
                or reply.message_type != MessageType.METHOD_RETURN
                or reply.signature != "u"
                or len(reply.body) != 1
                or type(reply.body[0]) is not int
                or not 0 <= reply.body[0] <= 0xFFFFFFFF
            ):
                raise ValueError("notify_reply")
        except asyncio.CancelledError:
            self.close()
            raise
        except Exception as error:
            self.close()
            raise DeliveryError(stage) from error

    def close(self) -> None:
        bus, self._bus = self._bus, None
        if bus is not None:
            bus.release()
