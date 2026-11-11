"""Paths for the unprivileged local synthetic-input session."""

import os
from pathlib import Path
import stat


def demo_directory() -> Path:
    uid = os.geteuid()
    if uid == 0:
        raise PermissionError("run the demo as the desktop user")
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{uid}")
    if not runtime.is_absolute():
        raise ValueError("XDG_RUNTIME_DIR must be absolute")
    require_private_directory(runtime)
    directory = runtime / "deauth-wips-demo"
    directory.mkdir(mode=0o700, exist_ok=True)
    require_private_directory(directory)
    return directory


def require_private_directory(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise PermissionError(f"expected a private user directory (0700): {path}")
