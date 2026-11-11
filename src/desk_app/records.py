"""Read immutable attack records for the Desktop App."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from bootstrap.settings import SettingsError, load_settings
from contracts import ATTACK_RECORD_DIRECTORY, AttackRecord, decode_attack_record
from contracts.record_paths import LOCAL_ATTACK_RECORD_DIRECTORY


@dataclass(frozen=True, slots=True)
class AttackRecordSnapshot:
    total_count: int
    recent_records: tuple[AttackRecord, ...]
    invalid_count: int


class AttackRecordStore:
    """Read records from the selected attack-record directory."""

    def __init__(self, directory: Path | Callable[[], Path] = ATTACK_RECORD_DIRECTORY) -> None:
        self._directory = directory

    def read_snapshot(self, recent_limit: int = 20) -> AttackRecordSnapshot:
        if recent_limit < 0:
            raise ValueError("recent_limit must be non-negative")
        directory = self._directory() if callable(self._directory) else self._directory
        if not directory.exists():
            return AttackRecordSnapshot(0, (), 0)
        if not directory.is_dir():
            raise OSError("attack record path is not a directory")

        records: list[AttackRecord] = []
        invalid_count = 0
        for path in directory.glob("*.json"):
            if path.is_symlink() or not path.is_file():
                invalid_count += 1
                continue
            try:
                payload = path.read_text(encoding="utf-8")
                records.append(decode_attack_record(payload))
            except (OSError, UnicodeError, TypeError, ValueError):
                invalid_count += 1

        records.sort(key=_record_time, reverse=True)
        return AttackRecordSnapshot(
            total_count=len(records),
            recent_records=tuple(records[:recent_limit]),
            invalid_count=invalid_count,
        )


def configured_attack_record_directory() -> Path:
    try:
        settings = load_settings()
    except SettingsError:
        return ATTACK_RECORD_DIRECTORY
    return LOCAL_ATTACK_RECORD_DIRECTORY if settings.source == "local" else ATTACK_RECORD_DIRECTORY


def _record_time(record: AttackRecord) -> datetime:
    value = record.occurred_at
    if value.endswith("Z"):
        value = f"{value[:-1]}+00:00"
    return datetime.fromisoformat(value).astimezone(timezone.utc)
