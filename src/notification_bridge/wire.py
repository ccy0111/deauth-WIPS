"""Validate a complete, EOF-delimited notification without performing I/O."""

from contracts import (
    NOTIFICATION_MAX_MESSAGE_SIZE_BYTES,
    NotificationEvent,
    decode_notification_event,
)


class InvalidMessage(ValueError):
    """The complete input does not satisfy the notification wire contract."""


def decode_message(message: bytes) -> NotificationEvent:
    """Decode JSON + one LF after the transport has observed EOF."""
    if not isinstance(message, bytes):
        raise TypeError("message must be bytes")
    if len(message) > NOTIFICATION_MAX_MESSAGE_SIZE_BYTES:
        raise InvalidMessage("message_size")
    if not message.endswith(b"\n") or message.count(b"\n") != 1:
        raise InvalidMessage("message_framing")
    try:
        return decode_notification_event(message[:-1].decode("utf-8"))
    except (ValueError, TypeError, RecursionError) as error:
        raise InvalidMessage("message_schema") from error
