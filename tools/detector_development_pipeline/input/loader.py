"""Load an AWID3 split into the pipeline's public input models."""

from __future__ import annotations

import csv
import math
from pathlib import Path
import re
from typing import Any

from tools.detector_development_pipeline.models import (
    GroundTruth,
    GroundTruthLabel,
    NormalizedEvent,
)


_COLUMNS = (
    "source_row",
    "frame.time",
    "frame.time_epoch",
    "wlan.fc.type",
    "wlan.fc.subtype",
    "wlan.sa",
    "wlan.da",
    "wlan.bssid",
    "wlan.seq",
    "wlan.fc.retry",
    "Label",
)
_TIME_FRACTION = re.compile(r"\d{2}:\d{2}:\d{2}\.(\d+)")
_TRUE_VALUES = frozenset({"1", "true", "yes", "set"})
_FALSE_VALUES = frozenset({"0", "false", "no", "unset", "not set"})
_ROLES = frozenset({"development", "validation", "test"})


def load_dataset(
    dataset_root: Path,
    assignment_path: Path,
    dataset_role: str,
) -> tuple[list[NormalizedEvent], list[GroundTruth]]:
    """Load one AWID3 dataset role and return aligned events and labels.

    Both returned lists use the stable order ``source_id``, ``event_time``, and
    numeric ``source_row``. Invalid assignment rows, missing files, malformed
    required values, and unsupported labels fail loudly instead of being
    skipped.
    """

    if dataset_role not in _ROLES:
        expected = ", ".join(sorted(_ROLES))
        raise ValueError(f"dataset_role must be one of: {expected}")

    try:
        import pyarrow.parquet as parquet
    except ImportError as error:
        raise RuntimeError(
            "AWID3 Parquet loading requires pyarrow; install pyarrow before "
            "calling load_dataset()."
        ) from error

    dataset_root = Path(dataset_root)
    assignment_path = Path(assignment_path)
    assignments = _read_assignments(assignment_path, dataset_role)

    records: list[tuple[str, float, int, NormalizedEvent, GroundTruth]] = []
    for assignment in assignments:
        source_id = _required_text(assignment.get("source_id"), "source_id")
        relative_path = _required_text(
            assignment.get("parquet_file"), "parquet_file"
        )
        parquet_path = dataset_root / relative_path
        if not parquet_path.is_file():
            raise FileNotFoundError(f"assigned Parquet file not found: {parquet_path}")

        try:
            parquet_file = parquet.ParquetFile(parquet_path)
            batches = parquet_file.iter_batches(columns=list(_COLUMNS), batch_size=50_000)
            for batch in batches:
                for row in batch.to_pylist():
                    record = _convert_row(source_id, row)
                    records.append(record)
        except (FileNotFoundError, ValueError):
            raise
        except Exception as error:
            raise ValueError(f"failed to read {parquet_path}: {error}") from error

    records.sort(key=lambda item: (item[0], item[1], item[2]))
    return (
        [item[3] for item in records],
        [item[4] for item in records],
    )


def _read_assignments(path: Path, dataset_role: str) -> list[dict[str, str]]:
    if not path.is_file():
        raise FileNotFoundError(f"assignment file not found: {path}")
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"dataset_role", "source_id", "parquet_file"}
        missing = required.difference(reader.fieldnames or ())
        if missing:
            names = ", ".join(sorted(missing))
            raise ValueError(f"assignment file is missing columns: {names}")
        selected = [row for row in reader if row["dataset_role"].strip() == dataset_role]
    if not selected:
        raise ValueError(f"assignment file has no rows for dataset_role={dataset_role!r}")
    return selected


def _convert_row(
    source_id: str,
    row: dict[str, Any],
) -> tuple[str, float, int, NormalizedEvent, GroundTruth]:
    source_row = _required_int(row.get("source_row"), "source_row")
    source_record_id = str(source_row)
    location = f"source_id={source_id}, source_row={source_row}"
    try:
        event_time = _event_time(row)
        bssid = _nullable_text(row.get("wlan.bssid"), lower=True)
        label = _label(row.get("Label"))
        event = NormalizedEvent(
            source_id=source_id,
            source_record_id=source_record_id,
            event_time=event_time,
            frame_type=_nullable_int(row.get("wlan.fc.type"), "wlan.fc.type"),
            frame_subtype=_nullable_int(
                row.get("wlan.fc.subtype"), "wlan.fc.subtype"
            ),
            sa=_nullable_text(row.get("wlan.sa"), lower=True),
            da=_nullable_text(row.get("wlan.da"), lower=True),
            bssid=bssid,
            sequence_number=_nullable_int(row.get("wlan.seq"), "wlan.seq"),
            retry=_nullable_bool(row.get("wlan.fc.retry")),
        )
        truth = GroundTruth(
            source_id=source_id,
            source_record_id=source_record_id,
            event_time=event_time,
            group_key=bssid or "<missing>",
            label=label,
        )
    except (TypeError, ValueError) as error:
        raise ValueError(f"invalid AWID3 row ({location}): {error}") from error
    return source_id, event_time, source_row, event, truth


def _event_time(row: dict[str, Any]) -> float:
    value = row.get("frame.time_epoch")
    if _is_missing(value):
        raise ValueError("frame.time_epoch is required")
    try:
        epoch = float(str(value).strip())
    except (TypeError, ValueError) as error:
        raise ValueError("frame.time_epoch must be numeric") from error
    if not math.isfinite(epoch):
        raise ValueError("frame.time_epoch must be finite")

    match = _TIME_FRACTION.search(str(row.get("frame.time") or ""))
    if match:
        return float(math.trunc(epoch)) + float(f"0.{match.group(1)}")
    return epoch


def _label(value: Any) -> GroundTruthLabel:
    text = _required_text(value, "Label")
    try:
        return GroundTruthLabel(text)
    except ValueError as error:
        raise ValueError("Label must be exactly 'Normal' or 'Deauth'") from error


def _nullable_bool(value: Any) -> bool | None:
    if _is_missing(value):
        return None
    text = str(value).strip().lower()
    if text in _TRUE_VALUES:
        return True
    if text in _FALSE_VALUES:
        return False
    raise ValueError(f"wlan.fc.retry has unsupported boolean value: {value!r}")


def _nullable_int(value: Any, name: str) -> int | None:
    if _is_missing(value):
        return None
    return _integer(value, name)


def _required_int(value: Any, name: str) -> int:
    if _is_missing(value):
        raise ValueError(f"{name} is required")
    return _integer(value, name)


def _integer(value: Any, name: str) -> int:
    try:
        numeric = float(str(value).strip())
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be an integer") from error
    if not math.isfinite(numeric) or not numeric.is_integer():
        raise ValueError(f"{name} must be an integer")
    return int(numeric)


def _required_text(value: Any, name: str) -> str:
    text = _nullable_text(value)
    if text is None:
        raise ValueError(f"{name} is required")
    return text


def _nullable_text(value: Any, *, lower: bool = False) -> str | None:
    if _is_missing(value):
        return None
    text = str(value).strip()
    if not text:
        return None
    return text.lower() if lower else text


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and not value.strip()
