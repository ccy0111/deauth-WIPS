"""Public filesystem locations for immutable WIPS records."""

from pathlib import Path


ATTACK_RECORD_DIRECTORY = Path("/var/lib/deauth-wips/records/attacks")
FAILURE_RECORD_DIRECTORY = Path("/var/log/deauth-wips/failures")
LOCAL_ATTACK_RECORD_DIRECTORY = ATTACK_RECORD_DIRECTORY.parent / "local-input" / "attacks"
LOCAL_FAILURE_RECORD_DIRECTORY = FAILURE_RECORD_DIRECTORY.parent / "local-input" / "failures"
