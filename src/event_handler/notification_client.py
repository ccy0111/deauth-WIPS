"""Client for delivering events to the Notification Bridge."""

from __future__ import annotations

import json
import socket

from contracts import (
    NotificationEvent,
    notification_socket_path,
)


UNIX_SOCKET_FAMILY = getattr(socket, "AF_UNIX", 1)


class NotificationDeliveryError(RuntimeError):
    """Raised when a notification cannot be delivered."""


class NotificationClient:
    """Send NotificationEvent objects through a Unix socket."""

    def __init__(
        self,
        user_id: int,
        *,
        timeout: float = 1.0,
        maximum_message_size: int = 65536,
    ) -> None:
        if (
            isinstance(user_id, bool)
            or not isinstance(user_id, int)
        ):
            raise TypeError("user_id must be an integer")

        if user_id < 0:
            raise ValueError(
                "user_id must be greater than or equal to zero"
            )

        if timeout <= 0:
            raise ValueError(
                "timeout must be greater than zero"
            )

        if maximum_message_size < 1:
            raise ValueError(
                "maximum_message_size must be greater than zero"
            )

        self.socket_path = notification_socket_path(user_id)
        self.timeout = float(timeout)
        self.maximum_message_size = maximum_message_size

    def send(
        self,
        event: NotificationEvent,
    ) -> None:
        """Send one UTF-8 JSON-line notification."""

        if not isinstance(event, NotificationEvent):
            raise TypeError(
                "event must be a NotificationEvent"
            )

        payload = json.dumps(
            {
                "title": event.title,
                "body": event.body,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )

        encoded_payload = (payload + "\n").encode("utf-8")

        if len(encoded_payload) > self.maximum_message_size:
            raise ValueError(
                "notification payload is too large"
            )

        try:
            with socket.socket(
                UNIX_SOCKET_FAMILY,
                socket.SOCK_STREAM,
            ) as client:
                client.settimeout(self.timeout)
                client.connect(str(self.socket_path))
                client.sendall(encoded_payload)
        except OSError as error:
            raise NotificationDeliveryError(
                "notification delivery failed"
            ) from error