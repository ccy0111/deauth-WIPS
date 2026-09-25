"""Command-line entry point for the independent evaluator."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .evaluator import EvaluationPolicy, evaluate


def _read_rows(path: Path) -> list[dict[str, Any]]:
    if path.suffix == ".jsonl":
        with path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    if path.suffix == ".parquet":
        import pandas as pd
        return pd.read_parquet(path).to_dict("records")
    raise ValueError(f"unsupported input format: {path.suffix}")


def _write_parquet(path: Path, rows: list[dict[str, Any]]) -> None:
    import pandas as pd
    pd.DataFrame(rows).to_parquet(path, index=False, compression="zstd")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate detector output without invoking the detector")
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--ground-truth", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--policy", type=Path)
    parser.add_argument(
        "--dataset-role",
        required=True,
        choices=("development", "validation", "test"),
        help="Dataset role recorded for the feedback selector",
    )
    args = parser.parse_args()

    policy_data = {}
    if args.policy:
        policy_data = json.loads(args.policy.read_text(encoding="utf-8"))
        if "positive_labels" in policy_data:
            policy_data["positive_labels"] = tuple(policy_data["positive_labels"])
    policy = EvaluationPolicy(**policy_data)
    result = evaluate(_read_rows(args.predictions), _read_rows(args.ground_truth), policy)

    if args.output.exists() and any(args.output.iterdir()):
        raise FileExistsError("refusing to overwrite a non-empty output directory")
    errors = args.output / "errors"
    errors.mkdir(parents=True, exist_ok=True)
    window = result["metrics"]["window"]
    event = result["metrics"]["event"]
    metrics_payload = {
        "dataset_role": args.dataset_role,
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
    (args.output / "metrics.json").write_text(json.dumps(metrics_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (args.output / "confusion-matrix.json").write_text(json.dumps(result["confusion_matrices"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (args.output / "evaluation-policy.json").write_text(json.dumps(result["policy"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _write_parquet(errors / "false-positives.parquet", result["errors"]["false_positives"])
    _write_parquet(errors / "false-negatives.parquet", result["errors"]["false_negatives"])


if __name__ == "__main__":
    main()
