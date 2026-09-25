"""CSV and PCAP boundaries for producing the common event contract."""

from __future__ import annotations

import csv
import hashlib
import re
import subprocess
from pathlib import Path
from typing import Any

from .models import (
    AdapterOutput,
    EVENT_SCHEMA_VERSION,
    GROUND_TRUTH_SCHEMA_VERSION,
    GroundTruth,
    NormalizedEvent,
    QualityReport,
)


FIELD_MAP = {
    "frame_type": "wlan.fc.type",
    "frame_subtype": "wlan.fc.subtype",
    "sa": "wlan.sa",
    "da": "wlan.da",
    "bssid": "wlan.bssid",
    "ta": "wlan.ta",
    "ra": "wlan.ra",
    "sequence_number": "wlan.seq",
    "retry": "wlan.fc.retry",
    "protected": "wlan.fc.protected",
    "reason_code": "wlan.fixed.reason_code",
}

INTEGER_FIELDS = {"frame_type", "frame_subtype", "sequence_number", "reason_code"}
BOOLEAN_FIELDS = {"retry", "protected"}
TIME_FRACTION_PATTERN = re.compile(r"\d{2}:\d{2}:\d{2}\.(\d+)")


def source_identifier(path: Path) -> str:
    """Stable, non-semantic ID that does not leak an attack-bearing filename."""

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return f"sha256:{digest.hexdigest()}"


def _blank(value: Any) -> bool:
    return value is None or str(value).strip() == ""


def _number(value: Any, name: str, quality: QualityReport, *, integer: bool = False):
    if _blank(value):
        quality.missing(name)
        return None
    try:
        number = float(str(value).strip())
        return int(number) if integer else number
    except (TypeError, ValueError):
        quality.failed(name)
        return None


def _boolean(value: Any, name: str, quality: QualityReport) -> bool | None:
    if _blank(value):
        quality.missing(name)
        return None
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "set"}:
        return True
    if normalized in {"0", "false", "no", "not set"}:
        return False
    quality.failed(name)
    return None


def _text(value: Any, name: str, quality: QualityReport) -> str | None:
    if _blank(value):
        quality.missing(name)
        return None
    return str(value).strip().lower()


def _choose_number(
    row: dict[str, Any], candidates: tuple[str, ...], output_name: str, quality: QualityReport
) -> float | None:
    for candidate in candidates:
        if not _blank(row.get(candidate)):
            return _number(row[candidate], output_name, quality)
    quality.missing(output_name)
    return None


def parse_event_time(
    row: dict[str, Any], quality: QualityReport
) -> float | None:
    """Restore sub-second precision omitted from AWID3 frame.time_epoch."""

    epoch = _number(row.get("frame.time_epoch"), "event_time", quality)
    if epoch is None:
        return None
    raw_time = row.get("frame.time")
    if raw_time:
        match = TIME_FRACTION_PATTERN.search(str(raw_time))
        if match:
            fraction = float(f"0.{match.group(1)}")
            return float(int(epoch)) + fraction
    return epoch


def normalize_row(
    row: dict[str, Any], *, source_id: str, row_index: int, quality: QualityReport
) -> tuple[NormalizedEvent | None, GroundTruth | None]:
    """Normalize one flat Wireshark/AWID3 row without interpreting attack rules."""

    quality.input_rows += 1
    event_time = parse_event_time(row, quality)
    if event_time is None:
        quality.skipped_rows += 1
        return None, None

    raw_record_id = row.get("frame.number")
    record_suffix = str(raw_record_id).strip() if not _blank(raw_record_id) else str(row_index)
    source_record_id = f"{source_id}#{record_suffix}"
    values: dict[str, Any] = {}
    for output_name, input_name in FIELD_MAP.items():
        if output_name in INTEGER_FIELDS:
            values[output_name] = _number(row.get(input_name), output_name, quality, integer=True)
        elif output_name in BOOLEAN_FIELDS:
            values[output_name] = _boolean(row.get(input_name), output_name, quality)
        else:
            values[output_name] = _text(row.get(input_name), output_name, quality)

    event = NormalizedEvent(
        schema_version=EVENT_SCHEMA_VERSION,
        source_id=source_id,
        source_record_id=source_record_id,
        event_time=event_time,
        signal_dbm=_choose_number(
            row, ("wlan_radio.signal_dbm", "radiotap.dbm_antsignal"), "signal_dbm", quality
        ),
        channel=_choose_number(
            row, ("wlan_radio.channel",), "channel", quality
        ),
        frequency=_choose_number(
            row, ("wlan_radio.frequency", "radiotap.channel.freq"), "frequency", quality
        ),
        **values,
    )
    quality.emitted_events += 1

    label = row.get("Label")
    truth = None
    if not _blank(label):
        truth = GroundTruth(
            schema_version=GROUND_TRUTH_SCHEMA_VERSION,
            source_id=source_id,
            event_id=f"{source_record_id}:label",
            start_time=event_time,
            end_time=event_time,
            label=str(label).strip(),
            label_source="csv:Label",
            source_record_id=source_record_id,
        )
        quality.emitted_ground_truth += 1
    return event, truth


