"""Run the documented three-stage parameter search without CLI options."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any, Mapping

from tools.detector_development_pipeline.feedback.feedback_controller import CandidateGenerator, canonical_hash

from .backend import Awid3ParquetBackend, ExperimentBackend


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def _write_json(path: Path, value: Mapping[str, Any], *, overwrite: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise FileExistsError(f"refusing to overwrite artifact: {path}")
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _code_revision(root: Path) -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, check=True,
            capture_output=True, text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


@dataclass(frozen=True)
class OrchestratorPaths:
    repository_root: Path
    grid: Path
    dataset_root: Path
    assignment: Path
    evaluation_policy: Path
    output_root: Path

    @classmethod
    def defaults(cls) -> "OrchestratorPaths":
        root = Path(__file__).resolve().parents[3]
        dataset = root / "data/processed/awid3/deauth_selected"
        return cls(
            repository_root=root,
            grid=root / "docs/design/tools/detector_development_pipeline/rule-tuning-grid.json",
            dataset_root=dataset,
            assignment=dataset / "splits/split-v1/assignment.csv",
            evaluation_policy=root / "docs/design/tools/detector_development_pipeline/evaluation-policy-v1.json",
            output_root=(
                root
                / "tools/detector_development_pipeline/artifacts/tuning/split-v1"
            ),
        )


class StagedOrchestrator:
    """Coordinate candidate generation, execution, evaluation and selection."""

    def __init__(
        self,
        paths: OrchestratorPaths,
        backend: ExperimentBackend,
    ) -> None:
        self.paths = paths
        self.backend = backend
        self.generator = CandidateGenerator.from_path(paths.grid)
        selection_policy = self.generator.grid.get("selection_policy", {})
        budget = selection_policy.get("false_alerts_per_hour_budget")
        if budget is None:
            raise ValueError("false_alerts_per_hour_budget must be configured")
        self.false_alerts_per_hour_budget = float(budget)
        if self.false_alerts_per_hour_budget < 0:
            raise ValueError("false_alerts_per_hour_budget must be non-negative")

    @classmethod
    def default(cls) -> "StagedOrchestrator":
        paths = OrchestratorPaths.defaults()
        backend = Awid3ParquetBackend(
            paths.dataset_root, paths.assignment, paths.evaluation_policy
        )
        return cls(paths, backend)

    @staticmethod
    def _metric(metrics: Mapping[str, Any], key: str, worst: float) -> float:
        value = metrics.get(key)
        return worst if value is None else float(value)

    @classmethod
    def _rank(cls, metrics: Mapping[str, Any]) -> tuple[float, ...]:
        return (
            -cls._metric(metrics, "event_recall", -1.0),
            -cls._metric(metrics, "event_f1", -1.0),
            -cls._metric(metrics, "window_f1", -1.0),
            cls._metric(metrics, "median_detection_delay", float("inf")),
            cls._metric(metrics, "p95_detection_delay", float("inf")),
            cls._metric(metrics, "false_alerts_per_hour", float("inf")),
        )

    def _initialize(self) -> dict[str, Any]:
        if not self.paths.assignment.exists():
            raise FileNotFoundError(f"missing split assignment: {self.paths.assignment}")
        run_path = self.paths.output_root / "run.json"
        if run_path.exists():
            return _read_json(run_path)
        run = {
            "schema_version": "1.0",
            "search_method": "staged_grid_search",
            "dataset_split_version": "split-v1",
            "dataset_assignment_sha256": _file_sha256(self.paths.assignment),
            "grid_sha256": _file_sha256(self.paths.grid),
            "evaluation_policy_sha256": _file_sha256(self.paths.evaluation_policy),
            "code_revision": _code_revision(self.paths.repository_root),
            "false_alerts_per_hour_budget": self.false_alerts_per_hour_budget,
            "false_alerts_budget_policy": "exclude_missing_or_exceeding_candidates",
            "status": "running",
            "created_at": _now(),
            "updated_at": _now(),
            "completed_at": None,
        }
        _write_json(run_path, run)
        return run

    def _run_candidate(
        self, stage: int, config: Mapping[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        config_hash = canonical_hash(config)
        experiment_id = f"stage-{stage}-{config_hash[:12]}"
        directory = self.paths.output_root / f"stage-{stage:02d}" / "experiments" / experiment_id
        config_path = directory / "config.json"
        run_path = directory / "run.json"
        metrics_path = directory / "metrics.json"
        if metrics_path.exists():
            return experiment_id, _read_json(metrics_path)
        directory.mkdir(parents=True, exist_ok=True)
        if not config_path.exists():
            _write_json(config_path, dict(config))
        run = _read_json(run_path) if run_path.exists() else {
            "experiment_id": experiment_id,
            "stage": stage,
            "config_hash": config_hash,
            "status": "pending",
            "created_at": _now(),
            "started_at": None,
            "finished_at": None,
            "error": None,
        }
        run.update({"status": "running", "started_at": run["started_at"] or _now(), "error": None})
        _write_json(run_path, run, overwrite=True)
        try:
            metrics = self.backend.execute(
                experiment_id, config, "validation", directory
            )
            if metrics.get("dataset_role") != "validation":
                raise ValueError("backend must return validation metrics for tuning")
            _write_json(metrics_path, metrics)
            run.update({"status": "completed", "finished_at": _now()})
            _write_json(run_path, run, overwrite=True)
            return experiment_id, metrics
        except Exception as error:
            run.update({"status": "failed", "finished_at": _now(), "error": repr(error)})
            _write_json(run_path, run, overwrite=True)
            raise

    def _run_stage(
        self, stage: int, base_config: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        stage_root = self.paths.output_root / f"stage-{stage:02d}"
        selected_path = stage_root / "selected.json"
        if selected_path.exists():
            return _read_json(selected_path)
        candidates = self.generator.generate(stage, base_config)
        completed: list[tuple[tuple[float, ...], str, dict[str, Any], dict[str, Any]]] = []
        for config in candidates:
            experiment_id, metrics = self._run_candidate(stage, config)
            false_alerts = metrics.get("false_alerts_per_hour")
            if (
                false_alerts is not None
                and float(false_alerts) <= self.false_alerts_per_hour_budget
            ):
                completed.append((self._rank(metrics), experiment_id, config, metrics))
        if not completed:
            raise RuntimeError(
                f"stage {stage} produced no candidates within "
                f"false_alerts_per_hour_budget={self.false_alerts_per_hour_budget}"
            )
        _, experiment_id, config, metrics = min(completed, key=lambda item: item[0])
        selected = {
            "stage": stage,
            "candidate_count": len(candidates),
            "selected_experiment_id": experiment_id,
            "selected_at": _now(),
            "selection_policy": {
                "false_alerts_per_hour_budget": self.false_alerts_per_hour_budget,
                "ranking": [
                    "event_recall_desc", "event_f1_desc", "window_f1_desc",
                    "median_detection_delay_asc", "p95_detection_delay_asc",
                    "false_alerts_per_hour_asc",
                ],
            },
            "config": config,
            "metrics": metrics,
        }
        _write_json(selected_path, selected)
        return selected

    def _run_final_test(self, config: Mapping[str, Any]) -> dict[str, Any]:
        directory = self.paths.output_root / "final-test"
        result_path = directory / "result.json"
        if result_path.exists():
            return _read_json(result_path)
        config_hash = canonical_hash(config)
        experiment_id = f"final-test-{config_hash[:12]}"
        directory.mkdir(parents=True, exist_ok=True)
        if not (directory / "config.json").exists():
            _write_json(directory / "config.json", dict(config))
        metrics = self.backend.execute(experiment_id, config, "test", directory)
        if metrics.get("dataset_role") != "test":
            raise ValueError("backend must return test metrics for final evaluation")
        result = {
            "experiment_id": experiment_id,
            "config_hash": config_hash,
            "completed_at": _now(),
            "metrics": metrics,
        }
        _write_json(result_path, result)
        return result

    def run(self) -> dict[str, Any]:
        run = self._initialize()
        if run.get("status") == "completed":
            return _read_json(self.paths.output_root / "result.json")
        try:
            selections: list[dict[str, Any]] = []
            base: Mapping[str, Any] | None = None
            for stage in (1, 2, 3):
                selected = self._run_stage(stage, base)
                selections.append(selected)
                base = selected["config"]
            assert base is not None
            selected_config = {
                "selected_at": _now(),
                "source_stage": 3,
                "config": dict(base),
            }
            selected_path = self.paths.output_root / "selected-config.json"
            if not selected_path.exists():
                _write_json(selected_path, selected_config)
            final_test = self._run_final_test(base)
            result = {
                "status": "completed",
                "completed_at": _now(),
                "stages": [
                    {
                        "stage": item["stage"],
                        "candidate_count": item["candidate_count"],
                        "selected_experiment_id": item["selected_experiment_id"],
                    }
                    for item in selections
                ],
                "selected_config_path": str(
                    selected_path.relative_to(self.paths.repository_root)
                ),
                "final_test": final_test,
            }
            _write_json(self.paths.output_root / "result.json", result)
            run.update({
                "status": "completed", "updated_at": _now(), "completed_at": _now(),
                "error": None,
            })
            _write_json(self.paths.output_root / "run.json", run, overwrite=True)
            return result
        except Exception as error:
            run.update({"status": "failed", "updated_at": _now(), "error": repr(error)})
            _write_json(self.paths.output_root / "run.json", run, overwrite=True)
            raise
