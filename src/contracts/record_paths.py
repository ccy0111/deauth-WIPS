"""Public filesystem locations for immutable WIPS records."""

from pathlib import Path


ATTACK_RECORD_DIRECTORY = Path("/var/lib/deauth-wips/records/attacks")
FAILURE_RECORD_DIRECTORY = Path("/var/log/deauth-wips/failures")
