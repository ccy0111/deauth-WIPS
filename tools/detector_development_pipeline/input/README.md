# Input

AWID3 Parquet 파일과 split assignment를 읽어 DDP의 `NormalizedEvent`와
`GroundTruth` 목록을 만든다. 탐지 입력에는 `Label`을 포함하지 않는다.

## 공개 함수

```python
from pathlib import Path

from tools.detector_development_pipeline.input import load_dataset

events, ground_truth = load_dataset(
    dataset_root=Path("data/processed/awid3/deauth_selected"),
    assignment_path=Path(
        "data/processed/awid3/deauth_selected/splits/split-v1/assignment.csv"
    ),
    dataset_role="validation",
)
```

`dataset_role`은 `development`, `validation`, `test` 중 하나다. 두 반환 목록은
같은 이벤트끼리 같은 위치에 있으며 `source_id`, `event_time`, 숫자형
`source_row` 순서로 정렬된다.

Parquet 로딩에는 `pyarrow`가 필요하다. 설치되지 않은 환경에서
`load_dataset`을 호출하면 설치 필요성을 설명하는 `RuntimeError`가 발생한다.

열 매핑과 오류 처리의 기준은
[`01-input.md`](../../../docs/design/tools/detector_development_pipeline/01-input.md)를
따른다. 네트워크 식별자가 포함될 수 있으므로 실제 주소를 로그에 출력하지
않는다.
