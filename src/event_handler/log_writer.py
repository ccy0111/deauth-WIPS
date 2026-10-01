import json
from pathlib import Path

from contracts import ComponentFailure, DetectionResult

# 공격과 감시 실패를 각각 JSON 한 줄씩 파일에 기록

class LogWriter:
    def __init__(self, log_directory: str | Path) -> None:
        self.log_directory = Path(log_directory)
        self.log_directory.mkdir(parents=True, exist_ok=True)

    def _append(self, filename: str, record: dict[str, object]) -> None:
        path = self.log_directory / filename

        with path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    def write_attack(self, result: DetectionResult) -> None:
        self._append(
            "attacks.jsonl",
            {
                "source_id": result.source_id,
                "window_start": result.window_start,
                "window_end": result.window_end,
                "group_key": result.group_key,
                "state": result.state,
                "normalized_score": result.normalized_score,
                "activated_rule_ids": list(result.activated_rule_ids),
                "evidence": result.evidence,
            },
        )

    def write_failure(self, failure: ComponentFailure) -> None:
        self._append(
            "failures.jsonl",
            {
                "source": failure.source,
                "occurred_at": failure.occurred_at,
                "diagnostic_message": failure.diagnostic_message,
            },
        )