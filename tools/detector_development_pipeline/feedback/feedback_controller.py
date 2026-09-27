"""Generate, record, and select immutable detector tuning experiments."""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import re
import shutil
from typing import Any, Iterable, Mapping


DEFAULT_GRID = Path("docs/design/tools/detector_development_pipeline/rule-tuning-grid.json")
DEFAULT_ARTIFACTS_ROOT = Path(__file__).resolve().parents[1] / "artifacts"
DEFAULT_EXPERIMENTS_ROOT = DEFAULT_ARTIFACTS_ROOT / "experiments"
EXPERIMENT_ID_PATTERN = re.compile(r"-(\d{5})$")


def _read_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def _write_json_once(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"refusing to overwrite immutable artifact: {path}")
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")


def canonical_hash(value: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CandidateGenerator:
    """Create valid candidates for one stage of the documented grid search."""

    def __init__(self, grid: Mapping[str, Any]) -> None:
        self.grid = deepcopy(dict(grid))
        self.search_space = self.grid["search_space"]
        self.strategy = self.grid["search_strategy"]

    @classmethod
    def from_path(cls, path: Path) -> "CandidateGenerator":
        return cls(_read_json(path))

    def initial_config(self) -> dict[str, Any]:
        config = deepcopy(self.strategy["initial_values"])
        for field, values in self.grid["version_fields"].items():
            if len(values) != 1:
                raise ValueError(
                    f"version field {field!r} must contain exactly one active value"
                )
            config[field] = values[0]
        config["config_schema_version"] = self.grid["schema_version"]
        return config

    def generate(
        self,
        stage: int,
        base_config: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        base = self.initial_config()
        if base_config is not None:
            base.update(deepcopy(dict(base_config)))

        if stage == 1:
            variants: Iterable[tuple[Any, ...]] = itertools.product(
                self.search_space["window_geometry"],
                self.search_space["deauth_count_threshold"],
                self.search_space["burst_gap_seconds"],
            )
            candidates = []
            for geometry, count_threshold, burst_gap in variants:
                candidate = deepcopy(base)
                candidate.update(geometry)
                candidate["deauth_count_threshold"] = count_threshold
                candidate["burst_gap_seconds"] = burst_gap
                candidates.append(candidate)
        elif stage == 2:
            candidates = []
            for warning, attack in itertools.product(
                self.search_space["warning_threshold"],
                self.search_space["attack_threshold"],
            ):
                candidate = deepcopy(base)
                candidate["warning_threshold"] = warning
                candidate["attack_threshold"] = attack
                candidates.append(candidate)
        elif stage == 3:
            candidates = []
            for persistence in self.search_space["persistence_windows"]:
                candidate = deepcopy(base)
                candidate["persistence_windows"] = persistence
                candidates.append(candidate)
        else:
            raise ValueError("stage must be 1, 2, or 3")

        unique: dict[str, dict[str, Any]] = {}
        for candidate in candidates:
            if self.is_valid(candidate):
                unique[canonical_hash(candidate)] = candidate
        return [unique[key] for key in sorted(unique)]

    @staticmethod
    def is_valid(config: Mapping[str, Any]) -> bool:
        required = {
            "window_size",
            "window_stride",
            "deauth_count_threshold",
            "burst_gap_seconds",
            "warning_threshold",
            "attack_threshold",
            "persistence_windows",
        }
        if not required.issubset(config):
            return False
        stride = float(config["window_stride"])
        return (
            stride <= float(config["window_size"])
            and float(config["warning_threshold"])
            < float(config["attack_threshold"])
            and 0 < float(config["burst_gap_seconds"])
            <= float(config["window_size"])
            and int(config["deauth_count_threshold"]) >= 1
            and int(config["persistence_windows"]) >= 1
        )


class ExperimentStore:
    """Persist immutable candidate configs and mutable execution status."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _next_sequence(self) -> int:
        maximum = 0
        for child in self.root.iterdir():
            match = EXPERIMENT_ID_PATTERN.search(child.name)
            if match:
                maximum = max(maximum, int(match.group(1)))
        return maximum + 1

    def create_candidates(
        self,
        candidates: Iterable[Mapping[str, Any]],
        stage: int,
        dataset_hash: str | None = None,
        code_revision: str | None = None,
    ) -> list[str]:
        existing_hashes = {
            run.get("config_hash")
            for run in self._runs()
            if run.get("config_hash")
        }
        sequence = self._next_sequence()
        created: list[str] = []

        for candidate in candidates:
            config = deepcopy(dict(candidate))
            config_hash = canonical_hash(config)
            if config_hash in existing_hashes:
                continue
            experiment_id = (
                f"awid3-deauth-{config['dataset_split_version']}-"
                f"{config['rule_set_version']}-{sequence:05d}"
            )
            experiment_dir = self.root / experiment_id
            experiment_dir.mkdir(parents=False, exist_ok=False)
            _write_json_once(experiment_dir / "config.json", config)
            _write_json_once(
                experiment_dir / "run.json",
                {
                    "experiment_id": experiment_id,
                    "status": "pending",
                    "stage": stage,
                    "created_at": _utc_now(),
                    "started_at": None,
                    "finished_at": None,
                    "config_hash": config_hash,
                    "dataset_hash": dataset_hash,
                    "code_revision": code_revision,
                    "error": None,
                },
            )
            created.append(experiment_id)
            existing_hashes.add(config_hash)
            sequence += 1
        return created

    def _runs(self) -> Iterable[dict[str, Any]]:
        for path in sorted(self.root.glob("*/run.json")):
            yield _read_json(path)

    def record_metrics(
        self,
        experiment_id: str,
        metrics_path: Path,
    ) -> None:
        experiment_dir = self.root / experiment_id
        run_path = experiment_dir / "run.json"
        if not run_path.exists():
            raise FileNotFoundError(f"unknown experiment: {experiment_id}")
        target = experiment_dir / "metrics.json"
        if target.exists():
            raise FileExistsError(f"metrics already recorded: {target}")
        metrics = _read_json(metrics_path)
        _write_json_once(target, metrics)

        run = _read_json(run_path)
        run["status"] = "completed"
        run["finished_at"] = _utc_now()
        temporary = run_path.with_suffix(".json.tmp")
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(run, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
        temporary.replace(run_path)


class ValidationSelector:
    """Select the best completed validation experiment under an alert budget."""

    def __init__(self, experiments_root: Path) -> None:
        self.root = experiments_root

    @staticmethod
    def _number(metrics: Mapping[str, Any], key: str, default: float) -> float:
        value = metrics.get(key)
        if value is None:
            return default
        return float(value)

    def select(self, false_alerts_budget: float) -> tuple[str, dict[str, Any]]:
        ranked: list[tuple[tuple[float, ...], str, dict[str, Any]]] = []
        for metrics_path in sorted(self.root.glob("*/metrics.json")):
            experiment_dir = metrics_path.parent
            run = _read_json(experiment_dir / "run.json")
            metrics = _read_json(metrics_path)
            if run.get("status") != "completed":
                continue
            if metrics.get("dataset_role") != "validation":
                continue
            false_alerts = self._number(
                metrics, "false_alerts_per_hour", float("inf")
            )
            if false_alerts > false_alerts_budget:
                continue
            rank = (
                -self._number(metrics, "event_recall", -1.0),
                -self._number(metrics, "event_f1", -1.0),
                -self._number(metrics, "window_f1", -1.0),
                self._number(metrics, "median_detection_delay", float("inf")),
                self._number(metrics, "p95_detection_delay", float("inf")),
                false_alerts,
            )
            ranked.append(
                (rank, run["experiment_id"], _read_json(experiment_dir / "config.json"))
            )
        if not ranked:
            raise ValueError("no completed validation experiment satisfies the budget")
        _, experiment_id, config = min(ranked, key=lambda item: item[0])
        return experiment_id, config


def _command_generate(args: argparse.Namespace) -> None:
    generator = CandidateGenerator.from_path(args.grid)
    base = _read_json(args.base_config) if args.base_config else None
    candidates = generator.generate(args.stage, base)
    created = ExperimentStore(args.experiments_dir).create_candidates(
        candidates,
        stage=args.stage,
        dataset_hash=args.dataset_hash,
        code_revision=args.code_revision,
    )
    print(json.dumps({"valid_candidates": len(candidates), "created": created}, indent=2))


def _command_record(args: argparse.Namespace) -> None:
    ExperimentStore(args.experiments_dir).record_metrics(
        args.experiment_id,
        args.metrics,
    )


def _command_select(args: argparse.Namespace) -> None:
    experiment_id, config = ValidationSelector(args.experiments_dir).select(
        args.false_alerts_budget
    )
    selected = {
        "selected_experiment_id": experiment_id,
        "selected_at": _utc_now(),
        "false_alerts_budget": args.false_alerts_budget,
        "config": config,
    }
    _write_json_once(args.output, selected)
    print(json.dumps(selected, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(required=True)

    generate = subparsers.add_parser("generate", help="create immutable candidates")
    generate.add_argument("--grid", type=Path, default=DEFAULT_GRID)
    generate.add_argument("--stage", type=int, required=True, choices=(1, 2, 3))
    generate.add_argument("--base-config", type=Path)
    generate.add_argument(
        "--experiments-dir", type=Path, default=DEFAULT_EXPERIMENTS_ROOT
    )
    generate.add_argument("--dataset-hash")
    generate.add_argument("--code-revision")
    generate.set_defaults(func=_command_generate)

    record = subparsers.add_parser("record", help="record evaluator metrics")
    record.add_argument(
        "--experiments-dir", type=Path, default=DEFAULT_EXPERIMENTS_ROOT
    )
    record.add_argument("--experiment-id", required=True)
    record.add_argument("--metrics", type=Path, required=True)
    record.set_defaults(func=_command_record)

    select = subparsers.add_parser("select", help="select a validation candidate")
    select.add_argument(
        "--experiments-dir", type=Path, default=DEFAULT_EXPERIMENTS_ROOT
    )
    select.add_argument("--false-alerts-budget", type=float, required=True)
    select.add_argument(
        "--output", type=Path, default=DEFAULT_ARTIFACTS_ROOT / "selected-config.json"
    )
    select.set_defaults(func=_command_select)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
