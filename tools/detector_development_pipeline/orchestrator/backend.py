"""Concrete execution backend connecting the four pipeline stages."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

from tools.detector_development_pipeline.detector import (
    ActiveRuleConfig,
    DeauthBurstCountRule,
    DetectionConfig,
    Detector,
    NormalizedEvent,
    RuleRegistry,
)
from tools.detector_development_pipeline.evaluator import EvaluationPolicy, evaluate
from tools.detector_development_pipeline.input.adapters import normalize_row
from tools.detector_development_pipeline.input.models import QualityReport


class ExperimentBackend(Protocol):
    """Boundary used by the controller; implementations own data and rules."""

    def execute(
        self,
        experiment_id: str,
        config: Mapping[str, Any],
        dataset_role: str,
        output_dir: Path,
    ) -> dict[str, Any]: ...


def build_rule_registry() -> RuleRegistry:
    """Project rule composition point.

    Concrete rules are registered here once implemented. The orchestrator does
    not inspect or special-case them.
    """

    return RuleRegistry((DeauthBurstCountRule(),))


class Awid3ParquetBackend:
    """Run input normalization, detector and evaluator for one dataset role."""

    def __init__(
        self,
        dataset_root: Path,
        assignment_path: Path,
        evaluation_policy_path: Path,
        registry_factory: Callable[[], RuleRegistry] = build_rule_registry,
    ) -> None:
        self.dataset_root = dataset_root
        self.assignment_path = assignment_path
        self.evaluation_policy_path = evaluation_policy_path
        self.registry_factory = registry_factory
        self._cache: dict[str, tuple[list[NormalizedEvent], list[dict[str, Any]]]] = {}

    @staticmethod
    def _pyarrow():
        try:
            import pyarrow as pa
            import pyarrow.parquet as pq
        except ImportError as error:
            raise RuntimeError(
                "전체 파이프라인 실행에는 pyarrow가 필요합니다."
            ) from error
        return pa, pq

    def _assignments(self, dataset_role: str) -> list[dict[str, str]]:
        import csv

        with self.assignment_path.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        selected = [row for row in rows if row["dataset_role"] == dataset_role]
        if not selected:
            raise ValueError(f"split has no sources for role: {dataset_role}")
        return selected

    def _load_role(
        self, dataset_role: str
    ) -> tuple[list[NormalizedEvent], list[dict[str, Any]]]:
        if dataset_role in self._cache:
            return self._cache[dataset_role]
        _, pq = self._pyarrow()
        events: list[NormalizedEvent] = []
        truths: list[dict[str, Any]] = []
        for assignment in self._assignments(dataset_role):
            source_id = assignment["source_id"]
            path = self.dataset_root / assignment["parquet_file"]
            quality = QualityReport(source_id=source_id)
            table = pq.read_table(path)
            for row_index, row in enumerate(table.to_pylist(), start=1):
                event, truth = normalize_row(
                    row, source_id=source_id, row_index=row_index, quality=quality
                )
                if event is not None:
                    events.append(NormalizedEvent(**asdict(event)))
                if truth is not None:
                    truths.append(asdict(truth))
        events.sort(key=lambda item: (item.source_id, item.event_time, item.source_record_id))
        self._cache[dataset_role] = (events, truths)
        return events, truths

    @staticmethod
    def _detection_config(config: Mapping[str, Any]) -> DetectionConfig:
        rules = tuple(
            ActiveRuleConfig(
                rule_id=item["rule_id"],
                weight=float(item.get("weight", 1.0)),
                options=dict(item.get("options", {})),
            )
            for item in config.get("active_rules", [])
        )
        return DetectionConfig(
            config_schema_version=str(config["config_schema_version"]),
            dataset_split_version=str(config["dataset_split_version"]),
            feature_set_version=str(config["feature_set_version"]),
            rule_set_version=str(config["rule_set_version"]),
            threshold_set_version=str(config["threshold_set_version"]),
            window_size=float(config["window_size"]),
            window_stride=float(config["window_stride"]),
            deauth_count_threshold=int(config["deauth_count_threshold"]),
            burst_gap_seconds=float(config["burst_gap_seconds"]),
            warning_threshold=float(config["warning_threshold"]),
            attack_threshold=float(config["attack_threshold"]),
            persistence_windows=int(config["persistence_windows"]),
            active_rules=rules,
            group_fields=tuple(config.get("group_fields", ("bssid",))),
            missing_rule_policy=str(config.get("missing_rule_policy", "error")),
            late_event_policy=str(config.get("late_event_policy", "reject")),
        )

    @staticmethod
    def _prediction_row(result: Any) -> dict[str, Any]:
        row = asdict(result)
        row["state"] = result.state.value
        row["activated_rule_ids"] = list(result.activated_rule_ids)
        return row

    @staticmethod
    def _metrics_payload(result: Mapping[str, Any], dataset_role: str) -> dict[str, Any]:
        window = result["metrics"]["window"]
        event = result["metrics"]["event"]
        return {
            "dataset_role": dataset_role,
            "window_precision": window["precision"],
            "window_recall": window["recall"],
            "window_f1": window["f1"],
            "event_precision": event["precision"],
            "event_recall": event["recall"],
            "event_f1": event["f1"],
            "false_alerts_per_hour": event["false_alerts_per_hour"],
            "median_detection_delay": event["median_detection_delay"],
            "p95_detection_delay": event["p95_detection_delay"],
            "details": result["metrics"],
        }

    def _evaluation_policy(self) -> EvaluationPolicy:
        data = json.loads(self.evaluation_policy_path.read_text(encoding="utf-8"))
        data["positive_labels"] = tuple(data["positive_labels"])
        return EvaluationPolicy(**data)

    def execute(
        self,
        experiment_id: str,
        config: Mapping[str, Any],
        dataset_role: str,
        output_dir: Path,
    ) -> dict[str, Any]:
        pa, pq = self._pyarrow()
        events, truths = self._load_role(dataset_role)
        detector = Detector(self.registry_factory())
        results = detector.run(
            events, self._detection_config(config), experiment_id=experiment_id
        )
        predictions = [self._prediction_row(result) for result in results]
        evaluation = evaluate(
            predictions,
            truths,
            self._evaluation_policy(),
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        prediction_table = pa.Table.from_pylist(predictions)
        pq.write_table(
            prediction_table,
            output_dir / "predictions.parquet",
            compression="zstd",
        )
        errors = output_dir / "errors"
        errors.mkdir(exist_ok=True)
        for name, rows in evaluation["errors"].items():
            pq.write_table(
                pa.Table.from_pylist(rows, schema=prediction_table.schema),
                errors / f"{name.replace('_', '-')}.parquet",
                compression="zstd",
            )
        (output_dir / "confusion-matrix.json").write_text(
            json.dumps(evaluation["confusion_matrices"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return self._metrics_payload(evaluation, dataset_role)
