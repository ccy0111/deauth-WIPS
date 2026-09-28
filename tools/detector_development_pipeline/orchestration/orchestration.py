"""Run the complete three-stage detector parameter search."""

from __future__ import annotations

from itertools import product
from pathlib import Path

from ..detector import detect
from ..evaluator import evaluate
from ..feedback import save_candidate, save_final_test, save_selected, select_top
from ..input import load_dataset
from ..models import DetectorParams, EvaluationResult


WINDOW_GEOMETRIES = (
    (0.25, 0.125),
    (0.5, 0.25),
    (0.5, 0.5),
    (1.0, 0.5),
    (1.0, 1.0),
    (2.0, 1.0),
    (2.0, 2.0),
    (5.0, 1.0),
    (5.0, 2.5),
    (10.0, 5.0),
)
DEAUTH_COUNT_THRESHOLDS = (3, 5, 8, 10, 15, 20)
BURST_GAP_SECONDS = (0.1, 0.25, 0.5, 1.0, 2.0)
WARNING_THRESHOLDS = (0.3, 0.4, 0.5, 0.6, 0.7)
ATTACK_THRESHOLDS = (0.6, 0.7, 0.8, 0.9)
ATTACK_COUNT_THRESHOLDS = (1, 2, 3, 5)


def _stage_one_params() -> list[DetectorParams]:
    candidates: list[DetectorParams] = []
    for (window_size, window_stride), count, gap in product(
        WINDOW_GEOMETRIES, DEAUTH_COUNT_THRESHOLDS, BURST_GAP_SECONDS
    ):
        if gap > window_size:
            continue
        candidates.append(
            DetectorParams(
                window_size=window_size,
                window_stride=window_stride,
                deauth_count_threshold=count,
                burst_gap_seconds=gap,
                warning_threshold=0.5,
                attack_threshold=0.8,
                attack_count_threshold=1,
            )
        )
    return candidates


def _stage_two_params(selected: list[EvaluationResult]) -> list[DetectorParams]:
    candidates: list[DetectorParams] = []
    for result, warning, attack in product(
        selected, WARNING_THRESHOLDS, ATTACK_THRESHOLDS
    ):
        if warning >= attack:
            continue
        base = result.detector_params
        candidates.append(
            DetectorParams(
                window_size=base.window_size,
                window_stride=base.window_stride,
                deauth_count_threshold=base.deauth_count_threshold,
                burst_gap_seconds=base.burst_gap_seconds,
                warning_threshold=warning,
                attack_threshold=attack,
                attack_count_threshold=1,
            )
        )
    return candidates


def _stage_three_params(selected: list[EvaluationResult]) -> list[DetectorParams]:
    candidates: list[DetectorParams] = []
    for result, count in product(selected, ATTACK_COUNT_THRESHOLDS):
        base = result.detector_params
        candidates.append(
            DetectorParams(
                window_size=base.window_size,
                window_stride=base.window_stride,
                deauth_count_threshold=base.deauth_count_threshold,
                burst_gap_seconds=base.burst_gap_seconds,
                warning_threshold=base.warning_threshold,
                attack_threshold=base.attack_threshold,
                attack_count_threshold=count,
            )
        )
    return candidates


def _run_stage(
    stage_name: str,
    candidates: list[DetectorParams],
    keep: int,
    events: list,
    ground_truth: list,
    output_dir: Path,
) -> list[EvaluationResult]:
    results: list[EvaluationResult] = []
    for candidate_number, params in enumerate(candidates, start=1):
        detections = detect(events, params)
        result = evaluate(detections, ground_truth, params)
        save_candidate(output_dir, stage_name, candidate_number, result)
        results.append(result)
    selected = select_top(results, keep)
    save_selected(output_dir, stage_name, selected)
    return selected


def run_tuning(
    dataset_dir: Path,
    assignment_file: Path,
    output_dir: Path,
) -> EvaluationResult:
    """Tune on validation data and evaluate the final candidate on test once."""
    validation_events, validation_truth = load_dataset(
        dataset_dir, assignment_file, "validation"
    )

    stage_one = _run_stage(
        "stage-01-window-and-burst",
        _stage_one_params(),
        5,
        validation_events,
        validation_truth,
        output_dir,
    )
    stage_two = _run_stage(
        "stage-02-thresholds",
        _stage_two_params(stage_one),
        3,
        validation_events,
        validation_truth,
        output_dir,
    )
    stage_three = _run_stage(
        "stage-03-attack-count",
        _stage_three_params(stage_two),
        1,
        validation_events,
        validation_truth,
        output_dir,
    )

    final_params = stage_three[0].detector_params
    test_events, test_truth = load_dataset(dataset_dir, assignment_file, "test")
    final_result = evaluate(detect(test_events, final_params), test_truth, final_params)
    save_final_test(output_dir, final_result)
    return final_result
