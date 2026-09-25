"""Create a deterministic, group-stratified split from the AWID3 manifest."""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
import random
from typing import Any


ROLES = ("development", "validation", "test")
TARGET_RATIOS = (0.70, 0.15, 0.15)
DEFAULT_SEED = 20260926


def _source_number(source_file: str) -> int:
    stem = Path(source_file).stem
    try:
        return int(stem.rsplit("_", 1)[1])
    except (IndexError, ValueError) as error:
        raise ValueError(f"source filename has no numeric suffix: {source_file}") from error


def read_manifest(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8", newline="") as stream:
        for raw in csv.DictReader(stream):
            labels = json.loads(raw["label_counts"])
            rows.append(
                {
                    "source_id": raw["source_id"],
                    "source_file": raw["source_file"],
                    "source_number": _source_number(raw["source_file"]),
                    "row_count": int(raw["row_count"]),
                    "normal_count": int(labels.get("Normal", 0)),
                    "deauth_count": int(labels.get("Deauth", 0)),
                }
            )
    rows.sort(key=lambda row: row["source_number"])
    if not rows:
        raise ValueError("manifest is empty")
    if len({row["source_id"] for row in rows}) != len(rows):
        raise ValueError("source_id must be unique")
    return rows


def _positive_blocks(rows: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Pair adjacent positive chunks to reduce boundary leakage."""
    positive = [row for row in rows if row["deauth_count"] > 0]
    blocks: list[list[dict[str, Any]]] = []
    index = 0
    while index < len(positive):
        block = [positive[index]]
        if (
            index + 1 < len(positive)
            and positive[index + 1]["source_number"]
            == positive[index]["source_number"] + 1
        ):
            block.append(positive[index + 1])
            index += 1
        blocks.append(block)
        index += 1
    return blocks


def _relative_square(actual: int, target: float) -> float:
    return ((actual - target) / target) ** 2


def assign_roles(
    rows: list[dict[str, Any]], seed: int = DEFAULT_SEED
) -> dict[str, tuple[str, str]]:
    """Return source_id -> (role, block_id) using row and label balance."""
    positive_blocks = _positive_blocks(rows)
    normal_rows = [row for row in rows if row["deauth_count"] == 0]
    total_rows = sum(row["row_count"] for row in rows)
    total_positive = sum(row["deauth_count"] for row in rows)
    row_targets = [total_rows * ratio for ratio in TARGET_RATIOS]
    positive_targets = [total_positive * ratio for ratio in TARGET_RATIOS]

    best: tuple[Any, ...] | None = None
    normal_count = len(normal_rows)
    if normal_count == 0:
        raise ValueError("at least one normal-only source is required")
    average_normal_rows = sum(row["row_count"] for row in normal_rows) / normal_count
    for block_roles in itertools.product(range(3), repeat=len(positive_blocks)):
        if any(block_roles.count(role) == 0 for role in range(3)):
            continue
        positive_rows = [
            sum(
                row["row_count"]
                for block, assigned in zip(positive_blocks, block_roles)
                if assigned == role
                for row in block
            )
            for role in range(3)
        ]
        positive_counts = [
            sum(
                row["deauth_count"]
                for block, assigned in zip(positive_blocks, block_roles)
                if assigned == role
                for row in block
            )
            for role in range(3)
        ]
        for development_normals in range(normal_count + 1):
            for validation_normals in range(normal_count - development_normals + 1):
                normal_counts = (
                    development_normals,
                    validation_normals,
                    normal_count - development_normals - validation_normals,
                )
                estimated_rows = [
                    positive_rows[role] + normal_counts[role] * average_normal_rows
                    for role in range(3)
                ]
                score = sum(
                    _relative_square(estimated_rows[role], row_targets[role])
                    + _relative_square(positive_counts[role], positive_targets[role])
                    for role in range(3)
                )
                candidate = (
                    score,
                    tuple(positive_counts),
                    tuple(estimated_rows),
                    tuple(block_roles),
                    normal_counts,
                )
                if best is None or candidate < best:
                    best = candidate

    if best is None:
        raise ValueError("at least three positive groups are required")

    _, _, _, selected_block_roles, selected_normal_counts = best
    assignment: dict[str, tuple[str, str]] = {}
    for block_index, (block, role_index) in enumerate(
        zip(positive_blocks, selected_block_roles), start=1
    ):
        for row in block:
            assignment[row["source_id"]] = (
                ROLES[role_index], f"positive-block-{block_index:02d}"
            )

    shuffled_normals = normal_rows.copy()
    random.Random(seed).shuffle(shuffled_normals)
    cursor = 0
    for role_index, count in enumerate(selected_normal_counts):
        for row in shuffled_normals[cursor : cursor + count]:
            assignment[row["source_id"]] = (
                ROLES[role_index], f"normal-{row['source_number']:02d}"
            )
        cursor += count
    return assignment


def build_outputs(
    rows: list[dict[str, Any]], assignment: dict[str, tuple[str, str]], seed: int
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    output_rows: list[dict[str, Any]] = []
    for row in rows:
        role, block_id = assignment[row["source_id"]]
        output_rows.append(
            {
                "dataset_role": role,
                "block_id": block_id,
                "source_id": row["source_id"],
                "source_file": row["source_file"],
                "parquet_file": f"parquet/{row['source_id']}-part-00000.parquet",
                "row_count": row["row_count"],
                "normal_count": row["normal_count"],
                "deauth_count": row["deauth_count"],
            }
        )

    total_rows = sum(row["row_count"] for row in output_rows)
    total_deauth = sum(row["deauth_count"] for row in output_rows)
    summaries = []
    for role, target_ratio in zip(ROLES, TARGET_RATIOS):
        selected = [row for row in output_rows if row["dataset_role"] == role]
        rows_count = sum(row["row_count"] for row in selected)
        normal_count = sum(row["normal_count"] for row in selected)
        deauth_count = sum(row["deauth_count"] for row in selected)
        summaries.append(
            {
                "dataset_role": role,
                "target_ratio": target_ratio,
                "source_count": len(selected),
                "row_count": rows_count,
                "row_ratio": rows_count / total_rows,
                "normal_count": normal_count,
                "deauth_count": deauth_count,
                "deauth_share": deauth_count / total_deauth,
                "deauth_prevalence": deauth_count / rows_count,
            }
        )
    return output_rows, {
        "split_version": "split-v1",
        "method": "deterministic_group_stratified_holdout",
        "seed": seed,
        "target_ratios": dict(zip(ROLES, TARGET_RATIOS)),
        "grouping": (
            "Parquet source files are indivisible. Adjacent source files containing "
            "Deauth labels are paired before assignment."
        ),
        "optimization": (
            "Minimize the sum of squared relative deviations from target total-row "
            "counts and target Deauth counts."
        ),
        "summary": summaries,
    }


def write_outputs(
    output_dir: Path, rows: list[dict[str, Any]], summary: dict[str, Any]
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    assignment_path = output_dir / "assignment.csv"
    summary_path = output_dir / "summary.json"
    if assignment_path.exists() or summary_path.exists():
        raise FileExistsError("refusing to overwrite an existing split")
    with assignment_path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    assignment_hash = hashlib.sha256(assignment_path.read_bytes()).hexdigest()
    summary["assignment_sha256"] = assignment_hash
    with summary_path.open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    rows = read_manifest(args.manifest)
    assignment = assign_roles(rows, args.seed)
    output_rows, summary = build_outputs(rows, assignment, args.seed)
    write_outputs(args.output_dir, output_rows, summary)


if __name__ == "__main__":
    main()
