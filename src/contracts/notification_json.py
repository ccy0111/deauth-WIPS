"""JSON codec for NotificationEvent values crossing the process boundary."""

from __future__ import annotations

import json

from .notification_event import NotificationEvent


def encode_notification_event(event: NotificationEvent) -> str:
    """Encode one NotificationEvent as compact UTF-8-compatible JSON text."""

    if not isinstance(event, NotificationEvent):
        raise TypeError("event must be a NotificationEvent")
    return json.dumps(
        {
            "title": event.title,
            "body": event.body,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def decode_notification_event(payload: str) -> NotificationEvent:
    """Decode and validate one NotificationEvent JSON object."""

    if not isinstance(payload, str):
        raise TypeError("payload must be a string")
    try:
        values = json.loads(payload)
    except json.JSONDecodeError as error:
        raise ValueError("payload must be valid JSON") from error
    if not isinstance(values, dict):
        raise ValueError("payload must contain a JSON object")
    if set(values) != {"title", "body"}:
        raise ValueError(
            "payload fields do not match the notification contract"
        )
    return NotificationEvent(
        title=values["title"],
        body=values["body"],
    )
