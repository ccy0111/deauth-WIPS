"""Command-line entry point for one input normalization run."""

from __future__ import annotations

import argparse
from pathlib import Path

from .adapters import Awid3CsvAdapter, PcapTsharkAdapter
from .writer import ArtifactWriter


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize CSV or PCAP into pipeline artifacts")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--format", choices=("csv", "pcap"), required=True)
    args = parser.parse_args()
    adapter = Awid3CsvAdapter() if args.format == "csv" else PcapTsharkAdapter()
    output = adapter.read(args.input)
    ArtifactWriter().write(output, args.output, input_path=args.input)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
