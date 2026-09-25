"""Deterministic Parquet and metadata artifact writer."""

from __future__ import annotations

import hashlib
import json
from dataclasses import fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import AdapterOutput, GroundTruth, NormalizedEvent


def _canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class ArtifactWriter:
    """Write a complete immutable input-stage artifact directory."""

    def write(self, output: AdapterOutput, destination: Path, *, input_path: Path) -> None:
        destination = Path(destination)
        if destination.exists():
            raise FileExistsError(f"완료되었거나 기존인 산출물은 덮어쓸 수 없습니다: {destination}")
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError as error:
            raise RuntimeError("Parquet 산출물 생성에는 pyarrow가 필요합니다.") from error

        destination.mkdir(parents=True)
        events_path = destination / "normalized-events.parquet"
        truth_path = destination / "ground-truth.parquet"
        event_rows = [item.as_dict() for item in output.events]
        truth_rows = [item.as_dict() for item in output.ground_truth]
        pq.write_table(pa.Table.from_pylist(event_rows), events_path, compression="zstd")
        if truth_rows:
            pq.write_table(pa.Table.from_pylist(truth_rows), truth_path, compression="zstd")

        event_times = [item.event_time for item in output.events]
        manifest = {
            "source_id": output.quality.source_id,
            "input_sha256": _sha256(Path(input_path)),
            "input_row_count": output.quality.input_rows,
            "event_row_count": len(output.events),
            "ground_truth_row_count": len(output.ground_truth),
            "time_min": min(event_times) if event_times else None,
            "time_max": max(event_times) if event_times else None,
            "partitions": [events_path.name],
            "label_distribution": _label_distribution(output.ground_truth),
            "adapter_metadata": output.metadata,
        }
        schema = {
            "normalized_event_fields": [item.name for item in fields(NormalizedEvent)],
            "ground_truth_fields": [item.name for item in fields(GroundTruth)],
            "format": "parquet",
            "compression": "zstd",
            "sort_order": ["event_time", "source_record_id"],
        }
        self._write_json(destination / "manifest.json", manifest)
        self._write_json(destination / "schema.json", schema)
        self._write_json(destination / "quality.json", output.quality.as_dict())
        self._write_json(
            destination / "run.json",
            {
                "status": "completed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "manifest_sha256": hashlib.sha256(_canonical_json(manifest)).hexdigest(),
            },
        )

    @staticmethod
    def _write_json(path: Path, value: Any) -> None:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _label_distribution(records: list[GroundTruth]) -> dict[str, int]:
    result: dict[str, int] = {}
    for record in records:
        result[record.label] = result.get(record.label, 0) + 1
    return dict(sorted(result.items()))
