# 공개 데이터 스키마

탐지기 파라미터 튜너 계층 사이에서 실제로 전달되는 네 가지 데이터만 JSON Schema로 정의한다.

| 파일 | 정의 대상 |
|---|---|
| [`normalized-event.schema.json`](normalized-event.schema.json) | 라벨을 제외한 패킷 이벤트 |
| [`ground-truth.schema.json`](ground-truth.schema.json) | 패킷 이벤트와 대응하는 그룹 및 정답 라벨 |
| [`detection-result.schema.json`](detection-result.schema.json) | Window별 탐지 상태와 판단 근거 |
| [`evaluation-result.schema.json`](evaluation-result.schema.json) | 사용한 탐지 파라미터와 해당 조합의 평가 요약 |

탐지 파라미터는 JSON Schema가 아닌 코드 내부의 `DetectorParams` 구조체로 정의한다.