class Awid3CsvAdapter:
    """Stream an AWID3-style CSV into label-free events and separate truth."""

    def read(self, path: Path) -> AdapterOutput:
        path = Path(path)
        source_id = source_identifier(path)
        quality = QualityReport(source_id=source_id)
        events: list[NormalizedEvent] = []
        truths: list[GroundTruth] = []
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            columns = list(reader.fieldnames or [])
            for row_index, row in enumerate(reader, start=1):
                event, truth = normalize_row(
                    row, source_id=source_id, row_index=row_index, quality=quality
                )
                if event is not None:
                    events.append(event)
                if truth is not None:
                    truths.append(truth)
        events.sort(key=lambda item: (item.event_time, item.source_record_id))
        return AdapterOutput(
            events=events,
            ground_truth=truths,
            quality=quality,
            metadata={"adapter": "awid3-csv-v1", "input_columns": columns},
        )


class PcapTsharkAdapter:
    """Read PCAP through tshark; ground truth must be supplied separately."""

    TSHARK_FIELDS = (
        "frame.number", "frame.time_epoch", "wlan.fc.type", "wlan.fc.subtype",
        "wlan.sa", "wlan.da", "wlan.bssid", "wlan.ta", "wlan.ra", "wlan.seq",
        "wlan.fc.retry", "wlan.fc.protected", "wlan.fixed.reason_code",
        "wlan_radio.signal_dbm", "radiotap.dbm_antsignal", "wlan_radio.channel",
        "wlan_radio.frequency", "radiotap.channel.freq",
    )

    def command(self, path: Path) -> list[str]:
        command = ["tshark", "-r", str(path), "-T", "fields", "-E", "separator=\t", "-E", "header=y"]
        for field_name in self.TSHARK_FIELDS:
            command.extend(("-e", field_name))
        return command

    def read(self, path: Path) -> AdapterOutput:
        path = Path(path)
        source_id = source_identifier(path)
        quality = QualityReport(source_id=source_id)
        try:
            process = subprocess.Popen(
                self.command(path), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8",
            )
        except FileNotFoundError as error:
            raise RuntimeError("PCAP 변환에는 tshark 실행 파일이 필요합니다.") from error
        assert process.stdout is not None
        reader = csv.DictReader(process.stdout, delimiter="\t")
        events: list[NormalizedEvent] = []
        for row_index, row in enumerate(reader, start=1):
            event, _ = normalize_row(
                row, source_id=source_id, row_index=row_index, quality=quality
            )
            if event is not None:
                events.append(event)
        stderr = process.stderr.read() if process.stderr else ""
        return_code = process.wait()
        if return_code:
            raise RuntimeError(f"tshark failed with status {return_code}: {stderr.strip()}")
        events.sort(key=lambda item: (item.event_time, item.source_record_id))
        return AdapterOutput(
            events=events,
            ground_truth=[],
            quality=quality,
            metadata={
                "adapter": "pcap-tshark-v1",
                "ground_truth_available": False,
                "annotation_requirement": "external annotation is required for evaluation",
            },
        )
