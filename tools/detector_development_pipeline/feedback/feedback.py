"""Store and rank evaluation results produced during detector tuning."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from tools.detector_development_pipeline.models import EvaluationResult


def select_top(
    results: Iterable[EvaluationResult], count: int
) -> list[EvaluationResult]:
    """Return the best results by F1, recall, and original candidate order."""

    if count < 0:
        raise ValueError("count must be greater than or equal to 0")

    # Python's sort is stable, so an exact tie preserves the iterable's original
    # order, which is the candidate-number order supplied by orchestration.
    return sorted(results, key=_ranking_key)[:count]


def save_candidate(
    output_dir: Path,
    stage_name: str,
    candidate_number: int,
    result: EvaluationResult,
) -> Path:
    """Save one candidate under a stage's candidates directory."""

    stage_dir = _stage_dir(output_dir, stage_name)
    if candidate_number < 1:
        raise ValueError("candidate_number must be at least 1")

    path = stage_dir / "candidates" / f"candidate-{candidate_number:04d}.json"
    return _write_json(path, result.to_dict())


def save_selected(
    output_dir: Path,
    stage_name: str,
    results: Iterable[EvaluationResult],
) -> Path:
    """Save the ordered candidates selected to pass a tuning stage."""

    path = _stage_dir(output_dir, stage_name) / "selected.json"
    return _write_json(path, [result.to_dict() for result in results])


def save_final_test(output_dir: Path, result: EvaluationResult) -> Path:
    """Save the test-set evaluation for the final detector parameters."""

    return _write_json(Path(output_dir) / "final-test.json", result.to_dict())


def _ranking_key(result: EvaluationResult) -> tuple[bool, float, bool, float]:
    return (
        result.f1 is None,
        -(result.f1 if result.f1 is not None else 0.0),
        result.recall is None,
        -(result.recall if result.recall is not None else 0.0),
    )


def _stage_dir(output_dir: Path, stage_name: str) -> Path:
    if not stage_name or Path(stage_name).name != stage_name:
        raise ValueError("stage_name must be one non-empty directory name")
    return Path(output_dir) / stage_name


def _write_json(path: Path, value: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path
