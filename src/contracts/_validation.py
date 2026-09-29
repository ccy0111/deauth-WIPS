"""Validation helpers for public WIPS data contracts."""

from __future__ import annotations

from datetime import datetime
import math
from numbers import Real


def require_non_empty_string(name: str, value: object) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string")


def require_optional_string(name: str, value: object) -> None:
    if value is not None and not isinstance(value, str):
        raise TypeError(f"{name} must be a string or None")


def require_number(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a number")
    if not math.isfinite(float(value)):
        raise ValueError(f"{name} must be finite")


def require_integer(name: str, value: object, *, minimum: int = 0) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if value < minimum:
        raise ValueError(f"{name} must be greater than or equal to {minimum}")


def require_optional_integer(
    name: str,
    value: object,
    *,
    minimum: int = 0,
    maximum: int | None = None,
) -> None:
    if value is None:
        return
    require_integer(name, value, minimum=minimum)
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be less than or equal to {maximum}")


def require_optional_boolean(name: str, value: object) -> None:
    if value is not None and not isinstance(value, bool):
        raise TypeError(f"{name} must be a boolean or None")


def require_rfc3339_datetime(name: str, value: object) -> None:
    require_non_empty_string(name, value)
    assert isinstance(value, str)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{name} must be an RFC 3339 date-time") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name} must include a UTC offset")
