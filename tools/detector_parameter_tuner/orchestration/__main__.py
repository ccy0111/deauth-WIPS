"""Command-line entry point for detector parameter tuning."""

from __future__ import annotations

import argparse
from pathlib import Path

from .orchestration import run_tuning


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Tune the Deauthentication detector and run its final test."
    )
    parser.add_argument("dataset_dir", type=Path)
    parser.add_argument("assignment_file", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()

    result = run_tuning(args.dataset_dir, args.assignment_file, args.output_dir)
    print(args.output_dir / "final-test.json")
    print(result.to_dict())


if __name__ == "__main__":
    main()
