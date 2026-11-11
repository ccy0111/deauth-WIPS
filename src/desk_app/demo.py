"""Own the unprivileged demo child and its isolated record directory."""

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
import tempfile

from contracts import decode_component_failure
from contracts.demo_paths import demo_directory


@dataclass
class DemoSession:
    directory: Path
    process: subprocess.Popen

    @property
    def attack_directory(self) -> Path:
        return self.directory / "attacks"

    @classmethod
    def start(cls) -> "DemoSession":
        directory = Path(tempfile.mkdtemp(prefix="session-", dir=demo_directory()))
        entrypoint = Path(__file__).resolve().parents[2] / "cmd/wipsd"
        with (directory / "diagnostics.log").open("xb") as diagnostics:
            process = subprocess.Popen(
                [sys.executable, str(entrypoint), "--demo", str(directory)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=diagnostics,
            )
        return cls(directory, process)

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

    def error_message(self) -> str:
        for path in (self.directory / "failures").glob("*.json"):
            try:
                return decode_component_failure(path.read_text(encoding="utf-8")).diagnostic_message
            except (OSError, ValueError, TypeError):
                continue
        try:
            with (self.directory / "diagnostics.log").open(encoding="utf-8", errors="replace") as log:
                return log.readline(300).strip()
        except OSError:
            return ""
