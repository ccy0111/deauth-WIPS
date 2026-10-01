"""Immutable JSON record writer for attacks and component failures."""

from __future__ import annotations

import os
import re
from pathlib import Path
from uuid import uuid4

from contracts import (
    ATTACK_RECORD_DIRECTORY,
    FAILURE_RECORD_DIRECTORY,
    AttackRecord,
    ComponentFailure,
    encode_attack_record,
    encode_component_failure,
)


class LogWriter:
    """Write each record as one immutable JSON file."""

    def __init__(
        self,
        *,
        attack_directory: str | Path = ATTACK_RECORD_DIRECTORY,
        failure_directory: str | Path = FAILURE_RECORD_DIRECTORY,
    ) -> None:
        self.attack_directory = Path(attack_directory)
        self.failure_directory = Path(failure_directory)

    def write_attack(self, record: AttackRecord) -> Path:
        """Persist one confirmed attack record."""

        if not isinstance(record, AttackRecord):
            raise TypeError("record must be an AttackRecord")

        payload = encode_attack_record(record)

        return self._write_immutable_record(
            directory=self.attack_directory,
            occurred_at=record.occurred_at,
            payload=payload,
        )

    def write_failure(self, failure: ComponentFailure) -> Path:
        """Persist one fatal component failure."""

        if not isinstance(failure, ComponentFailure):
            raise TypeError("failure must be a ComponentFailure")

        payload = encode_component_failure(failure)

        return self._write_immutable_record(
            directory=self.failure_directory,
            occurred_at=failure.occurred_at,
            payload=payload,
        )

    def _write_immutable_record(
        self,
        *,
        directory: Path,
        occurred_at: str,
        payload: str,
    ) -> Path:
        directory.mkdir(parents=True, exist_ok=True)

        safe_time = self._safe_filename_part(occurred_at)
        unique_part = uuid4().hex

        final_path = directory / (
            f"{safe_time}_{unique_part}.json"
        )
        temporary_path = directory / (
            f".{safe_time}_{unique_part}.tmp"
        )

        try:
            with temporary_path.open(
                "x",
                encoding="utf-8",
                newline="\n",
            ) as stream:
                stream.write(payload)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())

            # 임시 파일과 최종 파일이 같은 디렉터리에 있으므로
            # 소비자는 완성된 JSON 파일만 보게 된다.
            os.replace(temporary_path, final_path)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

        return final_path

    @staticmethod
    def _safe_filename_part(value: str) -> str:
        """Convert an RFC 3339 date-time into a safe filename part."""

        safe_value = re.sub(
            r"[^0-9A-Za-z._-]",
            "-",
            value,
        )

        if not safe_value:
            raise ValueError(
                "occurred_at cannot produce an empty filename"
            )

        return safe_value