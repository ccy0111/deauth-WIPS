"""Run the repository-default staged tuning pipeline."""

import json

from .orchestrator import StagedOrchestrator


def main() -> None:
    result = StagedOrchestrator.default().run()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
