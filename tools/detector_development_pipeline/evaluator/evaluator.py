"""Evaluate window-level detector output against packet-level ground truth."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable

from tools.detector_development_pipeline.models import (
    DetectionResult,
    DetectionState,
    DetectorParams,
    EvaluationResult,
    GroundTruth,
    GroundTruthLabel,
)


_STATE_PRIORITY = {
    DetectionState.NORMAL: 0,
    DetectionState.WARNING: 1,
    DetectionState.ATTACK: 2,
}


def evaluate(
    detections: Iterable[DetectionResult],
    ground_truth: Iterable[GroundTruth],
    params: DetectorParams,
) -> EvaluationResult:
    """Compare global detector windows with the corresponding ground truth.

    Results from different BSSID groups are merged when their ``source_id``,
    ``window_start`` and ``window_end`` are equal. Ground-truth events are
    matched to a window with inclusive boundaries. Only ``ATTACK`` is treated
    as a positive prediction; ``WARNING`` is retained as a diagnostic count
    and treated as a negative prediction in the confusion matrix.
    """

    windows = _merge_detection_windows(detections)
    deauth_times = _index_deauth_times(ground_truth)

    true_positive = 0
    true_negative = 0
    false_positive = 0
    false_negative = 0
    warning_count = 0

    for (source_id, window_start, window_end), state in windows.items():
        predicted_attack = state is DetectionState.ATTACK
        actual_attack = _contains_deauth(
            deauth_times.get(source_id, ()), window_start, window_end
        )

        if state is DetectionState.WARNING:
            warning_count += 1

        if predicted_attack and actual_attack:
            true_positive += 1
        elif predicted_attack:
            false_positive += 1
        elif actual_attack:
            false_negative += 1
        else:
            true_negative += 1

    evaluated_windows = len(windows)
    precision = _ratio(true_positive, true_positive + false_positive)
    recall = _ratio(true_positive, true_positive + false_negative)
    f1 = _ratio(
        2 * true_positive,
        2 * true_positive + false_positive + false_negative,
    )
    warning_rate = _ratio(warning_count, evaluated_windows)

    return EvaluationResult(
        detector_params=params,
        true_positive=true_positive,
        true_negative=true_negative,
        false_positive=false_positive,
        false_negative=false_negative,
        precision=precision,
        recall=recall,
        f1=f1,
        evaluated_windows=evaluated_windows,
        warning_count=warning_count,
        warning_rate=warning_rate,
    )


def _merge_detection_windows(
    detections: Iterable[DetectionResult],
) -> dict[tuple[str, float, float], DetectionState]:
    windows: dict[tuple[str, float, float], DetectionState] = {}

    for detection in detections:
        key = (
            detection.source_id,
            detection.window_start,
            detection.window_end,
        )
        previous = windows.get(key)
        if previous is None or _STATE_PRIORITY[detection.state] > _STATE_PRIORITY[previous]:
            windows[key] = detection.state

    return windows


def _index_deauth_times(
    ground_truth: Iterable[GroundTruth],
) -> dict[str, tuple[float, ...]]:
    times_by_source: defaultdict[str, list[float]] = defaultdict(list)

    for truth in ground_truth:
        if truth.label is GroundTruthLabel.DEAUTH:
            times_by_source[truth.source_id].append(truth.event_time)

    return {
        source_id: tuple(sorted(event_times))
        for source_id, event_times in times_by_source.items()
    }


def _contains_deauth(
    sorted_event_times: tuple[float, ...],
    window_start: float,
    window_end: float,
) -> bool:
    first = bisect_left(sorted_event_times, window_start)
    return first < bisect_right(sorted_event_times, window_end)


def _ratio(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator
