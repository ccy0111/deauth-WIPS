"""Controllable org.freedesktop.Notifications service for a private bus."""

import argparse
import asyncio
from dataclasses import dataclass
import json
from pathlib import Path
import signal
import sys
from typing import Any, Callable, TextIO

from dbus_next.aio import MessageBus
from dbus_next.constants import BusType, RequestNameReply
from dbus_next.errors import DBusError
from dbus_next.service import ServiceInterface, method
from dbus_next.signature import Variant


SERVICE_NAME = "org.freedesktop.Notifications"
OBJECT_PATH = "/org/freedesktop/Notifications"
INTERFACE_NAME = "org.freedesktop.Notifications"
ERROR_NAME = "org.freedesktop.Notifications.Error.Failed"


@dataclass(frozen=True, slots=True)
class Behavior:
    mode: str = "success"
    delay_seconds: float = 3.0
    first_notification_id: int = 1

    def __post_init__(self) -> None:
        if self.mode not in {"success", "delay", "error", "disconnect"}:
            raise ValueError("mode")
        if self.delay_seconds < 0:
            raise ValueError("delay_seconds")
        if not 1 <= self.first_notification_id <= 0xFFFFFFFF:
            raise ValueError("first_notification_id")


def _json_value(value: Any) -> Any:
    if isinstance(value, Variant):
        return {
            "signature": value.signature,
            "value": _json_value(value.value),
        }
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, bytes):
        return list(value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return {"type": type(value).__name__}


class EventWriter:
    """Write one compact JSON object per line and flush immediately."""

    def __init__(self, stream: TextIO, *, owns_stream: bool = False) -> None:
        self._stream = stream
        self._owns_stream = owns_stream

    @classmethod
    def open(cls, path: Path | None) -> "EventWriter":
        if path is None:
            return cls(sys.stdout)
        stream = path.open("a", encoding="utf-8", buffering=1)
        return cls(stream, owns_stream=True)

    def write(self, event: str, **values: Any) -> None:
        record = {"event": event, **values}
        self._stream.write(
            json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        )
        self._stream.flush()

    def close(self) -> None:
        if self._owns_stream:
            self._stream.close()


class FakeNotifications(ServiceInterface):
    def __init__(
        self,
        bus: MessageBus,
        behavior: Behavior,
        writer: EventWriter,
        request_stop: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(INTERFACE_NAME)
        self._bus = bus
        self._behavior = behavior
        self._writer = writer
        self._request_stop = request_stop or (lambda: None)
        self._next_notification_id = behavior.first_notification_id

    @method()
    def GetCapabilities(self) -> "as":
        return ["body"]

    @method()
    def CloseNotification(self, notification_id: "u"):
        del notification_id

    @method()
    def GetServerInformation(self) -> "ssss":
        return ["Deauth WIPS Fake Notifications", "deauth-wips", "1", "1.2"]

    @method()
    async def Notify(
        self,
        app_name: "s",
        replaces_id: "u",
        app_icon: "s",
        summary: "s",
        body: "s",
        actions: "as",
        hints: "a{sv}",
        expire_timeout: "i",
    ) -> "u":
        mode = self._behavior.mode
        self._writer.write(
            "notify",
            mode=mode,
            call={
                "app_name": app_name,
                "replaces_id": replaces_id,
                "app_icon": app_icon,
                "summary": summary,
                "body": body,
                "actions": _json_value(actions),
                "hints": _json_value(hints),
                "expire_timeout": expire_timeout,
            },
        )
        if mode == "delay":
            await asyncio.sleep(self._behavior.delay_seconds)
        elif mode == "error":
            raise DBusError(ERROR_NAME, "synthetic notification failure")
        elif mode == "disconnect":
            self._bus.disconnect()
            self._request_stop()
            await asyncio.sleep(0)
            raise DBusError(ERROR_NAME, "synthetic notification disconnect")

        notification_id = self._next_notification_id
        self._next_notification_id = (
            1 if notification_id == 0xFFFFFFFF else notification_id + 1
        )
        return notification_id


async def run(behavior: Behavior, writer: EventWriter) -> int:
    """Own the fake service name on the inherited private session bus."""
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    handlers = []
    bus = None

    def request_stop() -> None:
        stop.set()

    try:
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(signum, request_stop)
            handlers.append(signum)
        bus = await MessageBus(bus_type=BusType.SESSION).connect()
        interface = FakeNotifications(bus, behavior, writer, request_stop)
        bus.export(OBJECT_PATH, interface)
        result = await bus.request_name(SERVICE_NAME)
        if result not in (
            RequestNameReply.PRIMARY_OWNER,
            RequestNameReply.ALREADY_OWNER,
        ):
            raise RuntimeError("service_name_unavailable")
        writer.write(
            "ready",
            service=SERVICE_NAME,
            object_path=OBJECT_PATH,
            interface=INTERFACE_NAME,
            mode=behavior.mode,
        )
        await stop.wait()
        return 0
    except Exception as error:
        print(
            f"fake_dbus_notification_service: runtime: {type(error).__name__}",
            file=sys.stderr,
        )
        return 1
    finally:
        for signum in handlers:
            loop.remove_signal_handler(signum)
        if bus is not None:
            bus.disconnect()
            try:
                await asyncio.wait_for(bus.wait_for_disconnect(), 1.0)
            except Exception:
                pass


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run a fake Freedesktop notification service"
    )
    parser.add_argument(
        "--mode",
        choices=("success", "delay", "error", "disconnect"),
        default="success",
    )
    parser.add_argument("--delay-seconds", type=float, default=3.0)
    parser.add_argument("--first-notification-id", type=int, default=1)
    parser.add_argument("--events-file", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        behavior = Behavior(
            mode=arguments.mode,
            delay_seconds=arguments.delay_seconds,
            first_notification_id=arguments.first_notification_id,
        )
    except ValueError as error:
        _parser().error(str(error))
    writer = EventWriter.open(arguments.events_file)
    try:
        return asyncio.run(run(behavior, writer))
    finally:
        writer.close()


if __name__ == "__main__":
    raise SystemExit(main())
