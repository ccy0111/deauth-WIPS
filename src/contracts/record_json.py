"""JSON codecs for immutable records shared across process boundaries."""

from __future__ import annotations

import json
from typing import Any

from .attack_record import AttackRecord
from .component_failure import ComponentFailure, FailureSource


def encode_attack_record(record: AttackRecord) -> str:
    """Encode an AttackRecord as compact UTF-8-compatible JSON text."""

    if not isinstance(record, AttackRecord):
        raise TypeError("record must be an AttackRecord")
    return _encode(
        {
            "occurred_at": record.occurred_at,
            "source_id": record.source_id,
            "group_key": record.group_key,
        }
    )


def decode_attack_record(payload: str) -> AttackRecord:
    """Decode and validate one AttackRecord JSON document."""

    values = _decode_object(
        payload,
        expected_keys={"occurred_at", "source_id", "group_key"},
    )
    return AttackRecord(
        occurred_at=values["occurred_at"],
        source_id=values["source_id"],
        group_key=values["group_key"],
    )


def encode_component_failure(record: ComponentFailure) -> str:
    """Encode a ComponentFailure as compact UTF-8-compatible JSON text."""

    if not isinstance(record, ComponentFailure):
        raise TypeError("record must be a ComponentFailure")
    return _encode(
        {
            "source": record.source.value,
            "occurred_at": record.occurred_at,
            "diagnostic_message": record.diagnostic_message,
        }
    )


def decode_component_failure(payload: str) -> ComponentFailure:
    """Decode and validate one persisted ComponentFailure JSON document."""

    values = _decode_object(
        payload,
        expected_keys={"source", "occurred_at", "diagnostic_message"},
    )
    try:
        source = FailureSource(values["source"])
    except (TypeError, ValueError) as error:
        raise ValueError("source must identify a supported failure source") from error
    return ComponentFailure(
        source=source,
        occurred_at=values["occurred_at"],
        diagnostic_message=values["diagnostic_message"],
    )


def _encode(values: dict[str, Any]) -> str:
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


def _decode_object(payload: str, *, expected_keys: set[str]) -> dict[str, Any]:
    if not isinstance(payload, str):
        raise TypeError("payload must be a string")
    try:
        values = json.loads(payload)
    except json.JSONDecodeError as error:
        raise ValueError("payload must be valid JSON") from error
    if not isinstance(values, dict):
        raise ValueError("payload must contain a JSON object")
    if set(values) != expected_keys:
        raise ValueError("payload fields do not match the record contract")
    return values
