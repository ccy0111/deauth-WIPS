"""Evaluate DetectionResult rows against interval-based GroundTruth.

The calculation core deliberately has no dependency on the detector or tuning
controller.  File-format handling lives at the edge of this module.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import ceil, floor
from statistics import median
from typing import Any, Iterable, Mapping, Sequence


STATES = {"NORMAL", "WARNING", "ATTACK"}


@dataclass(frozen=True)
class EvaluationPolicy:
    """Versioned choices that affect alignment and event construction."""

    policy_version: str = "evaluation-v1"
    positive_labels: tuple[str, ...] = ("Deauth", "ATTACK")
    representative_view: str = "warning_as_normal"
    prediction_event_gap_seconds: float = 0.0
    ground_truth_event_gap_seconds: float = 1.0
    minimum_truth_overlap_ratio: float = 0.0

    def __post_init__(self) -> None:
        if self.representative_view not in {
            "decided_only", "warning_as_normal", "warning_as_attack"
        }:
            raise ValueError("unsupported representative_view")
        if self.prediction_event_gap_seconds < 0:
            raise ValueError("prediction_event_gap_seconds must be non-negative")
        if self.ground_truth_event_gap_seconds < 0:
            raise ValueError("ground_truth_event_gap_seconds must be non-negative")
        if not 0 <= self.minimum_truth_overlap_ratio <= 1:
            raise ValueError("minimum_truth_overlap_ratio must be in [0, 1]")


def _ratio(numerator: int | float, denominator: int | float) -> float | None:
    return None if denominator == 0 else numerator / denominator


def _f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None or precision + recall == 0:
        return None
    return 2 * precision * recall / (precision + recall)


def _percentile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower, upper = floor(position), ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def _overlap(start_a: float, end_a: float, start_b: float, end_b: float) -> float:
    return max(0.0, min(end_a, end_b) - max(start_a, start_b))


def _is_positive_truth(row: Mapping[str, Any], policy: EvaluationPolicy) -> bool:
    return str(row["label"]) in policy.positive_labels


def _truth_for_window(
    window: Mapping[str, Any],
    truth: Sequence[Mapping[str, Any]],
    policy: EvaluationPolicy,
) -> bool:
    start, end = float(window["window_start"]), float(window["window_end"])
    duration = end - start
    if duration <= 0:
        raise ValueError("window_end must be greater than window_start")
    for item in truth:
        if item["source_id"] != window["source_id"] or not _is_positive_truth(item, policy):
            continue
        truth_start = float(item["start_time"])
        truth_end = float(item["end_time"])
        if truth_start == truth_end:
            if start <= truth_start < end:
                return True
            continue
        overlap = _overlap(start, end, truth_start, truth_end)
        if overlap > 0 and overlap / duration >= policy.minimum_truth_overlap_ratio:
            return True
    return False


def _confusion(pairs: Iterable[tuple[bool, bool]]) -> dict[str, int]:
    result = {"true_positive": 0, "false_positive": 0, "true_negative": 0, "false_negative": 0}
    for actual, predicted in pairs:
        key = (
            "true_positive" if actual and predicted else
            "false_negative" if actual else
            "false_positive" if predicted else
            "true_negative"
        )
        result[key] += 1
    return result


def _metrics(confusion: Mapping[str, int]) -> dict[str, float | int | None]:
    tp, fp = confusion["true_positive"], confusion["false_positive"]
    fn = confusion["false_negative"]
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    return {
        **confusion,
        "precision": precision,
        "recall": recall,
        "f1": _f1(precision, recall),
        "undefined_reasons": {
            "precision": "no positive predictions" if tp + fp == 0 else None,
            "recall": "no positive ground-truth windows" if tp + fn == 0 else None,
            "f1": "precision or recall is undefined, or both are zero"
            if _f1(precision, recall) is None else None,
        },
    }


def _merge_prediction_events(
    predictions: Sequence[Mapping[str, Any]], gap: float
) -> list[dict[str, Any]]:
    attacks = sorted(
        (row for row in predictions if row["state"] == "ATTACK"),
        key=lambda row: (str(row["source_id"]), float(row["window_start"])),
    )
    merged: list[dict[str, Any]] = []
    for row in attacks:
        start, end = float(row["window_start"]), float(row["window_end"])
        if merged and merged[-1]["source_id"] == row["source_id"] and start <= merged[-1]["end_time"] + gap:
            merged[-1]["end_time"] = max(merged[-1]["end_time"], end)
            merged[-1]["prediction_rows"].append(dict(row))
        else:
            merged.append({
                "source_id": row["source_id"], "start_time": start, "end_time": end,
                "prediction_rows": [dict(row)],
            })
    return merged


def _merge_truth_events(
    truth: Sequence[Mapping[str, Any]], policy: EvaluationPolicy
) -> list[dict[str, Any]]:
    positives = sorted(
        (row for row in truth if _is_positive_truth(row, policy)),
        key=lambda row: (str(row["source_id"]), float(row["start_time"])),
    )
    merged: list[dict[str, Any]] = []
    for row in positives:
        start, end = float(row["start_time"]), float(row["end_time"])
        if end < start:
            raise ValueError("ground-truth end_time must not precede start_time")
        if (
            merged
            and merged[-1]["source_id"] == row["source_id"]
            and start <= merged[-1]["end_time"] + policy.ground_truth_event_gap_seconds
        ):
            merged[-1]["end_time"] = max(merged[-1]["end_time"], end)
            merged[-1]["truth_rows"].append(dict(row))
        else:
            merged.append({
                "source_id": row["source_id"],
                "start_time": start,
                "end_time": end,
                "truth_rows": [dict(row)],
            })
    return merged


def _events_match(predicted: Mapping[str, Any], truth: Mapping[str, Any]) -> bool:
    predicted_start = float(predicted["start_time"])
    predicted_end = float(predicted["end_time"])
    truth_start = float(truth["start_time"])
    truth_end = float(truth["end_time"])
    if truth_start == truth_end:
        return predicted_start <= truth_start < predicted_end
    return _overlap(predicted_start, predicted_end, truth_start, truth_end) > 0


def _union_duration(intervals: Sequence[tuple[float, float]]) -> float:
    merged: list[list[float]] = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return sum(end - start for start, end in merged)


def evaluate(
    predictions: Sequence[Mapping[str, Any]],
    ground_truth: Sequence[Mapping[str, Any]],
    policy: EvaluationPolicy | None = None,
) -> dict[str, Any]:
    """Return metrics, confusion matrices and traceable error rows."""

    policy = policy or EvaluationPolicy()
    for row in predictions:
        if row.get("state") not in STATES:
            raise ValueError(f"invalid detector state: {row.get('state')!r}")

    labeled = [(row, _truth_for_window(row, ground_truth, policy)) for row in predictions]
    total = len(labeled)
    warning_count = sum(row["state"] == "WARNING" for row, _ in labeled)

    views: dict[str, Any] = {}
    for name in ("decided_only", "warning_as_normal", "warning_as_attack"):
        selected = labeled if name != "decided_only" else [item for item in labeled if item[0]["state"] != "WARNING"]
        pairs = []
        for row, actual in selected:
            predicted = row["state"] == "ATTACK" or (name == "warning_as_attack" and row["state"] == "WARNING")
            pairs.append((actual, predicted))
        views[name] = _metrics(_confusion(pairs))
        views[name]["evaluated_windows"] = len(selected)

    truth_events = _merge_truth_events(ground_truth, policy)
    predicted_events = _merge_prediction_events(predictions, policy.prediction_event_gap_seconds)
    truth_hits: list[bool] = []
    delays: list[float] = []
    matched_prediction_indexes: set[int] = set()
    for truth in truth_events:
        matches = [(index, event) for index, event in enumerate(predicted_events)
                   if index not in matched_prediction_indexes
                   and event["source_id"] == truth["source_id"]
                   and _events_match(event, truth)]
        truth_hits.append(bool(matches))
        if matches:
            index, matched = min(matches, key=lambda item: float(item[1]["start_time"]))
            matched_prediction_indexes.add(index)
            first = float(matched["start_time"])
            delays.append(max(0.0, first - float(truth["start_time"])))

    event_confusion = {
        "true_positive": len(matched_prediction_indexes),
        "false_positive": len(predicted_events) - len(matched_prediction_indexes),
        "false_negative": len(truth_hits) - sum(truth_hits),
    }
    event_precision = _ratio(event_confusion["true_positive"], len(predicted_events))
    event_recall = _ratio(sum(truth_hits), len(truth_hits))

    observation_by_source: dict[str, tuple[float, float]] = {}
    for row in predictions:
        source = str(row["source_id"])
        start, end = float(row["window_start"]), float(row["window_end"])
        prior = observation_by_source.get(source)
        observation_by_source[source] = (start, end) if prior is None else (min(prior[0], start), max(prior[1], end))
    observed = sum(end - start for start, end in observation_by_source.values())
    positive_duration = 0.0
    for source, (observation_start, observation_end) in observation_by_source.items():
        clipped = [
            (max(observation_start, float(row["start_time"])), min(observation_end, float(row["end_time"])))
            for row in truth_events if str(row["source_id"]) == source
        ]
        positive_duration += _union_duration(clipped)
    normal_hours = max(0.0, observed - positive_duration) / 3600

    representative = views[policy.representative_view]
    false_positives = [dict(row) for row, actual in labeled if not actual and (
        row["state"] == "ATTACK" or
        (policy.representative_view == "warning_as_attack" and row["state"] == "WARNING")
    )]
    false_negatives = [dict(row) for row, actual in labeled if actual and (
        row["state"] == "NORMAL" or
        (policy.representative_view == "warning_as_normal" and row["state"] == "WARNING")
    )]

    return {
        "policy": asdict(policy),
        "metrics": {
            "representative_view": policy.representative_view,
            "window": representative,
            "window_views": views,
            "warning_rate": _ratio(warning_count, total),
            "decision_coverage": _ratio(total - warning_count, total),
            "event": {
                **event_confusion,
                "precision": event_precision,
                "recall": event_recall,
                "f1": _f1(event_precision, event_recall),
                "false_alerts_per_hour": _ratio(event_confusion["false_positive"], normal_hours),
                "normal_observation_hours": normal_hours,
                "median_detection_delay": median(delays) if delays else None,
                "p95_detection_delay": _percentile(delays, 0.95),
            },
        },
        "confusion_matrices": {
            "window_views": {
                name: {key: value for key, value in metrics.items() if key.startswith(("true_", "false_"))}
                for name, metrics in views.items()
            },
            "event": event_confusion,
        },
        "errors": {"false_positives": false_positives, "false_negatives": false_negatives},
    }
