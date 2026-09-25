"""Aggregate Deauthentication burst-size distributions without exposing identifiers."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
from math import ceil, floor
from pathlib import Path
import re
from statistics import mean, median
from typing import Any


DEFAULT_GAPS = (0.1, 0.25, 0.5, 1.0, 2.0)
DEFAULT_THRESHOLDS = (3, 5, 8, 10, 15, 20)
TIME_FRACTION_PATTERN = re.compile(r"\d{2}:\d{2}:\d{2}\.(\d+)")


def _event_time(row: dict[str, Any]) -> float:
    epoch = float(row["frame.time_epoch"])
    match = TIME_FRACTION_PATTERN.search(str(row.get("frame.time", "")))
    if match:
        return float(int(epoch)) + float(f"0.{match.group(1)}")
    return epoch


def _percentile(values: list[int], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower, upper = floor(position), ceil(position)
    if lower == upper:
        return float(ordered[lower])
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def _summary(values: list[int]) -> dict[str, Any]:
    return {
        "burst_count": len(values),
        "mean": mean(values) if values else None,
        "median": median(values) if values else None,
        "p90": _percentile(values, 0.90),
        "p95": _percentile(values, 0.95),
        "p99": _percentile(values, 0.99),
        "maximum": max(values) if values else None,
        "threshold_exceedance": {
            str(threshold): (
                sum(value >= threshold for value in values) / len(values)
                if values else None
            )
            for threshold in DEFAULT_THRESHOLDS
        },
    }


def analyze(
    dataset_root: Path,
    assignment_path: Path,
    dataset_role: str = "development",
) -> dict[str, Any]:
    try:
        import pyarrow.parquet as pq
    except ImportError as error:
        raise RuntimeError("burst 통계 분석에는 pyarrow가 필요합니다.") from error

    with assignment_path.open(encoding="utf-8", newline="") as stream:
        assignments = [
            row for row in csv.DictReader(stream)
            if row["dataset_role"] == dataset_role
        ]
    columns = [
        "frame.time", "frame.time_epoch", "wlan.fc.type", "wlan.fc.subtype",
        "wlan.bssid", "wlan.sa", "wlan.da", "wlan.seq", "wlan.fc.retry", "Label",
    ]
    burst_sizes: dict[float, dict[str, list[int]]] = {
        gap: {"Normal": [], "Deauth": []} for gap in DEFAULT_GAPS
    }
    raw_counts = defaultdict(int)
    deduplicated_counts = defaultdict(int)

    for assignment in assignments:
        states: dict[tuple[str, float], tuple[float, str, int]] = {}
        seen_signatures: set[tuple[str, str, str, str]] = set()
        path = dataset_root / assignment["parquet_file"]
        parquet = pq.ParquetFile(path)
        for batch in parquet.iter_batches(columns=columns, batch_size=50_000):
            for row in batch.to_pylist():
                if str(row.get("wlan.fc.type", "")).strip() != "0":
                    continue
                if str(row.get("wlan.fc.subtype", "")).strip() != "12":
                    continue
                label = "Deauth" if str(row.get("Label", "")).strip() == "Deauth" else "Normal"
                raw_counts[label] += 1
                signature = (
                    str(row.get("wlan.sa", "")), str(row.get("wlan.da", "")),
                    str(row.get("wlan.bssid", "")), str(row.get("wlan.seq", "")),
                )
                retry = str(row.get("wlan.fc.retry", "")).strip().lower() in {
                    "1", "true", "yes", "set"
                }
                if retry and signature in seen_signatures:
                    continue
                seen_signatures.add(signature)
                deduplicated_counts[label] += 1
                timestamp = _event_time(row)
                bssid = str(row.get("wlan.bssid", "")).strip().lower() or "<missing>"
                for gap in DEFAULT_GAPS:
                    key = (bssid, gap)
                    prior = states.get(key)
                    if prior is None:
                        states[key] = (timestamp, label, 1)
                        continue
                    last_time, prior_label, count = prior
                    if label == prior_label and timestamp - last_time <= gap:
                        states[key] = (timestamp, label, count + 1)
                    else:
                        burst_sizes[gap][prior_label].append(count)
                        states[key] = (timestamp, label, 1)
        for (_, gap), (_, label, count) in states.items():
            burst_sizes[gap][label].append(count)

    return {
        "schema_version": "1.0",
        "dataset_split_version": "split-v1",
        "dataset_role": dataset_role,
        "source_count": len(assignments),
        "frame_filter": {"frame_type": 0, "frame_subtype": 12},
        "deduplication": "retry frame with repeated sa/da/bssid/sequence signature",
        "raw_deauth_frame_counts": dict(raw_counts),
        "deduplicated_deauth_frame_counts": dict(deduplicated_counts),
        "by_burst_gap_seconds": {
            str(gap): {
                label: _summary(values)
                for label, values in labels.items()
            }
            for gap, labels in burst_sizes.items()
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_root", type=Path)
    parser.add_argument("assignment", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dataset-role", default="development")
    args = parser.parse_args()
    result = analyze(args.dataset_root, args.assignment, args.dataset_role)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite: {args.output}")
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
