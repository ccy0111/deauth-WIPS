"""Read immutable attack records for the Desktop App."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from contracts import ATTACK_RECORD_DIRECTORY, AttackRecord, decode_attack_record


@dataclass(frozen=True, slots=True)
class AttackRecordSnapshot:
    total_count: int
    recent_records: tuple[AttackRecord, ...]
    invalid_count: int


class AttackRecordStore:
    """Read records only from the shared attack-record directory."""

    def __init__(self, directory: Path = ATTACK_RECORD_DIRECTORY) -> None:
        self._directory = directory

    def read_snapshot(self, recent_limit: int = 20) -> AttackRecordSnapshot:
        if recent_limit < 0:
            raise ValueError("recent_limit must be non-negative")
        if not self._directory.exists():
            return AttackRecordSnapshot(0, (), 0)
        if not self._directory.is_dir():
            raise OSError("attack record path is not a directory")

        records: list[AttackRecord] = []
        invalid_count = 0
        for path in self._directory.glob("*.json"):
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


def _record_time(record: AttackRecord) -> datetime:
    value = record.occurred_at
    if value.endswith("Z"):
        value = f"{value[:-1]}+00:00"
    return datetime.fromisoformat(value).astimezone(timezone.utc)