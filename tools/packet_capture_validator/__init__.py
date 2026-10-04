"""Development entry points for the source-layout Packet Capture package.

Running these tools from the repository root exposes ``src/`` as an import
root, just as the daemon launcher must. All components then import the same
``contracts`` package; do not mix it with ``src.contracts``.
"""

from pathlib import Path
import sys


_source_root = str(Path(__file__).resolve().parents[2] / "src")
if _source_root not in sys.path:
    sys.path.insert(0, _source_root)
